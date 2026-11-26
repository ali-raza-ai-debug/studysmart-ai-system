"""StudySmart daily video robot.

Every run:
  1. Planner:  reads today's topic from content_plan.json
  2. Writer:   Gemini writes a short hook script and a long video script
  3. Reviewer: a second Gemini agent checks facts, hook and timing and fixes problems
  4. Producer: builds both videos with AI voice + background music
  5. writes the Instagram captions (and the reviewer's notes) to text files

    python daily.py                   # today
    python daily.py --date 2026-11-26 # a chosen day
    python daily.py --no-voice        # skip the voice (faster test)

Needs: pip install google-genai pillow edge-tts
Gemini key: put GEMINI_API_KEY=... in a file called .env in this folder.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import videomaker  # noqa: E402
import agents  # noqa: E402

ALLOWED = {"title", "nested", "point", "predict", "bullets", "cta"}


def topic_for(day: dt.date) -> dict:
    plan = json.loads((ROOT / "content_plan.json").read_text(encoding="utf-8"))
    key = day.isoformat()
    if key in plan["days"]:
        return plan["days"][key]
    theme = plan["weekday_themes"][day.strftime("%A")]
    return {"theme": theme, "long": f"One useful {theme} topic students find hard, explained simply",
            "short": f"A surprising {theme} tip in 20 seconds"}


def clean(video: dict, kind: str) -> dict:
    """Keep only valid scenes and safe values, so a small AI mistake can't break the video."""
    scenes = []
    for s in video.get("scenes", []):
        t = s.get("type")
        if t not in ALLOWED or not s.get("headline"):
            continue
        if t == "point" and not s.get("body"):
            continue
        if t == "bullets" and not s.get("items"):
            continue
        s["seconds"] = max(3.0, min(25.0, float(s.get("seconds", 6))))
        if t == "point":
            s["number"] = s.get("number", sum(1 for x in scenes if x["type"] == "point") + 1)
        scenes.append(s)
    if not scenes:
        sys.exit(f"The {kind} script had no usable scenes. Run again.")
    if scenes[-1]["type"] != "cta":
        scenes.append({"type": "cta", "seconds": 6, "headline": "Save this for later.",
                       "lines": ["Follow for one topic explained every day",
                                 "Need help with your task? Chat with us on WhatsApp"],
                       "button": "Link in bio",
                       "say": "Save this for later, and follow StudySmart for one topic explained every day."})
    return {"title": video.get("title", kind), "scenes": scenes}


def main():
    ap = argparse.ArgumentParser(description="StudySmart daily video robot")
    ap.add_argument("--date", help="YYYY-MM-DD (default: today)")
    ap.add_argument("--no-voice", action="store_true")
    ap.add_argument("--music-volume", type=float, default=0.14)
    ap.add_argument("--no-review", action="store_true", help="skip the reviewer agent")
    args = ap.parse_args()
    agents.load_env()

    day = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    topic = topic_for(day)
    print(f"{day}: {topic['theme']} | {topic['long']}")

    out_dir = ROOT / "output"
    out_dir.mkdir(exist_ok=True)

    print("Writer agent: writing scripts ...")
    data = agents.writer(topic)
    if not args.no_review:
        print("Reviewer agent: checking facts, hook and timing ...")
        try:
            review = agents.reviewer(data, topic)
            fixed = review.get("script") or {}
            if fixed.get("short", {}).get("scenes") and fixed.get("long", {}).get("scenes"):
                data = fixed
            issues = review.get("issues") or []
            (out_dir / f"{day}_review.txt").write_text(
                f"Reviewer score before fixes: {review.get('score')}/10\n\nFixed:\n"
                + "\n".join(f"- {i}" for i in issues), encoding="utf-8")
            print(f"  score {review.get('score')}/10, fixed {len(issues)} issue(s)")
        except Exception as exc:
            print(f"  reviewer skipped: {exc}")
    music_dir = ROOT / "music"
    songs = [p for p in music_dir.glob("*") if p.is_file() and p.suffix.lower() in (".mp3", ".m4a", ".wav")] \
        if music_dir.exists() else []

    made = []
    for kind in ("short", "long"):
        video = clean(data[kind], kind)
        script_path = ROOT / "videos" / f"{day}_{kind}.json"
        script_path.parent.mkdir(exist_ok=True)
        script_path.write_text(json.dumps(video, indent=2, ensure_ascii=False), encoding="utf-8")
        out = out_dir / f"{day}_{kind}.mp4"
        music = random.choice(songs) if songs else None
        print(f"Making {kind} video" + (f" with music {music.name}" if music else "") + " ...")
        videomaker.render(video, out, use_voice=not args.no_voice, music=music,
                          music_volume=args.music_volume)
        made.append(out)

    captions = out_dir / f"{day}_captions.txt"
    captions.write_text(
        f"SHORT VIDEO CAPTION\n\n{data.get('caption_short', '')}\n\n"
        f"------------------------------\n\nLONG VIDEO CAPTION\n\n{data.get('caption_long', '')}\n",
        encoding="utf-8")
    print("DONE")
    for p in made + [captions]:
        print(p)


if __name__ == "__main__":
    main()
