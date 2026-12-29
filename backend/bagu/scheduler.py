from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .models import TIERS, can_practice

ZONE = ZoneInfo("America/Los_Angeles")


def day(now=None):
    local = now.astimezone(ZONE) if now else datetime.now(ZONE)
    return (local.date() - timedelta(days=local.hour < 4)).isoformat()


def daily(cards, today, cfg):
    pool = [q for q in cards if can_practice(q) and (cfg.projects or not q["project"])]
    due = sorted(
        (q for q in pool if q["due"] and q["due"] <= today),
        key=lambda q: (TIERS.index(q["tier"]), q["due"], -q["freq"]),
    )[: cfg.goal]
    new = []
    seen = Counter()
    for q in sorted(pool, key=lambda q: -q["freq"]):
        if len(new) >= min(cfg.new_limit, cfg.goal - len(due)):
            break
        key = q["id"].split(".")[0]
        if q["tier"] in cfg.tiers and not q["reps"] and seen[key] < 2:
            new.append(q)
            seen[key] += 1
    return due, new


def advance(q, today, passed, mode, cfg, retry=False):
    stage = q["stage"]
    recall = mode in ("text", "voice")
    if retry or stage >= 3 and not recall:
        return {}, "补练不改变排期" if retry else "仍需口述或手打，本次仅记录"
    update = {"last_pass": int(passed), "reps": q["reps"] + 1}
    if passed:
        update["level"] = max(q["level"], 2 if recall else 1)
        if q["scheduled"] == today:
            return update, "今日已排期"
        stage = min(6, stage + 1)
    else:
        stage = 1
        update.update(
            lapses=q["lapses"] + int(q["last_fail"] != today), last_fail=today
        )
    due = (
        date.fromisoformat(today)
        + timedelta(days=cfg.intervals[stage - 1] if passed else 1)
    ).isoformat()
    return dict(update, stage=stage, due=due, scheduled=today), f"下次复习 {due}"
