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
    assert d.get("fallback_reason") == {
        "bad": "追问编号不在候选池",
        "a": "追问编号已问过",
        "timeout": "模型请求超时",
    }.get(target)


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


def test_report_export(client, tmp_path):
    seed(client, 2)
    s = start(client)
    url = f"/api/mock/{s['sid']}/"
    assert client.get(url + "report").status_code == 400
    s = post(client, s, rating="会").json()
    s = post(client, s, rating="模糊").json()
    assert s["finished"]
    report = client.get(url + "report").json()["summary"]
    assert report["categories"] == {"Demo": {"total": 2, "passed": 1}}
    assert report["average"] is None and report["weak"] == ["缓存"]
    assert report["decisions"] == {"rule": 2}
    assert report["fallback_count"] == 0
    dest = tmp_path / "exports" / f"{s['day']}-综合-面试复盘第{s['sid']}场.md"
    for _ in range(2):
        assert client.post(url + "export").json()["file"] == str(dest)
        assert client.post(url + "review").json()["scheduled"] == 1
    assert client.get("/api/questions").json()[1]["lapses"] == 1
    content = dest.read_text()
    assert all(
        v in content for v in ["示例回答", "✅", "🟡", "追问 1", "回答要点", s["day"]]
    )
    assert all(not ch.isascii() or not ch.isalpha() for ch in content)
    dest.write_text("人工编辑")
    assert client.post(url + "export").status_code == 400
    assert dest.read_text() == "人工编辑"


def test_old_report_cannot_overwrite_newer_progress(client):
    seed(client, 1)
    s = post(client, start(client), rating="不会").json()
    t = client.post("/api/sessions", json={"kind": "drill", "ids": [1]}).json()
    client.post(
        "/api/attempts", json={"turn": t["turn"], "mode": "self", "answer": "会"}
    ).raise_for_status()
    before = client.get("/api/questions").json()
    assert client.post(f"/api/mock/{s['sid']}/review").json()["skipped"] == 1
    assert client.get("/api/questions").json() == before


def test_full_interview(client, monkeypatch):
    monkeypatch.setattr(interview, "grade", fake_grade)
    add(client, cards(8))
    s = start(client)
    for i in range(7):
        assert s["index"] == i
        s = post(client, s).json()
    assert s["finished"]
    stats = client.get(f"/api/mock/{s['sid']}/report").json()["summary"]
    assert stats["average"] == 1 and stats["passed"] == stats["graded"] == 7


def test_inflight_answer_counts_but_cannot_extend_time(client, monkeypatch):
    seed(client, 2)
    monkeypatch.setattr(interview, "clock", lambda: 1000)
    s = start(client)

    def slow(q, answer, cfg):
        monkeypatch.setattr(interview, "clock", lambda: 2805)
        return fake_grade(q, answer, cfg)

    monkeypatch.setattr(interview, "grade", slow)
    final = post(client, s).json()
    assert final["finished"] and final["elapsed"] == 1800
    assert len(final["history"]) == 1 and final["history"][0]["result"]["passed"]
    assert start(client)["current"]["id"] == "Demo-1.2"


def test_local_export_only(client, tmp_path):
    seed(client, 1)
    s = post(client, start(client), rating="会").json()
    other = tmp_path / "题源"
    other.mkdir()
    (tmp_path / "exports").symlink_to(other, target_is_directory=True)
    assert client.post(f"/api/mock/{s['sid']}/export").status_code == 400
    assert not list(other.iterdir())


@pytest.mark.parametrize("override,expected", [(None, 73), (25, 25)])
@pytest.mark.parametrize(
    "wrapper",
    ["<think>第一行\n第二行</think>\n{}", "```json\n{}\n```", "<think>未闭合\n{}"],
)
def test_decision_think_prefix_and_timeout(override, expected, wrapper):
    def reply(req):
        assert req.extensions["timeout"]["read"] == expected
        content = wrapper.format('{"action":"next","reason":"已覆盖"}')
        return httpx.Response(
            200, json={"choices": [{"message": {"content": content}}]}
        )

    pool = [
        {"id": "a", "title": "主问题", "freq": 3},
        {"id": "b", "title": "追问", "freq": 2},
    ]
    cfg = Settings(timeout=73, decision_timeout=override)
    d = choose(
        pool[0],
        pool[0],
        "回答",
        {"score": 1, "passed": True},
        pool,
        {"a"},
        0,
        cfg,
        httpx.MockTransport(reply),
    )
    assert d["by"] == "model" and d["action"] == "next" and "fallback_reason" not in d


def test_report_separates_fallbacks_from_limits(client, monkeypatch, tmp_path):
    def respond(req):
        if "第一次" in req.content.decode():
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": '{"action":"follow_up","question_id":"Demo-1.2","reason":"继续"}'
                            }
                        }
                    ]
                },
            )
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(interview, "grade", fake_grade)
    monkeypatch.setattr(
        interview,
        "choose",
        lambda *args: choose(*args, transport=httpx.MockTransport(respond)),
    )
    seed(client, 4)
    s = post(client, start(client), answer="第一次").json()
    s = post(client, s).json()
    s = post(client, s).json()
    url = f"/api/mock/{s['sid']}/"
    summary = client.get(url + "report").json()["summary"]
    assert summary["decisions"] == {"model": 1, "rule": 2}
    assert summary["fallback_count"] == 1 and summary["fallback_reasons"] == {
        "模型请求超时": 1
    }
    from pathlib import Path

    report = Path(client.post(url + "export").json()["file"]).read_text()
    assert "模型请求超时 1 次" in report and "模型决策 1 次" in report


def test_project_openings_rotate_after_seen_window(client, monkeypatch):
    sample = cards(2)
    for q, name, freq in zip(sample, ["Polaris", "SH"], [90, 20]):
        q.update(
            id=f"{name}-1.1",
            project=True,
            freq=freq,
            refs=[
                {"id": "TX-P01", "company": "腾讯", "text": "介绍项目", "count": freq}
            ],
        )
    add(client, sample)

    # Both intros are back in the pool each time. Only the first was shown.
    openings = []
    for stamp in ("01", "08", "15", "22"):
        monkeypatch.setattr(interview, "day", lambda stamp=stamp: f"2026-12-{stamp}")
        s = client.post("/api/mock", json={"projects": True}).raise_for_status().json()
        openings.append(s["current"]["id"])
        assert len(s["topics"]) == 2
        client.post(f"/api/mock/{s['sid']}/end").raise_for_status()
    assert openings == ["Polaris-1.1", "SH-1.1", "Polaris-1.1", "SH-1.1"]


def test_project_topic_names_only_in_paper(client):
    sample = cards(2)
    for q, project in zip(sample, ["Polaris", "SH"], strict=True):
        q.update(
            id=project + "-1.1",
            project=True,
            topic="项目介绍与动机",
            refs=[{"id": "TX-P01", "company": "腾讯", "text": "介绍", "count": 1}],
        )
    add(client, sample)
    s = client.post("/api/mock", json={"projects": True}).raise_for_status().json()
    assert s["topics"] == ["Polaris · 项目介绍与动机", "Aquarius · 项目介绍与动机"]
    assert client.get(f"/api/mock/{s['sid']}").json()["topics"] == s["topics"]
    assert all(
        q["topic"] == "项目介绍与动机" for q in client.get("/api/questions").json()
    )


def test_export_numbers_only_interviews(client):
    add(client, cards(3))

    def drill():
        client.post(
            "/api/sessions", json={"kind": "drill", "ids": [1]}
        ).raise_for_status()

    for _ in range(8):
        drill()
    first = start(client)
    assert first["sid"] == 9
    client.post(f"/api/mock/{first['sid']}/end").raise_for_status()
    drill()
    second = start(client)
    client.post(f"/api/mock/{second['sid']}/end").raise_for_status()
    assert [r["number"] for r in client.get("/api/mock").json()] == [2, 1]
    for s, n in [(second, 2), (first, 1), (first, 1)]:
        file = (
            client.post(f"/api/mock/{s['sid']}/export")
            .raise_for_status()
            .json()["file"]
        )
        assert file.endswith(f"面试复盘第{n}场.md")
