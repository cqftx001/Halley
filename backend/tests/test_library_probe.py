import json

import httpx
from bagu import db, diagnostics
from bagu.main import create_app
from fastapi.testclient import TestClient
from test_app import add, cards
from test_diagnostics import cli
from test_grading import response


def seed(c):
    pool = cards(8)
    for i, q in enumerate(pool):
        q.update(points=list("甲乙丙丁戊"), answer_short="私有答案" + str(i) * i)
    pool[0]["paused"] = True
    pool[1]["points"].pop()
    pool[2].update(answer_short="", answer_detail="无短答")
    pool[3]["points"].append("第六点")
    add(c, pool)


def test_read_only_real_length_probe(tmp_path, monkeypatch):
    path = tmp_path / "bagu.db"
    with TestClient(create_app(path)) as c:
        assert c.get("/api/diagnostics/samples").json() == {"fixed": 5, "library": 0}
        seed(c)
        with db.connect(path, True) as conn:
            conn.execute("update question set active=0 where code='Demo-4.1'")

        def snapshot():
            with db.connect(path) as conn:
                return list(conn.iterdump())

        before = snapshot()
        assert c.get("/api/diagnostics/samples").json() == {"fixed": 5, "library": 3}
        calls = []

        def respond(request):
            msg = json.loads(json.loads(request.content)["messages"][1]["content"])
            calls.append(msg["回答"])
            assert len(msg["得分点"]) == 5 and msg["回答"] == msg["参考"]
            return response(range(5))

        real = diagnostics.library_probe
        monkeypatch.setattr(
            diagnostics,
            "library_probe",
            lambda n, cfg, qs: real(n, cfg, qs, httpx.MockTransport(respond)),
        )
        for i in range(6, 9):
            r = c.post(f"/api/diagnostics/grade/{i}")
            assert r.is_success and "私有答案" not in r.text and "甲乙" not in r.text
            data = r.json()
            assert data["point_count"] == 5 and data["expected"] is None
            assert data["answer_chars"] == len(calls[-1]) and data["passed"] is False
        assert (
            len(set(calls)) == 3
            and c.post("/api/diagnostics/grade/9").status_code == 400
        )
        assert before == snapshot()


def test_grade_cli_two_library_samples(tmp_path, monkeypatch, capsys):
    path = tmp_path / "bagu.db"
    with TestClient(create_app(path)) as c:
        seed(c)
    with db.connect(path, True) as conn:
        conn.execute(
            "update question set active=0 where code in ('Demo-4.1','Demo-5.1')"
        )
    monkeypatch.setattr(db, "DATA", tmp_path)

    def fake(n, cfg, title, q, answer, expected, transport):
        return {
            "number": n,
            "expected": expected,
            "passed": bool(expected),
            "attempts": ["valid"],
        }

    monkeypatch.setattr(diagnostics, "measure", fake)
    assert cli("spike_grade.py", monkeypatch) == 0
    rows = [json.loads(r) for r in capsys.readouterr().out.splitlines()]
    assert len(rows) == 7 and [r["expected"] for r in rows[-2:]] == [None, None]
