from bagu.db import connect
from bagu.importer.sync import Batch, parse
from bagu.main import create_app
from bagu.models import Settings, tier
from bagu.paper import Options, build
from bagu.scheduler import daily
from fastapi.testclient import TestClient

PROJECT = "projects/Polaris/00_项目考点速记.md"
NOTE = """## 0. 先背这一节：口径
### 0.1 数据口径
指标要带条件
### 0.2 别说
未上线的内容
## 1. 介绍
### 1.1 开场
来源：项目追问模式 ML-BYTE-P18、TX-P01、`BD-P01`、`TX-P01`
**30 秒版：** 一个回答
**得分点：** 项目背景
## 2. 架构
### 2.1 恢复
来源：简历第 4 条
**30 秒版：** 恢复步骤
**得分点：** 重试条件
"""
TABLE = """| `P18` 描述 | 55 | 字节 |
### 腾讯
| `TX-P01` 描述 | 25 | 腾讯 |
### 百度
| `BD-P01` 描述 | 9 | 百度 |
"""
FILES = {
    PROJECT: NOTE,
    "project-questions.md": TABLE,
    "topics-detail.md": "- `ML-BYTE-P18`（字节，54 篇）介绍\n- `TX-P01`（腾讯，20 篇）介绍",
}


def test_three_companies_and_resume():
    warnings = []
    cards, _ = parse(Batch(files=FILES), warnings)
    assert not warnings
    intro, hook = cards[-2:]
    assert intro["freq"] == 89 and intro["freq_by_company"] == {
        "字节": 55,
        "腾讯": 25,
        "百度": 9,
    }
    assert len(intro["refs"]) == 3
    assert hook["hook"] and hook["freq"] == 0 and tier(hook, Settings()) == "core"
    parse(Batch(files={**FILES, PROJECT: NOTE.replace("BD-P01", "BD-P99")}), warnings)
    assert warnings == ["Polaris-1.1 来源缺失 BD-P99"]


def apply_notes(c, files):
    body = {"files": files}
    preview = c.post("/api/import/preview", json=body).raise_for_status().json()
    result = (
        c.post("/api/import/apply", json={**body, "token": preview["token"]})
        .raise_for_status()
        .json()
    )
    assert result == preview
    return result


def test_reference_view_only(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as c:
        assert not apply_notes(c, FILES)["warnings"]
        qs = c.get("/api/questions").json()
        assert len(qs) == 4 and not any(q["paused"] for q in qs)
        assert [q["answer_detail"] for q in qs if q.get("reference")] == [
            "指标要带条件",
            "未上线的内容",
        ]
        cfg = Settings(projects=True, tiers=["core", "common", "extended"])
        today = "2026-12-29"
        qs[0]["due"] = today
        due, new = daily(qs, today, cfg)
        assert not due and {q["id"] for q in new} == {"Polaris-1.1", "Polaris-2.1"}
        paper, _ = build(
            qs, Options(projects=True, tiers=cfg.tiers, project_ratio=1), today, {}
        )
        assert {b["main"]["id"] for b in paper} == {"Polaris-1.1", "Polaris-2.1"}
        assert (
            c.post(
                "/api/sessions", json={"kind": "drill", "ids": [qs[0]["uid"]]}
            ).status_code
            == 400
        )


def test_rewrite_obsolete_project_keeps_attempts_separate(tmp_path):
    path = tmp_path / "test.db"
    with TestClient(create_app(path)) as c:
        apply_notes(c, {PROJECT: "> 本文件已过时\n## 1. 介绍\n### 1.1 旧问题\n旧答案"})
        old = c.get("/api/questions").json()[0]
        with connect(path, True) as db:
            db.execute("update question set reps=5")
        report = apply_notes(c, FILES)
        assert report["removed"] == ["Polaris-1.1"] and len(report["added"]) == 4
        with connect(path) as db:
            assert tuple(
                db.execute(
                    "select active,reps from question where uid=?", (old["uid"],)
                ).fetchone()
            ) == (0, 5)
        assert all(
            not q["reps"] and q["uid"] != old["uid"]
            for q in c.get("/api/questions").json()
        )
        assert apply_notes(c, FILES)["unchanged"] == 4
        bad = {**FILES, PROJECT: NOTE.replace("1.1 开场", "1.1 新问题")}
        assert c.post("/api/import/preview", json={"files": bad}).status_code == 400
