"""Aggregate the last 30 learning days over currently usable cards."""

from collections import defaultdict
from datetime import date, timedelta

from .models import TIERS, can_practice


def summarize(db, cards, today):
    end = date.fromisoformat(today)
    days = {}
    for offset in reversed(range(30)):
        stamp = (end - timedelta(days=offset)).isoformat()
        days[stamp] = {"day": stamp, "total": 0, "passed": 0}

    pool = {q["uid"]: q for q in cards if can_practice(q)}
    levels = {tier: [0] * 4 for tier in TIERS}
    categories = defaultdict(lambda: {"total": 0, "mastered": 0})
    topics = {}
    for uid, q in pool.items():
        levels[q["tier"]][q["level"]] += 1
        category = categories[q["id"].rsplit("-", 1)[0]]
        category["total"] += 1
        category["mastered"] += int(q["level"] >= 2)
        key = q["id"].split(".")[0]
        group = topics.setdefault(
            key,
            {
                "key": key,
                "topic": q["topic"],
                "ids": [],
                "total": 0,
                "passed": 0,
                "lapses": 0,
            },
        )
        group["ids"].append(uid)
        group["lapses"] += q["lapses"]

    for row in db.execute(
        """
        SELECT a.day, t.uid, count(*) AS total, sum(a.passed) AS passed
        FROM attempt a JOIN turn t ON t.id=a.turn_id
        WHERE a.day BETWEEN ? AND ? AND t.retry=0 AND t.skipped=0
        GROUP BY a.day,t.uid""",
        (next(iter(days)), today),
    ):
        q = pool.get(row["uid"])
        if q:
            for group in (days[row["day"]], topics[q["id"].split(".")[0]]):
                group["total"] += row["total"]
                group["passed"] += row["passed"]

    def priority(uid):
        q = pool[uid]
        return (-q["lapses"], q["last_pass"] != 0, -q["freq"], q["id"])

    weak = sorted(
        (g for g in topics.values() if g["total"] >= 3),
        key=lambda g: (g["passed"] / g["total"], -g["lapses"], g["key"]),
    )[:5]
    for group in weak:
        group["ids"] = sorted(group["ids"], key=priority)[:100]
    mistakes = sorted((uid for uid, q in pool.items() if q["lapses"]), key=priority)[
        :20
    ]
    return {
        "days": list(days.values()),
        "levels": levels,
        "categories": categories,
        "weak": weak,
        "mistakes": mistakes,
    }
