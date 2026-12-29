from bagu.importer.parser import parse_note


def test_note():
    cards = parse_note(
        """> 🛑 待更新
## 2. 测试（合计 18）
### 2.1 流程（计划中）
来源：简历钩子
**30 秒版（通用）：** 演示
**得分点：** 甲｜乙
**追问：为什么？** 理由
**接回项目：** 不应显示
正文
### 2.2 另一题
展开
## 3. 其他
不属于上一题
""",
        "SH",
        {},
    )
    a, b = cards
    assert a.planned and a.hook and a.warning and a.topic_total == 18
    assert a.points == ["甲", "乙"] and a.answer_short == "演示" and not a.answer_detail
    assert a.follow_ups == [{"q": "为什么？", "a": "理由"}]
    assert not b.points and b.answer_detail == "展开"


def test_sources():
    from bagu.importer.sources import ids, parse_sources

    refs, _ = parse_sources(
        "  - `ML-BYTE-U02`（字节，新增 1 篇，累计 8 篇）题\n  - `EXP-001-Q01`（未注明）问",
        "| `P01` 项目 | 55 | 简介 |",
    )
    assert (
        refs["ML-BYTE-U02"]["count"] == 1 and refs["EXP-001-Q01"]["company"] == "未注明"
    )
    assert refs["ML-BYTE-P01"]["count"] == 55
    assert ids("ML-BYTE-P08、P12", True) == ["ML-BYTE-P08", "ML-BYTE-P12"]
    assert len(ids("`EXP-011-Q13`～`Q19`", False)) == 7


def test_tiers():
    from bagu.importer.parser import Card
    from bagu.importer.sources import enrich
    from bagu.models import Settings, tier

    card = Card(
        id="Java-2.1",
        title="测试",
        topic="单元",
        source="`EXP-001-Q01`～`Q02`、`ML-TX-Q001`",
    )
    enrich(
        [card],
        {
            "topics-detail.md": "  - `EXP-001-Q01`（字节）问\n  - `EXP-001-Q02`（字节）问\n  - `ML-TX-Q001`（腾讯，4 篇）问"
        },
        [],
    )
    assert card.freq == 5 and card.exp_sets == 1 and len(card.refs) == 3
    assert tier(card.model_dump(), Settings()) == "common"
    card.topic_total = 15
    assert tier(card.model_dump(), Settings()) == "core"


def test_sync(tmp_path):
    import pytest
    from bagu.db import connect, migrate
    from bagu.importer.sync import Batch, sync

    path = tmp_path / "x"
    migrate(path)
    batch = Batch(
        files={
            "notes/网络/00_面经网络题速记.md": "## 1. 主题\n### 1.1 甲\n正文\n### 1.2 乙\n正文",
            "topics-detail.md": "索引",
        }
    )
    with connect(path, True) as db:

        def run():
            batch.token = sync(db, batch)["token"]
            return sync(db, batch, True)

        assert len(run()["added"]) == 2 and run()["unchanged"] == 2
        db.execute("update question set stage=4")
        batch.files["notes/网络/00_面经网络题速记.md"] = (
            "## 1. 主题\n### 1.1 甲\n新正文"
        )
        with pytest.raises(ValueError):
            sync(db, batch, True)
        assert run()["removed"] == ["Net-1.2"]
        assert tuple(
            db.execute("select stage,active from question where uid=1").fetchone()
        ) == (3, 1)
        assert db.execute("select active from question where uid=2").fetchone()[0] == 0


def test_pause_auto_resume(tmp_path):
    from bagu.bank import questions
    from bagu.db import connect, migrate
    from bagu.importer.sync import Batch, sync
    from bagu.models import Settings

    path = tmp_path / "x"
    migrate(path)
    for name in ("Polaris", "StreamHub"):
        for flag in (True, False):
            text = (
                "> 🛑 **速记已过时，待重写**\n" if flag else ""
            ) + "## 1. 技术\n### 1.1 问题\n**30 秒版：** 答案"
            batch = Batch(files={f"projects/{name}/00_项目考点速记.md": text})
            with connect(path, True) as db:
                batch.token = sync(db, batch)["token"]
                sync(db, batch, True)
                q = next(
                    q
                    for q in questions(db, Settings())
                    if q["id"].startswith(name if name == "Polaris" else "SH")
                )
                assert q["paused"] == flag
                if flag:
                    db.execute("update question set stage=4")
                else:
                    assert q["stage"] == 4


def test_source_frequency_units():
    from bagu.importer.parser import Card
    from bagu.importer.sources import enrich

    rows = [
        ("WEB-BYTE-001-Q01", "字节·改写"),
        ("WEB-BYTE-001-Q02", "字节·改写"),
        ("ML-TX-Q001", "腾讯·改写，4 篇"),
        ("QB-BYTE-001", "字节·改写，面灵 0 篇；平台 5 次"),
        ("ML-BYTE-U02", "字节·改写，新增 1 篇，累计 6 篇"),
    ]
    source = "、".join(f"`{k}`" for k, m in rows + [rows[2]])
    card = Card(id="Java-1.1", title="问", topic="主题", source=source)
    enrich(
        [card],
        {"topics-detail.md": "\n".join(f"  - `{k}`（{m}）原题" for k, m in rows)},
        [],
    )
    assert card.freq_by_company == {"字节": 2, "腾讯": 4}
    assert card.freq == 6 and len(card.refs) == 5


def test_generic_warning():
    base = "## 1. 主题\n### 1.1 泛化\n正文"
    assert parse_note("> ⚠️ 笔记已过期\n" + base, "Future", {}, project=True)[0].paused
    assert not parse_note("> ⚠️ 注意范围\n" + base, "Future", {}, project=True)[0].paused
    assert not parse_note(base + "\n> 过期", "Future", {}, project=True)[0].paused
