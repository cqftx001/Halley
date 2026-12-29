from bagu.importer.parser import parse_note
from bagu.main import create_app
from fastapi.testclient import TestClient

NOTE = """## 1. 缓存
### 1.1 第一题
**30 秒版（列表）：**

1. 读取缓存
2. **未命中** 时回源

- 回填
**得分点：** 读｜写
**追问：过期？** 重建
**接回项目：** 不收录
### 1.2 第二题
**30 秒版：**
- 甲
- 乙
### 1.3 第三题
**30 秒版：** 同行
正文
### 1.4 无短答
**30 秒版：**
**展开：** 只有展开
"""


def test_short_boundaries():
    first, second, third, last = parse_note(NOTE, "Redis", {})
    assert first.answer_short == "1. 读取缓存\n2. **未命中** 时回源\n\n- 回填"
    assert first.points == ["读", "写"] and first.follow_ups == [
        {"q": "过期？", "a": "重建"}
    ]
    assert not first.answer_detail and not second.answer_detail
    assert second.answer_short == "- 甲\n- 乙"
    assert (third.answer_short, third.answer_detail) == ("同行", "正文")
    assert not last.answer_short and last.answer_detail == "**展开：** 只有展开"


def test_export_multiline(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as c:
        body = {"files": {"notes/Redis/00_测试.md": NOTE, "topics-detail.md": "索引"}}
        r = c.post("/api/import/preview", json=body).json()
        assert [s for s in r["warnings"] if "缺少短答" in s] == ["Redis-1.4 缺少短答"]
        c.post(
            "/api/import/apply", json={**body, "token": r["token"]}
        ).raise_for_status()
        pack = c.post("/api/packs/mcq/export", json={"ids": [1]}).json()
        assert "回填" in pack["packs"][0]["input"][0]["answer_short"]
