from bagu.bank import questions
from bagu.db import connect, migrate
from bagu.importer.sources import parse_sources
from bagu.importer.sync import Batch, sync
from bagu.models import Settings


def test_duplicate_keeps_all_anchors_and_first_metadata():
    detail = """<a id="first">
- `EXP-012-Q01`（甲·2026-01）原题
<a id="second">
- `EXP-012-Q01`（甲·2026-01）原题
<a id="third">
- `EXP-012-Q01`（乙·2026-02）变更
- `EXP-012-Q01`（丙）变更"""
    warnings = []
    refs, anchors = parse_sources(detail, "", warnings)
    first = refs["EXP-012-Q01"]
    assert (first["company"], first["month"], first["text"]) == (
        "甲",
        "2026-01",
        "原题",
    )
    assert anchors["EXP-012-Q01"] == {"first", "second", "third"}
    assert len(warnings) == 1 and "EXP-012-Q01" in warnings[0]
    warnings.clear()
    parse_sources(detail.split('<a id="third">')[0], "", warnings)
    assert not warnings


def test_project_pattern_collision_and_repeated_pattern():
    warnings = []
    refs, _ = parse_sources(
        "- `ML-BYTE-P01`（字节，5 篇）原题",
        "| `P01` 题 | 7 | 替换 |\n| `P02` 题 | 1 | 首条 |\n| `P02` 题 | 4 | 次条 |",
        warnings,
    )
    assert refs["ML-BYTE-P01"]["count"] == 7
    assert refs["ML-BYTE-P01"]["detail_text"] == "原题"
    assert refs["ML-BYTE-P02"]["text"] == "首条"
    assert [w.split()[0] for w in warnings] == ["ML-BYTE-P02"]


def test_conflict_warns_in_preview_and_apply(tmp_path):
    path = tmp_path / "demo.db"
    migrate(path)
    batch = Batch(
        files={
            "notes/网络/00_测试.md": "## 1. 网络\n### 1.1 问题\n来源：`ML-TX-Q001`、`ML-TX-Q002`\n正文",
            "topics-detail.md": "- `ML-TX-Q001`（腾讯，2 篇）第一条\n- `ML-TX-Q001`（腾讯，30 篇）第二条\n- `ML-TX-Q002`（腾讯，1 篇）其他",
        }
    )
    with connect(path, True) as db:
        preview = sync(db, batch)
        batch.token = preview["token"]
        applied = sync(db, batch, True)
        assert applied["warnings"] == preview["warnings"]
        assert any("ML-TX-Q001 来源冲突" in w for w in applied["warnings"])
        card = questions(db, Settings())[0]
        assert card["freq"] == 3 and len(card["refs"]) == 2
        assert card["refs"][0]["text"] == "第一条"


def test_rollup_precedence_is_limited_to_project_patterns():
    detail = "\n".join(f"- `ML-BYTE-P{i:02}`（字节，54 篇）原题" for i in range(1, 19))
    rows = "\n".join(f"| `P{i:02}` 题 | 55 | 汇总 |" for i in range(1, 19))
    warnings = []
    refs, _ = parse_sources(detail, rows, warnings)
    assert all(refs[f"ML-BYTE-P{i:02}"]["count"] == 55 for i in range(1, 18))
    assert refs["ML-BYTE-P18"]["count"] == 54
    assert len(warnings) == 1 and "P18" in warnings[0]
    assert parse_sources(detail, "", [])[0]["ML-BYTE-P01"]["count"] == 54
