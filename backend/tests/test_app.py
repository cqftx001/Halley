import pytest
from bagu.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as c:
        yield c


def test_health(client, tmp_path):
    assert client.get("/api/health").json()["database"] == "ok"
    assert (
        client.get("/api/health", headers={"Origin": "https://example.org"}).status_code
        == 403
    )
    create_app(tmp_path / "test.db")


def add(c, cards):
    body = {"cards": cards}
    r = c.post("/api/import/preview", json=body)
    assert r.status_code == 200, r.text
    result = c.post("/api/import/apply", json=dict(body, token=r.json()["token"]))
    assert result.status_code == 200, result.text


def cards(n=1):
    return [
        {
            "id": f"Demo-{i}.1",
            "title": f"测试{i}",
            "topic": f"知识点{i}",
            "freq": 20 - i,
            "answer_short": "参考内容",
            "points": ["甲", "乙"],
        }
        for i in range(n)
    ]


def test_bank(client):
    assert client.get("/api/questions").json() == []
    add(client, cards())
    assert client.get("/api/questions").json()[0]["tier"] == "core"
    assert client.post("/api/backup").status_code == 200
    assert client.get("/api/import/runs").json()[0]["added"] == ["Demo-0.1"]


def test_daily_flow(client):
    add(client, cards(10))
    start = lambda: client.post("/api/sessions", json={}).json()
    s = start()
    assert s["goal"] == 8 and s == start()
    for i in range(9):
        body = {
            "turn": s["turn"],
            "mode": "self",
            "answer": "不会" if i in (0, 8) else "会",
        }
        first = client.post("/api/attempts", json=body)
        assert first.status_code == 200, first.text
        assert client.post("/api/attempts", json=body).json() == first.json()
        s = start()
    assert not s["item"] and s["done"] == 8 and s["answered"] == 9
    assert client.get("/api/today").json()["checked"]
    assert client.get("/api/questions").json()[0]["lapses"] == 1


def test_no_grader(client):
    client.put("/api/settings", json={"model": ""})
    add(client, cards())
    t = client.post("/api/sessions", json={}).json()["turn"]
    assert (
        client.post(
            "/api/attempts", json={"turn": t, "mode": "text", "answer": "回答"}
        ).status_code
        == 400
    )
    assert client.get("/api/today").json()["done"] == 0


def test_pack(client):
    add(client, cards(2))
    pack = client.post("/api/packs/mcq/export", json={"ids": [1, 2]}).json()["packs"][0]
    m = {
        "type": "single",
        "stem": "选项",
        "options": list("甲乙丙丁"),
        "answer": [0],
        "explanations": list("对错错错"),
        "point_refs": [0],
    }
    other = dict(m, type="multiple", answer=[0, 2])
    items = [{"question_id": "Demo-0.1", "mcqs": [m, other]}]
    for bad in [
        {"options": ["a"] * 4},
        {"answer": [4]},
        {"explanations": []},
        {"point_refs": [3]},
        {"answer": [0, 0]},
    ]:
        items.append({"question_id": "Demo-1.1", "mcqs": [dict(m, **bad), other]})
    r = client.post(
        "/api/packs/mcq/import", json={"pack_id": pack["pack_id"], "items": items}
    ).json()
    assert len(r["errors"]) == 5 and len(r["accepted"]) == 1
    for selected, passed in [([0], True), ([0], False), ([2, 0], True)]:
        s = client.post("/api/sessions", json={"kind": "drill", "ids": [1]}).json()
        r = client.post(
            "/api/attempts",
            json={"turn": s["turn"], "mode": "mcq", "choices": selected},
        )
        assert r.json()["passed"] == passed


def test_sync_while_exercising(client):
    add(client, cards(2))
    state = client.post("/api/sessions", json={}).json()
    add(client, [dict(cards()[0], paused=True)])
    assert (
        client.post(
            "/api/attempts",
            json={"turn": state["turn"], "mode": "self", "answer": "会"},
        ).status_code
        == 400
    )
    fresh = client.post("/api/sessions", json={}).json()
    assert fresh["goal"] == 1 and fresh["item"]["id"] == "Demo-1.1"
    add(client, [dict(cards(2)[1], answer_short="内容修订")])
    assert not client.get("/api/today").json()["checked"]
    assert (
        client.post("/api/sessions", json={}).json()["item"]["answer_short"]
        == "内容修订"
    )


def test_stale_pack(client):
    add(client, cards())
    key = client.post("/api/packs/mcq/export", json={"ids": [1]}).json()["packs"][0][
        "pack_id"
    ]
    add(client, [dict(cards()[0], points=["新评分依据"])])
    one = {
        "type": "single",
        "stem": "选项",
        "options": list("甲乙丙丁"),
        "answer": [0],
        "explanations": list("对错错错"),
        "point_refs": [0],
    }
    r = client.post(
        "/api/packs/mcq/import",
        json={
            "pack_id": key,
            "items": [
                {
                    "question_id": "Demo-0.1",
                    "mcqs": [one, dict(one, type="multiple", answer=[1, 2])],
                }
            ],
        },
    )
    assert not r.json()["accepted"] and "变更" in r.json()["errors"][0]


def test_text_pass_and_gate(client, monkeypatch, tmp_path):
    from bagu import practice
    from bagu.db import connect

    add(client, cards())
    s = client.post("/api/sessions", json={}).json()
    # 模拟到达回忆门槛，单独验证数据库事务，不调用真实模型。
    path = tmp_path / "test.db"
    with connect(path, True) as db:
        db.execute("update question set stage=3,reps=2,level=1")
    r = client.post(
        "/api/attempts", json={"turn": s["turn"], "mode": "self", "answer": "会"}
    )
    assert r.json()["stage"] == 3

    def fake(*args):
        with connect(path, True):
            pass
        return {"passed": True, "score": 1, "comment": "通过"}

    monkeypatch.setattr(practice, "grade", fake)
    s = client.post("/api/sessions", json={"kind": "drill", "ids": [1]}).json()
    r = client.post(
        "/api/attempts", json={"turn": s["turn"], "mode": "text", "answer": "回答"}
    )
    assert (
        r.json()["stage"] == 4 and client.get("/api/questions").json()[0]["level"] == 2
    )


def test_no_questions(client):
    assert not client.get("/api/today").json()["checked"]
    assert client.post("/api/sessions", json={}).status_code == 400
    assert client.get("/api/today").json()["days"] == {}


def test_local_sync(client, tmp_path):
    from bagu.importer.parser import CATS

    for filename in ("topics.md", "topics-detail.md", "project-questions.md"):
        (tmp_path / "index").mkdir(exist_ok=True)
        (tmp_path / "index" / filename).write_text("索引")
    for cat in CATS:
        name = (
            f"projects/{cat}/00_项目考点速记.md"
            if cat in ("StreamHub", "Polaris")
            else f"notes/{cat}/00_面经{cat}题速记.md"
        )
        file = tmp_path / name
        file.parent.mkdir(parents=True)
        file.write_text("## 2. 主题\n### 2.1 问题\n**30 秒版：** 答案")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "points_all.json").write_text('{"Java-2.1":["评分"]}')
    client.put(
        "/api/settings", json={"interview": str(tmp_path), "mynotes": str(tmp_path)}
    )
    preview = client.post("/api/import/preview", json={"local": True}).json()
    assert len(preview["added"]) == 12
    file.write_text(file.read_text() + "改")
    r = client.post(
        "/api/import/apply", json={"local": True, "token": preview["token"]}
    )
    assert r.status_code == 400 and client.get("/api/questions").json() == []
    file.unlink()
    assert client.post("/api/import/preview", json={"local": True}).status_code == 400


def test_continuous_days(client, tmp_path):
    from datetime import date, timedelta

    from bagu.db import connect
    from bagu.scheduler import day

    with connect(tmp_path / "test.db", True) as db:
        for i in range(1, 61):
            db.execute(
                "insert into checkin values(?,?,?)",
                (
                    (date.fromisoformat(day()) - timedelta(days=i)).isoformat(),
                    8,
                    4 if i == 9 else 8,
                ),
            )
    t = client.get("/api/today").json()
    assert t["streak"] == 8 and t["wins"] == 59


def test_static(client):
    import re

    from bagu.db import ROOT

    if not (ROOT / "frontend/dist/index.html").exists():
        pytest.skip("尚未构建静态文件")
    page = client.get("/")
    assert page.status_code == 200 and "Halley" in page.text
    assets = re.findall(r'"/assets/[^"]+"', page.text)
    assert len(assets) >= 2
    for asset in assets:
        assert client.get(asset.strip('"')).status_code == 200


def test_ten_cards(client):
    add(client, cards(10))
    s = client.post(
        "/api/sessions", json={"kind": "drill", "ids": list(range(1, 11))}
    ).json()
    for _ in range(10):
        assert (
            client.post(
                "/api/attempts",
                json={"turn": s["turn"], "mode": "self", "answer": "会"},
            ).status_code
            == 200
        )
        s = client.get(f"/api/sessions/{s['sid']}/next").json()
    assert s["correct"] == 10 and s["item"] is None
    assert all(
        q["stage"] == 1 and q["reps"] == 1 for q in client.get("/api/questions").json()
    )
    assert not client.get("/api/today").json()["checked"]


def test_point_review_with_many_points(client):
    pts = list("甲乙丙丁戊己庚")
    add(client, [dict(cards()[0], points=pts)])
    s = client.post("/api/sessions", json={}).json()
    url = f"/api/turns/{s['turn']}/points"
    answer = {"turn": s["turn"], "mode": "points", "choices": list(range(len(pts)))}
    assert client.post("/api/attempts", json=answer).status_code == 400
    assert client.post(url).json() == {"options": pts, "quiz": False}
    assert client.get("/api/today").json()["done"] == 0
    for bad in [[0, 0], [-1], [7]]:
        assert (
            client.post("/api/attempts", json=dict(answer, choices=bad)).status_code
            == 400
        )
    result = client.post("/api/attempts", json=answer).json()
    assert result["passed"] and result["stage"] == 1
    assert client.post("/api/attempts", json=answer).json() == result
    assert client.get("/api/questions").json()[0]["level"] == 1
    assert client.get("/api/today").json()["done"] == 1


def test_guided_cant_advance(client, tmp_path, monkeypatch):
    from bagu import practice
    from bagu.db import connect

    add(client, cards())
    with connect(tmp_path / "test.db", True) as db:
        db.execute("update question set stage=3, reps=2, level=1, due='2020-01-01'")
    monkeypatch.setattr(
        practice, "grade", lambda *args: {"passed": True, "comment": "正确", "score": 1}
    )
    for mode in ["points", "text"]:
        s = client.post("/api/sessions", json={"kind": "drill", "ids": [1]}).json()
        r = client.post(f"/api/turns/{s['turn']}/points").json()
        assert client.get(f"/api/sessions/{s['sid']}/next").json()["point_review"] == r
        answer = {"mode": mode, "turn": s["turn"], "answer": "甲乙", "choices": [0, 1]}
        result = client.post("/api/attempts", json=answer).json()
        assert result["passed"] and result["stage"] == 3
        q = client.get("/api/questions").json()[0]
        assert q["level"] == 1 and q["due"] == "2020-01-01"


def test_point_quiz(client):
    add(client, cards())
    key = client.post("/api/packs/mcq/export", json={"ids": [1]}).json()["packs"][0][
        "pack_id"
    ]
    m = {
        "type": "single",
        "stem": "示例",
        "options": list("子丑寅卯"),
        "answer": [0],
        "explanations": list("对错错错"),
        "point_refs": [0],
    }

    def upload(text):
        multi = dict(
            m,
            type="multiple",
            answer=[0, 1],
            point_distractors=[{"text": text, "why": "与事实不符"}],
        )
        return client.post(
            "/api/packs/mcq/import",
            json={
                "pack_id": key,
                "items": [{"question_id": "Demo-0.1", "mcqs": [m, multi]}],
            },
        ).json()

    assert upload("甲")["errors"]
    assert upload("丙")["accepted"]
    s = client.post("/api/sessions", json={}).json()
    url = f"/api/turns/{s['turn']}/points"
    review = client.post(url).json()
    assert review == client.post(url).json() and review["quiz"]
    selected = [review["options"].index(p) for p in "甲丙"]
    r = client.post(
        "/api/attempts", json={"turn": s["turn"], "mode": "points", "choices": selected}
    ).json()
    assert not r["passed"] and len(r["errors"]) == 1
    assert [p["verdict"] for p in r["points"]] == ["hit", "miss"]
    retry = client.post("/api/sessions", json={}).json()
    assert retry["retry"]
    client.post(f"/api/turns/{retry['turn']}/points")
    assert not client.post(
        "/api/attempts", json={"turn": retry["turn"], "mode": "points", "choices": []}
    ).json()["passed"]
    assert client.get("/api/today").json()["done"] == 1


def test_unavailable_points(client):
    add(client, [dict(cards()[0], points=[])])
    s = client.post("/api/sessions", json={}).json()
    assert client.post(f"/api/turns/{s['turn']}/points").status_code == 400
    assert client.get("/api/today").json()["done"] == 0
