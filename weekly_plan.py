"""StudySmart weekly planning team.

  1. Analyst:     reads your Instagram numbers (data/insights.csv) and finds what works
  2. Trend scout: searches the web for exam season and trending student topics
  3. Planner:     plans next week's 7 topics (Monday to Sunday)

    python weekly_plan.py            # writes output/weekly_plan_<date>.md for you to read
    python weekly_plan.py --apply    # also adds next week's topics to content_plan.json

Fill data/insights.csv once a week from Instagram Insights (one row per post).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import agents  # noqa: E402


def next_week(today: dt.date) -> list[str]:
    monday = today + dt.timedelta(days=(7 - today.weekday()) % 7 or 7)
    return [(monday + dt.timedelta(days=i)).isoformat() for i in range(7)]


def main():
    ap = argparse.ArgumentParser(description="StudySmart weekly planning team")
    ap.add_argument("--apply", action="store_true", help="add the new topics to content_plan.json")
    ap.add_argument("--overwrite", action="store_true", help="replace days that already have a topic")
    ap.add_argument("--today", help="YYYY-MM-DD (default: today)")
    args = ap.parse_args()
    agents.load_env()

    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    plan_path = ROOT / "content_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    week = next_week(today)
    recent = [v["long"] for k, v in sorted(plan["days"].items())[-21:]]

    print("Analyst agent: reading your Instagram numbers ...")
    stats = agents.insight_stats(agents.read_insights(ROOT / "data" / "insights.csv"))
    analysis = agents.analyst(stats)

    print("Trend scout agent: searching for what students care about now ...")
    trends = agents.trend_scout(today.isoformat())

    print(f"Planner agent: planning {week[0]} to {week[-1]} ...")
    proposal = agents.planner(week, analysis, trends, recent, plan["weekday_themes"])
    if not isinstance(proposal, dict):
        proposal = {}
    days = {d: v for d, v in (proposal.get("days") or {}).items()
            if d in week and isinstance(v, dict) and v.get("long") and v.get("short")}

    out = ROOT / "output"
    out.mkdir(exist_ok=True)
    report = out / f"weekly_plan_{today}.md"
    lines = [f"# StudySmart plan: {week[0]} to {week[-1]}", "", proposal.get("summary", ""), "",
             "## Analyst", analysis, "", "## Trend scout", trends, "", "## Next week", "",
             "| Date | Theme | Long video | Short hook | Why |", "|---|---|---|---|---|"]
    for d in week:
        v = days.get(d)
        if v:
            lines.append(f"| {d} | {v.get('theme','')} | {v['long']} | {v['short']} | {v.get('why','')} |")
    report.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved {report}")

    if args.apply:
        added = 0
        for d, v in days.items():
            if d in plan["days"] and not args.overwrite:
                continue
            plan["days"][d] = {"theme": v.get("theme", ""), "long": v["long"], "short": v["short"]}
            added += 1
        plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Added {added} day(s) to content_plan.json")


if __name__ == "__main__":
    main()
