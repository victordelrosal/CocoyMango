#!/usr/bin/env python3
"""Is a new Coco y Mango story due?

Silent when it is not, so it costs nothing to run at the start of every session.
Prints a short nudge when it is. Reads .cadence.json next to the repo root.

  python3 bin/cadence.py           # nudge if due, silence if not
  python3 bin/cadence.py --status  # always print where the cadence stands
"""
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS = "--status" in sys.argv


def main():
    path = os.path.join(ROOT, ".cadence.json")
    try:
        with open(path, encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError):
        return 0  # never let a broken cadence file interrupt a session

    # COCO_CADENCE_TODAY lets the tests drive the clock; unset in normal use.
    today = dt.date.fromisoformat(os.environ["COCO_CADENCE_TODAY"]) \
        if os.environ.get("COCO_CADENCE_TODAY") else dt.date.today()
    last = dt.date.fromisoformat(cfg["last_published"])
    interval = int(cfg["interval_days"])

    switch = cfg.get("switch_to") or {}
    if switch and today >= dt.date.fromisoformat(switch["on_or_after"]):
        interval = int(switch["interval_days"])

    due = last + dt.timedelta(days=interval)
    elapsed = (today - last).days
    nxt = cfg["last_story"] + 1

    if today < due:
        if STATUS:
            print(
                f"Coco y Mango: story {nxt} due {due:%a %-d %b} "
                f"({(due - today).days}d away, every {interval}d, last was {elapsed}d ago)."
            )
        return 0

    overdue = (today - due).days
    when = "today" if overdue == 0 else f"{overdue}d ago"
    print(f"📖 COCO Y MANGO: story {nxt} is due ({when}; last was {elapsed} days ago, "
          f"cadence every {interval} days).")
    print(f"   Write it from here: /coco-y-mango  (image generation only works on this Mac).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
