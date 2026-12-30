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


def mcq_pair():
    m = {
        "type": "single",
        "stem": "选项",
        "options": list("甲乙丙丁"),
        "answer": [0],
        "explanations": list("对错错错"),
        "point_refs": [0],
    }
    return m, dict(m, type="multiple", answer=[0, 2])


def test_pack(client):
    add(client, cards(2))
    pack = client.post("/api/packs/mcq/export", json={"ids": [1, 2]}).json()["packs"][0]
    m, other = mcq_pair()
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
    for texts, passed in [("甲", True), ("甲", False), ("丙甲", True)]:
        s = client.post("/api/sessions", json={"kind": "drill", "ids": [1]}).json()
        selected = [s["mcq"]["options"].index(t) for t in texts]
        r = client.post(
            "/api/attempts",
            json={"turn": s["turn"], "mode": "mcq", "choices": selected},
        )
        assert r.json()["passed"] == passed


def test_pack_maps_answers_and_explanations(client, monkeypatch):
    from bagu import packs

    # 固定四次不同的洗牌结果，避免随机撞位导致测试偶尔失败。
    orders = iter([[1, 3, 0, 2], [3, 2, 1, 0], [2, 0, 3, 1], [1, 0, 2, 3]])

    def permute(order):
        order[:] = next(orders)

    monkeypatch.setattr(packs, "shuffle", permute)
    add(client, cards(2))
    out = client.post("/api/packs/mcq/export", json={"ids": [1, 2]}).json()
    assert "正确选项的位置要随机" in out["prompt"]
    pair = mcq_pair()
    for m in pair:
        m["explanations"] = list("ABCD")
    body = {
        "pack_id": out["packs"][0]["pack_id"],
        "items": [{"question_id": q["id"], "mcqs": pair} for q in cards(2)],
    }
    assert len(client.post("/api/packs/mcq/import", json=body).json()["accepted"]) == 2
    positions = []
    for uid in [1, 2]:
        stored = client.get(f"/api/questions/{uid}/history").json()["choices"]
        for q in stored:
            assert q["point_refs"] == [0]
            assert dict(zip(q["options"], q["explanations"], strict=True)) == dict(
                zip("甲乙丙丁", "ABCD", strict=True)
            )
            expected = {"甲"} if q["type"] == "single" else {"甲", "丙"}
            assert {q["options"][i] for i in q["answer"]} == expected
            if q["type"] == "single":
                positions.append(q["answer"][0])
    assert positions == [2, 1]


def test_sweep_without_packs(client):
    sample = cards(7)
    for q in sample:
        q["freq"] = 1
    sample[1]["freq"] = 3
    sample[2]["points"] = []
    sample[3]["paused"] = True
    sample[4]["project"] = True
    sample[5]["freq"] = 5
    sample[6]["reference"] = True
    add(client, sample)
    assert client.get("/api/today").json()["sweep"] == 2
    s = client.post("/api/sessions", json={"kind": "sweep"}).json()
    assert s["goal"] == 2 and s["item"]["id"] == "Demo-1.1"
    assert not s["mcq"] and "point_review" not in s
    answer = {"turn": s["turn"], "mode": "points", "choices": [0, 1]}
    assert client.post("/api/attempts", json=answer).status_code == 400
    url = f"/api/turns/{s['turn']}/points"
    assert client.post(url).json() == {"options": ["甲", "乙"], "quiz": False}
    for mode in ("text", "self", "mcq"):
        body = dict(answer, mode=mode, answer="会")
        assert client.post("/api/attempts", json=body).status_code == 400
    result = client.post("/api/attempts", json=answer).json()
    assert result["passed"] and result["stage"] == 1
    today = client.get("/api/today").json()
    assert today["sweep"] == 1 and not today["checked"]
    learned = client.get("/api/questions").json()[1]
    assert learned["level"] == 1 and learned["reps"] == 1


def test_sweep_prefers_mcq_for_each_turn(client):
    add(client, [dict(q, freq=3 - i) for i, q in enumerate(cards(2))])
    pack = client.post("/api/packs/mcq/export", json={"ids": [1]}).json()["packs"][0]
    item = {"question_id": "Demo-0.1", "mcqs": mcq_pair()}
    upload = {"pack_id": pack["pack_id"], "items": [item]}
    assert client.post("/api/packs/mcq/import", json=upload).json()["accepted"]
    s = client.post("/api/sessions", json={"kind": "sweep"}).json()
    assert s["mcq"] and s["goal"] == 2
    assert client.post(f"/api/turns/{s['turn']}/points").status_code == 400
    answer = {
        "turn": s["turn"],
        "mode": "mcq",
        "choices": [s["mcq"]["options"].index("甲")],
    }
    for mode in ("points", "text", "self"):
        body = dict(answer, mode=mode, answer="会")
        assert client.post("/api/attempts", json=body).status_code == 400
    result = client.post("/api/attempts", json=answer).json()
    assert result["passed"] and result["stage"] == 1
    second = client.get(f"/api/sessions/{s['sid']}/next").json()
    assert not second["mcq"] and second["item"]["id"] == "Demo-1.1"
    assert client.post(f"/api/turns/{second['turn']}/points").is_success


def test_sweep_takes_ten_highest_frequencies(client):
    client.put("/api/settings", json={"core": 30, "common": 25}).raise_for_status()
    add(client, [dict(q, freq=i) for i, q in enumerate(cards(12))])
    assert client.get("/api/today").json()["sweep"] == 10
    s = client.post("/api/sessions", json={"kind": "sweep"}).json()
    assert s["goal"] == 10
    for freq in range(11, 1, -1):
        assert s["item"]["freq"] == freq
        client.post(f"/api/turns/{s['turn']}/points").raise_for_status()
        body = {"turn": s["turn"], "mode": "points", "choices": [0, 1]}
        client.post("/api/attempts", json=body).raise_for_status()
        s = client.get(f"/api/sessions/{s['sid']}/next").json()
    assert s["item"] is None and client.get("/api/today").json()["sweep"] == 2


@pytest.mark.parametrize("reveal, level", [(False, 2), (True, 1)])
def test_recall_depends_on_reveal(client, monkeypatch, reveal, level):
    from bagu import practice

    add(client, cards())
    s = client.post("/api/sessions", json={}).json()
    assert "point_review" not in s
    if reveal:
        client.post(f"/api/turns/{s['turn']}/points").raise_for_status()
    monkeypatch.setattr(practice, "grade", lambda *args: {"passed": True})
    answer = {"turn": s["turn"], "mode": "text", "answer": "甲乙"}
    result = client.post("/api/attempts", json=answer).json()
    assert result["stage"] == 1
    assert client.get("/api/questions").json()[0]["level"] == level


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


def test_stats_drill(client):
    sample = cards(3)
    sample[1].update(id="Demo-0.2", topic=sample[0]["topic"])
    add(client, sample)
    first, second, other = [q["uid"] for q in client.get("/api/questions").json()]

    def attempt(uid, answer):
        s = client.post("/api/sessions", json={"kind": "drill", "ids": [uid]}).json()
        assert client.post(
            "/api/attempts", json={"turn": s["turn"], "mode": "self", "answer": answer}
        ).is_success
        return s["sid"]

    sid = attempt(second, "不会")
    retry = client.get(f"/api/sessions/{sid}/next").json()
    assert retry["retry"]
    client.post(
        "/api/attempts", json={"turn": retry["turn"], "mode": "self", "answer": "会"}
    ).raise_for_status()
    attempt(first, "会")
    attempt(other, "会")
    assert not client.get("/api/today").json()["weak"]
    attempt(first, "会")
    report = client.get("/api/stats").json()
    assert (
        report["weak"]
        == client.get("/api/today").json()["weak"]
        == [
            {
                "key": "Demo-0",
                "topic": "知识点0",
                "total": 3,
                "passed": 2,
                "lapses": 1,
                "ids": [second, first],
            }
        ]
    )
    assert report["mistakes"] == [second]
    assert report["levels"]["core"] == [1, 2, 0, 0]
    assert report["categories"] == {"Demo": {"total": 3, "mastered": 0}}
    assert len(report["days"]) == 30 and report["days"][-1]["total"] == 4
    s = client.post(
        "/api/sessions", json={"kind": "drill", "ids": report["weak"][0]["ids"]}
    ).json()
    assert s["goal"] == 2 and s["item"]["uid"] == second


def test_stats_window(client, tmp_path):
    from bagu.db import connect
    from bagu.stats import summarize

    add(client, cards(8))
    pool = client.get("/api/questions").json()
    pool[0]["paused"] = True
    pool[1]["level"] = 3
    with connect(tmp_path / "test.db", True) as db:
        for q in pool:
            for stamp in (
                "2026-12-31",
                "2027-01-01",
                "2027-01-30",
                "2027-01-30",
                "2027-01-31",
            ):
                tid = db.execute(
                    "insert into turn(uid,version) values(?,?)",
                    (q["uid"], q["version"]),
                ).lastrowid
                db.execute(
                    "insert into attempt(turn_id,day,passed) values(?,?,?)",
                    (tid, stamp, int(q == pool[1])),
                )
        report = summarize(db, pool, "2027-01-30")
    assert report["categories"]["Demo"] == {"total": 7, "mastered": 1}
    assert [d["total"] for d in report["days"]] == [7] + [0] * 28 + [14]
    assert len(report["weak"]) == 5
    assert all(
        g["total"] == 3 and g["passed"] == 0 and pool[0]["uid"] not in g["ids"]
        for g in report["weak"]
    )
