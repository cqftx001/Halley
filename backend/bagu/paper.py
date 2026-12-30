"""Select interview questions without calling a model or writing study data."""

import random
from collections import defaultdict
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from .models import Tier, can_practice


class Options(BaseModel):
    company: Literal["不限", "字节", "腾讯", "百度"] = "不限"
    direction: Literal["后端", "Agent", "混合"] = "混合"
    minutes: Literal[30, 45, 60] = 30
    projects: bool = False
    tiers: list[Tier] = Field(default_factory=lambda: ["core", "common"], min_length=1)
    project_ratio: float = Field(0.4, ge=0, le=1)
    agent_weight: float = Field(3, gt=0, le=100)


def category(q):
    return q["id"].rsplit("-", 1)[0]


def weight(q, opts):
    if q["project"]:
        # Project patterns are shared across interviews. Resume hooks have no frequency.
        return max(1, q["freq"]) if opts.projects else 0
    agent = category(q) == "Agent"
    if agent and opts.direction == "后端":
        return 0
    base = (
        q["freq"]
        if opts.company == "不限"
        else q["freq_by_company"].get(opts.company, 0)
    )
    return max(0, base) * (
        opts.agent_weight if agent and opts.direction == "Agent" else 1
    )


def intro(q):
    return q["project"] and any(
        r.get("id") in {"ML-BYTE-P01", "TX-P01", "BD-P01"} for r in q["refs"]
    )


def snapshot(q):
    return {
        k: q[k]
        for k in (
            "id",
            "uid",
            "version",
            "topic",
            "project",
            "title",
            "points",
            "answer_short",
            "answer_detail",
            "planned",
            "freq",
        )
    }


def block(main, group):
    pool = [snapshot(q) for q in group if q["id"] != main["id"]]
    for i, f in enumerate(main["follow_ups"], 1):
        if f.get("q", "").strip():
            pool.append(
                {
                    **snapshot(main),
                    "uid": None,
                    "id": f"{main['id']}/F{i}",
                    "title": f["q"],
                    "points": [],
                    "answer_short": f.get("a", ""),
                    "answer_detail": "",
                    "freq": 0,
                }
            )
    return {"main": snapshot(main), "pool": pool}


def build(cards, opts, today, last_seen, *, last_opened=None, rng=None):
    rng = rng or random.Random()
    cutoff = (date.fromisoformat(today) - timedelta(days=7)).isoformat()
    groups = defaultdict(list)
    for q in sorted(cards, key=lambda x: (-x["freq"], x["id"])):
        if (
            not can_practice(q)
            or q["tier"] not in opts.tiers
            or last_seen.get(q["uid"], "") > cutoff
        ):
            continue
        if q["project"] and not opts.projects:
            continue
        groups[q["id"].split(".")[0]].append(q)

    candidates = {False: {}, True: {}}
    for key, group in groups.items():
        total = sum(weight(q, opts) for q in group)
        if total:
            candidates[group[0]["project"]][key] = total

    target = opts.minutes // 4
    project_count = round(target * opts.project_ratio) if opts.projects else 0
    chosen = []
    projects = candidates[True]
    introductions = {}
    if project_count:
        # 各项目保留一道符合层级和七天去重条件的介绍题。
        for key in projects:
            for q in groups[key]:
                if intro(q):
                    introductions.setdefault(category(q), q)
        # P01 近期已问过时，只在剩余候选中找同一介绍章节的其他题。
        for key in projects:
            main = groups[key][0]
            if main["topic"].startswith("项目介绍"):
                introductions.setdefault(category(main), main)
        last_opened = last_opened or {}
        first = min(
            introductions.values(),
            key=lambda q: (last_opened.get(category(q), 0), -q["freq"], q["id"]),
            default=None,
        )
        if first:
            key = first["id"].split(".")[0]
            chosen.append(block(first, groups[key]))
            del projects[key]
            del introductions[category(first)]

    def draw(options, count):
        result = []
        for _ in range(min(count, len(options))):
            key = rng.choices(list(options), weights=list(options.values()))[0]
            main = groups[key][0]
            if main["project"]:
                # 首次抽到另一个项目时先问介绍，深挖题留在候选池。
                main = introductions.pop(category(main), main)
                key = main["id"].split(".")[0]
            del options[key]
            result.append(block(main, groups[key]))
        return result

    chosen += draw(projects, project_count - len(chosen))
    notices = []
    if chosen:
        notices.append("项目题依据字节、腾讯、百度的项目追问模式与简历考点选取。")
    if len(chosen) < project_count:
        notices.append("项目题不足，优先用八股题补足。")
    regular = draw(candidates[False], target - len(chosen))
    regular.sort(key=lambda b: (category(b["main"]), -b["main"]["freq"]))
    chosen += regular
    if not chosen:
        raise ValueError(
            "暂无符合条件的题目，请扩大层级或公司范围。近 7 天面试题已排除。"
        )
    if len(chosen) < target:
        notices.append(f"候选不足，本次由 {target} 题缩短为 {len(chosen)} 题。")
    return chosen, notices
