import httpx
import pytest
from bagu import interview
from bagu.decision import choose
from bagu.main import create_app
from bagu.models import Settings
from fastapi.testclient import TestClient
from test_app import add, cards


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as c:
        yield c


def seed(c, n=3):
    sample = cards(n)
    for i, q in enumerate(sample):
        q.update(id=f"Demo-1.{i + 1}", topic="缓存")
    add(c, sample)
    return sample


def start(c):
    r = c.post("/api/mock", json={})
    assert r.is_success, r.text
    return r.json()


def post(c, s, **kwargs):
    return c.post(
        f"/api/mock/{s['sid']}/answer",
        json={"step": len(s["history"]), "answer": "示例回答", **kwargs},
    )


@pytest.mark.parametrize(
    "target,depth,source,selected",
    [
        ("bad", 0, "rule", "b"),
        ("a", 1, "rule", "b"),
        ("c", 2, "rule", None),
        ("timeout", 0, "rule", "b"),
        ("c", 1, "model", "c"),
    ],
)
def test_decision(target, depth, source, selected):
    def respond(req):
        if target == "timeout":
            raise httpx.ReadTimeout("timeout")
        msg = '{"action":"follow_up","question_id":"' + target + '","reason":"继续"}'
        return httpx.Response(200, json={"choices": [{"message": {"content": msg}}]})

    pool = [{"id": k, "title": "问题", "freq": 10 - i} for i, k in enumerate("abc")]
    d = choose(
        pool[0],
        pool[0],
        "答案",
        {"passed": True, "score": 1},
        pool,
        {"a"},
        depth,
        Settings(),
        httpx.MockTransport(respond),
    )
    assert (d["by"], d["question_id"]) == (source, selected)


def fake_grade(q, answer, cfg):
    return {
        "score": 1.0,
        "passed": True,
        "points": [
            {"index": i, "verdict": "hit", "evidence": "回答"}
            for i in range(len(q["points"]))
        ],
        "errors": [],
        "comment": "通过",
    }


def test_mock_graded(client, monkeypatch):
    monkeypatch.setattr(interview, "grade", fake_grade)
    monkeypatch.setattr(
        interview,
        "choose",
        lambda *args: choose(
            *args, transport=httpx.MockTransport(lambda req: httpx.Response(503))
        ),
    )
    seed(client, 4)
    s = start(client)
    assert not s["history"] and "points" not in s["current"] and "blocks" not in s
    assert client.post("/api/mock", json={}).status_code == 400
    assert client.get(f"/api/sessions/{s['sid']}/next").status_code == 400
    for i in range(3):
        assert s["depth"] == i
        r = post(client, s)
        assert r.is_success, r.text
        replay = post(client, s).json()
        assert replay["history"] == r.json()["history"]
        assert post(client, s, answer="重复").status_code == 400
        s = r.json()
        assert client.get(f"/api/mock/{s['sid']}").json()["history"] == s["history"]
    assert s["finished"] and len(s["history"]) == 3
    assert [q["level"] for q in client.get("/api/questions").json()] == [3, 2, 2, 0]
    assert client.get("/api/stats").json()["days"][-1]["total"] == 3
    assert not client.get("/api/today").json()["checked"]
    assert start(client)["current"]["id"] == "Demo-1.4"


def test_embedded(client, monkeypatch):
    monkeypatch.setattr(interview, "grade", fake_grade)
    q = cards()[0]
    q["follow_ups"] = [{"q": "补充问题", "a": "参考"}]
    add(client, [q])
    s = post(client, start(client), rating="会").json()
    assert s["current"]["title"] == "补充问题"
    assert post(client, s, rating="会").status_code == 400
    r = post(client, s).json()
    assert r["finished"] and r["history"][-1]["result"]["passed"] is None
    card = client.get("/api/questions").json()[0]
    assert card["level"] == card["reps"] == 1
    assert client.post("/api/mock", json={}).status_code == 400


def test_deadline(client, monkeypatch):
    seed(client)
    monkeypatch.setattr(interview, "clock", lambda: 1000)
    s = start(client)
    monkeypatch.setattr(interview, "clock", lambda: 2800)
    assert post(client, s, rating="会").status_code == 400
    assert client.get("/api/mock").json()[0]["finished"]
    assert client.get(f"/api/mock/{s['sid']}").json()["current"] is None
    assert start(client)["current"]["id"] == "Demo-1.2"


def test_sync_during_grade(client, monkeypatch):
    sample = seed(client, 1)
    s = start(client)

    def change(q, answer, cfg):
        sample[0]["points"] = ["变更"]
        add(client, sample)
        return fake_grade(q, answer, cfg)

    monkeypatch.setattr(interview, "grade", change)
    r = post(client, s)
    assert r.status_code == 400 and "变更" in r.text
    assert not client.get("/api/questions").json()[0]["reps"]
    assert client.post(f"/api/mock/{s['sid']}/end").json()["finished"]
