from bagu.importer.sources import ids
from bagu.importer.sync import Batch, parse


def test_other_slash_retains_both_questions_and_counts_one_interview():
    warnings = []
    batch = Batch(
        files={
            "notes/其他/00_面经其他题速记.md": """## 7. 自我介绍
### 7.1 介绍
来源：`EXP-012-Q01/Q16`、`EXP-012-Q16`、`EXP-014-Q01`
**30 秒版：** 示例""",
            "topics-detail.md": "- `EXP-012-Q01`（公司）一\n- `EXP-012-Q16`（公司）二\n- `EXP-014-Q01`（公司）三",
        }
    )
    (card,), _ = parse(batch, warnings)
    assert [r["text"] for r in card["refs"]] == ["一", "二", "三"]
    assert card["freq"] == card["exp_sets"] == 2
    assert not any("来源" in w for w in warnings)


def test_any_prefix_and_padded_ranges():
    assert ids("`ML-BYTE-Q336`～`Q341`", False) == [
        f"ML-BYTE-Q{n}" for n in range(336, 342)
    ]
    assert ids("`FUTURE-A9-010-Q008~Q010/Q012`", False) == [
        "FUTURE-A9-010-Q008",
        "FUTURE-A9-010-Q009",
        "FUTURE-A9-010-Q010",
        "FUTURE-A9-010-Q012",
    ]
    assert ids("`WEB-BYTE-001-Q01` / `Q03`、`QB-BYTE-001` ~ `003`", False) == [
        "WEB-BYTE-001-Q01",
        "WEB-BYTE-001-Q03",
        "QB-BYTE-001",
        "QB-BYTE-002",
        "QB-BYTE-003",
    ]


def test_bad_fragments_do_not_hide_valid_ids():
    warnings = []
    assert ids(
        "`EXP-012-Q01/Q16/坏片段`、`Q20`、`BAD`、`ML-TX-Q01`、`未闭合",
        False,
        warnings,
        "Other-7.1",
    ) == ["EXP-012-Q01", "EXP-012-Q16", "ML-TX-Q01"]
    assert all(w.startswith("Other-7.1") for w in warnings)
    assert [w.split("：")[-1] for w in warnings] == ["坏片段", "Q20", "BAD", "`未闭合"]
    assert ids("项目 ML-BYTE-P08、P12、`P01/P02`、`Pxx`", True, warnings, "SH-1.1") == [
        "ML-BYTE-P08",
        "ML-BYTE-P12",
        "ML-BYTE-P01",
        "ML-BYTE-P02",
    ]
    assert "Pxx" in warnings[-1]


def test_invalid_ranges_are_bounded_and_reported():
    for bad in ["Q01", "Q999", "ML-BD-Q08", "P04"]:
        warnings = []
        assert ids(f"`ML-TX-Q03`～`{bad}`", False, warnings, "Java-1.1") == [
            "ML-TX-Q03"
        ]
        assert bad in warnings[0]


def test_invalid_citation_in_report(tmp_path):
    from bagu.db import connect, migrate
    from bagu.importer.sync import sync

    path = tmp_path / "demo.db"
    migrate(path)
    batch = Batch(
        files={
            "notes/其他/00_测试.md": "## 7. 介绍\n### 7.1 测试\n来源：`EXP-012-Q01/错号`\n来源：`未知`\n参考内容",
            "topics-detail.md": "- `EXP-012-Q01`（公司）原题",
        }
    )
    with connect(path) as db:
        report = sync(db, batch)
    for word in ("错号", "未知"):
        assert any(
            "Other-7.1" in warning and word in warning for warning in report["warnings"]
        )


def test_section_sources_in_real_heading_shape(tmp_path):
    from bagu.db import connect, migrate
    from bagu.importer.sync import Batch, sync

    path = tmp_path / "sections.db"
    migrate(path)
    batch = Batch(
        files={
            "notes/其他/00_测试.md": """## 6. 上一节
### 6.1 上一题
说明
## 7. 自我介绍（合计 6，全是原题）
来源：`EXP-012-Q01/Q16`、`EXP-014-Q01`、`notes/补充.md`
说明
## 8. 下一节
### 8.1 下一题
说明""",
            "topics-detail.md": "- `EXP-012-Q01`（公司）一\n- `EXP-012-Q16`（公司）二\n- `EXP-014-Q01`（公司）三",
        }
    )
    with connect(path, True) as db:
        r = sync(db, batch)
        batch.token = r["token"]
        assert sync(db, batch, True)["section_sources"] == r["section_sources"]
    (group,) = r["section_sources"]
    assert group["id"] == "Other-7" and group["freq"] == 2
    assert len(group["refs"]) == 3
    assert r["added"] == ["Other-6.1", "Other-8.1"]
    assert not any("notes/补充.md" in w for w in r["warnings"])


def test_markdown_paths_only_suppress_path_warnings():
    warnings = []
    assert ids(
        "`Plan.md`、`notes/分布式/笔记.md#标题`、`EXP-002-Q01/Q02`、`坏编号`",
        False,
        warnings,
        "JVM-2.8",
    ) == ["EXP-002-Q01", "EXP-002-Q02"]
    assert warnings == ["JVM-2.8 无法解析来源 ID：坏编号"]
