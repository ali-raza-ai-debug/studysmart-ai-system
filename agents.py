"""StudySmart AI agents.

Each agent is one focused job done by Gemini with its own instructions:

  writer()       writes the short + long video scripts
  reviewer()     checks facts, hook and length, and returns an improved script
  trend_scout()  searches the web for what students care about right now
  analyst()      turns your Instagram numbers into a summary of what works
  planner()      plans next week's 7 topics from the analyst + trend scout

Needs: pip install google-genai   and   GEMINI_API_KEY in the .env file.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]

BRAND = ("StudySmart is a faceless Instagram page in Pakistan. It helps university students "
         "(Business Management, Computer Science, Law, Accounting & Finance, Statistics, Excel, SPSS, "
         "thesis and study skills) and offers AI chatbots, RAG systems, n8n automation and websites to businesses. "
         "Audience: university students in Pakistan aged 18-26. Language: simple English.")

SCRIPT_FORMAT = """
Return ONLY JSON in this exact shape:
{
 "short": {"title": "...", "scenes": [ ...4 scenes... ]},
 "long":  {"title": "...", "scenes": [ ...7 to 9 scenes... ]},
 "caption_short": "...",
 "caption_long": "..."
}

Scene types (use only these, with these fields):
- {"type":"title","seconds":5,"kicker":"short gold label","headline":"main line","highlight":"optional gold second line","sub":"optional small text","say":"voiceover"}
- {"type":"point","seconds":16,"number":1,"headline":"1-3 words","body":"1-2 short sentences","example":"one concrete example","example_at":4,"say":"voiceover"}
- {"type":"bullets","seconds":10,"step":1.3,"headline":"short heading","items":["3 to 5 short items"],"say":"voiceover"}
- {"type":"cta","seconds":6,"headline":"closing line","lines":["Follow for one topic explained every day","Need help with your task? Chat with us on WhatsApp"],"button":"Link in bio","say":"voiceover"}

Rules:
- Facts must be correct. Never invent statistics, laws, cases or numbers.
- SHORT video: 20-25 seconds in total. Scene 1 is a strong hook (title). Last scene is a cta.
- LONG video: 90-120 seconds. A title, then 4-5 numbered point scenes, then a bullets recap, then a cta.
- headline max 8 words, body max 30 words, example max 25 words.
- "say" is the natural spoken voiceover for that scene; it must fit inside the scene's seconds (about 2.5 words per second).
- Captions: hook line, 1-2 value lines, a "Save this..." line, "Need help with your task? Chat with us on WhatsApp: link in bio.", then 4-5 hashtags including #StudySmart.
- Offer tutoring, guidance and feedback. Never promise to do students' graded work for them.
"""


# ------------------------------------------------------------------ Gemini helpers
def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def _client():
    from google import genai
    load_env()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        sys.exit("No GEMINI_API_KEY found. Create a .env file with GEMINI_API_KEY=your_key")
    return genai.Client(api_key=key)


def gemini(prompt: str, as_json: bool = True, search: bool = False, temperature: float = 0.6):
    """Call Gemini with retries and a backup model. Returns parsed JSON or plain text."""
    from google.genai import types
    client = _client()
    cfg = {"temperature": temperature}
    if search:
        cfg["tools"] = [types.Tool(google_search=types.GoogleSearch())]
    elif as_json:
        cfg["response_mime_type"] = "application/json"
    last = None
    for model in MODELS:
        for attempt in range(3):
            try:
                r = client.models.generate_content(model=model, contents=prompt,
                                                   config=types.GenerateContentConfig(**cfg))
                text = r.text or ""
                if as_json and not search:
                    return json.loads(text)
                return text
            except Exception as exc:
                last = exc
                if "404" in str(exc) or "NOT_FOUND" in str(exc):
                    break
                time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Gemini failed: {last}")


# ------------------------------------------------------------------ daily agents
def writer(topic: dict) -> dict:
    prompt = (f"You are the WRITER agent. {BRAND}\n"
              f"Theme: {topic['theme']}\nLong video topic: {topic['long']}\nShort hook idea: {topic['short']}\n"
              + SCRIPT_FORMAT)
    return gemini(prompt, temperature=0.7)


REVIEW_RULES = """
Check the script against this checklist and FIX every problem you find:
1. FACTS: every claim, rule, formula, case name and example must be correct for a university course.
   Remove or correct anything wrong or doubtful. Never add invented statistics.
2. HOOK: scene 1 of the short video must stop the scroll in under 3 seconds (curiosity, a mistake, or a clear benefit), max 8 words.
3. CLARITY: simple English, one idea per scene, every point has a concrete example.
4. TIMING: each "say" fits its scene (about 2.5 words per second); short 20-25 s, long 90-120 s.
5. ENDING: both videos end with a cta scene; captions follow the caption rules.
6. SAFETY: no promises to do graded work for students; no medical, legal or financial guarantees.

Return ONLY JSON:
{"score": 1-10 (quality BEFORE your fixes),
 "issues": ["short description of each problem you fixed"],
 "script": { the full corrected script in exactly the same shape as the input }}
"""


def reviewer(script: dict, topic: dict) -> dict:
    prompt = (f"You are the REVIEWER agent, a strict editor and subject expert. {BRAND}\n"
              f"Topic: {topic['theme']} | {topic['long']}\n"
              f"Script format rules:\n{SCRIPT_FORMAT}\n{REVIEW_RULES}\n"
              f"SCRIPT TO REVIEW:\n{json.dumps(script, ensure_ascii=False)}")
    return gemini(prompt, temperature=0.2)


# ------------------------------------------------------------------ weekly agents
def trend_scout(today: str) -> str:
    prompt = (f"You are the TREND SCOUT agent. {BRAND}\nToday is {today}.\n"
              "Use Google Search to find what university students in Pakistan will care about in the next 2 weeks: "
              "exam and semester schedules (e.g. mid-terms, finals, thesis deadlines), admissions, and trending study, "
              "career or AI topics. Give 5-8 short bullet points, each with why it matters and the source website. "
              "Only include things you actually found; say 'not found' rather than guessing dates.")
    try:
        return gemini(prompt, as_json=False, search=True, temperature=0.3)
    except Exception as exc:
        return f"(Trend scout could not search today: {exc})"


def read_insights(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if r.get("date")]


def insight_stats(rows: list[dict]) -> dict:
    """Plain maths (no AI): average results per theme, so the analyst works from real numbers."""
    def num(r, k):
        try:
            return float(r.get(k) or 0)
        except ValueError:
            return 0.0
    by_theme: dict[str, dict] = {}
    for r in rows:
        t = (r.get("theme") or "Unknown").strip()
        d = by_theme.setdefault(t, {"posts": 0, "views": 0, "saves": 0, "shares": 0, "likes": 0,
                                    "follows": 0, "dms": 0})
        d["posts"] += 1
        for k in ("views", "saves", "shares", "likes", "follows", "dms"):
            d[k] += num(r, k)
    for t, d in by_theme.items():
        v = max(d["views"], 1)
        d["avg_views"] = round(d["views"] / d["posts"])
        # weighted engagement: saves, shares, DMs and follows matter more than likes
        d["engagement_%"] = round(100 * (d["likes"] + 3 * d["saves"] + 3 * d["shares"]
                                         + 4 * d["follows"] + 5 * d["dms"]) / v, 2)
    ranked = sorted(by_theme.items(), key=lambda kv: kv[1]["engagement_%"], reverse=True)
    best = sorted(rows, key=lambda r: num(r, "views"), reverse=True)[:3]
    return {"themes_ranked": ranked, "top_posts": [{"date": r["date"], "topic": r.get("topic"),
                                                    "views": r.get("views")} for r in best],
            "total_posts": len(rows)}


def analyst(stats: dict) -> str:
    if not stats["total_posts"]:
        return "No Instagram numbers yet. Fill data/insights.csv after posting to let the analyst learn."
    prompt = (f"You are the ANALYST agent. {BRAND}\n"
              "Here are real Instagram results per theme (engagement_% weights saves, shares, follows and DMs "
              f"above likes):\n{json.dumps(stats, ensure_ascii=False)}\n"
              "Write a short report (max 150 words): what works best, what to do less of, and 3 concrete "
              "recommendations for next week. Only use the numbers given; don't invent any.")
    return gemini(prompt, as_json=False, temperature=0.3)


def planner(week_dates: list[str], analysis: str, trends: str, recent_topics: list[str],
            weekday_themes: dict) -> dict:
    prompt = (f"You are the PLANNER agent. {BRAND}\n"
              f"Plan topics for these dates: {', '.join(week_dates)}.\n"
              f"Default theme per weekday: {json.dumps(weekday_themes)}. You may change at most 2 days "
              "if the analyst or trend scout gives a good reason.\n"
              f"ANALYST REPORT:\n{analysis}\n\nTREND SCOUT:\n{trends}\n\n"
              f"Topics already used recently (don't repeat): {recent_topics}\n"
              'Return ONLY JSON: {"summary": "2-3 sentences on the plan", '
              '"days": {"YYYY-MM-DD": {"theme": "...", "long": "long video topic", '
              '"short": "short hook line", "why": "one short reason"}}}')
    return gemini(prompt, temperature=0.6)
