import random

import pytest
from bagu.paper import Options, build, weight


def card(i, prefix="Java", sub=1, **kwargs):
    q = {
        "id": f"{prefix}-{i}.{sub}",
        "uid": f"{prefix}{i}-{sub}",
        "topic": str(i),
        "title": "示例",
        "project": prefix == "SH",
        "freq": i,
        "freq_by_company": {"字节": i},
        "points": ["甲"],
        "answer_short": "甲",
        "answer_detail": "",
        "follow_ups": [],
        "refs": [],
        "tier": "core",
        "planned": False,
        "version": "v",
        "paused": False,
    }
    return {**q, **kwargs}


def paper(pool, opts, seen=None):
    return build(pool, opts, "2026-12-29", seen or {}, rng=random.Random(42))


@pytest.mark.parametrize("minutes,n,projects", [(30, 7, 3), (45, 11, 4), (60, 15, 6)])
def test_size(minutes, n, projects):
    pool = [card(i, p) for i in range(1, 21) for p in ("SH", "Java", "Redis")]
    pool[0]["refs"] = [{"id": "ML-BYTE-P01"}]
    opts = Options(minutes=minutes, projects=True)
    blocks, notices = paper(pool, opts)
    assert (blocks, notices) == paper(pool[::-1], opts)
    ids = [b["main"]["id"] for b in blocks]
    assert len(set(ids)) == n and ids[0] == "SH-1.1"
    assert sum(i.startswith("SH-") for i in ids) == projects
    assert all(i.startswith("SH-") for i in ids[:projects])
    assert ids[projects:] == sorted(
        ids[projects:],
        key=lambda s: (s.split("-")[0], -int(s.split("-")[1].split(".")[0])),
    )
    assert "字节" in notices[0]


def test_company_direction():
    agent = card(8, "Agent", freq_by_company={"腾讯": 2})
    assert weight(agent, Options(direction="后端")) == 0
    assert weight(agent, Options(direction="Agent", company="腾讯")) == 6
    assert weight(agent, Options(direction="混合")) == 8
    pool = [
        agent,
        card(1),
        card(3, "SH"),
        card(4, paused=True),
        card(5, tier="extended"),
    ]
    assert len(paper(pool, Options(direction="后端"))[0]) == 1
    assert paper(pool, Options(company="腾讯"))[0][0]["main"]["id"] == agent["id"]
    with pytest.raises(ValueError, match="扩大"):
        paper(pool, Options(company="百度"))


def test_history_and_pool():
    pool = [
        card(1, sub=i, freq=i, follow_ups=[{"q": "追问", "a": "提示"}])
        for i in range(1, 5)
    ]
    blocks, notes = paper(
        pool, Options(), {pool[3]["uid"]: "2026-12-23", pool[2]["uid"]: "2026-12-22"}
    )
    assert len(blocks) == 1 and "缩短" in notes[-1]
    assert blocks[0]["main"]["id"] == "Java-1.3"
    follow = blocks[0]["pool"]
    assert [f["id"] for f in follow] == ["Java-1.2", "Java-1.1", "Java-1.3/F1"]
    assert not follow[-1]["points"] and follow[-1]["uid"] is None


def test_opening_rotates_by_project_among_eligible_intros():
    def opener(name, i, **kwargs):
        return card(i, name, project=True, refs=[{"id": "TX-P01"}], **kwargs)

    pool = [
        opener("Polaris", 1, freq=100),
        opener("Polaris", 2, freq=95),
        opener("SH", 1, freq=20),
        opener("SH", 2, freq=15),
        opener("Other", 1, paused=True),
        opener("Other", 2, reference=True),
        opener("Other", 3, tier="extended"),
    ]

    def first(opened, seen=None):
        blocks, _ = build(
            pool, Options(projects=True), "2026-12-29", seen or {}, last_opened=opened
        )
        return blocks[0]["main"]["id"]

    assert first({}) == "Polaris-1.1"
    assert first({"Polaris": 4}) == "SH-1.1"
    assert first({"SH": 3, "Polaris": 4}) == "SH-1.1"
    assert first({"SH": 5, "Polaris": 4}) == "Polaris-1.1"
    seen = {pool[2]["uid"]: "2026-12-28"}
    assert first({"Polaris": 4}, seen) == "SH-2.1"
    seen[pool[3]["uid"]] = "2026-12-28"
    assert first({"Polaris": 4}, seen) == "Polaris-1.1"


def test_each_project_starts_with_its_eligible_intro():
    pool = [
        card(1, "Polaris", project=True, freq=80, refs=[{"id": "TX-P01"}]),
        card(1, "SH", freq=1, refs=[{"id": "ML-BYTE-P01"}]),
        card(1, "SH", sub=2, freq=10),
        card(2, "SH", freq=100),
    ]
    opts = Options(projects=True)
    blocks, _ = paper(pool, opts)
    assert [b["main"]["id"] for b in blocks] == ["Polaris-1.1", "SH-1.1", "SH-2.1"]
    assert blocks[1]["pool"][0]["id"] == "SH-1.2"
    blocks, _ = paper(pool, opts, {pool[1]["uid"]: "2026-12-28"})
    assert len(blocks) == 3
    assert not any(q["id"] == "SH-1.1" for b in blocks for q in [b["main"], *b["pool"]])


def test_recent_p01_uses_another_eligible_intro_before_deep_dive():
    pool = [
        card(1, "SH", topic="项目介绍与动机", refs=[{"id": "ML-BYTE-P01"}]),
        card(1, "SH", sub=2, topic="项目介绍与动机"),
        card(2, "SH", topic="架构", freq=100),
    ]
    blocks, _ = paper(pool, Options(projects=True), {pool[0]["uid"]: "2026-12-28"})
    assert [b["main"]["id"] for b in blocks] == ["SH-1.2", "SH-2.1"]
    assert not blocks[0]["pool"]
