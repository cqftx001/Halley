import json
import runpy
import sys
from pathlib import Path

import httpx
import pytest
from bagu import asr, db, diagnostics
from bagu.main import create_app
from bagu.models import Settings
from fastapi.testclient import TestClient
from test_asr import audio
from test_grading import response


def test_grade_probe_retries_and_redacts():
    events = iter(
        [
            httpx.Response(200, json={"choices": [{"message": {"content": "bad"}}]}),
            response([0, 1]),
        ]
    )

    def send(request):
        assert str(request.url) == "http://127.0.0.1:11434/v1/chat/completions"
        assert json.loads(request.content)["model"] == "local"
        return next(events)

    result = diagnostics.probe(1, Settings(model="local"), httpx.MockTransport(send))
    assert result["attempts"] == ["invalid_json", "valid"]
    assert result["passed"] and result["score"] == 0.75
    assert result["duration_ms"] >= 0 and "甲" not in json.dumps(
        result, ensure_ascii=False
    )


@pytest.mark.parametrize(
    ("kind", "count"),
    [
        ("timeout", 1),
        ("unavailable", 1),
        ("missing_model", 1),
        ("invalid_response", 2),
        ("invalid_grade", 2),
    ],
)
def test_failures_are_not_wrong_answers(kind, count):
    def send(request):
        if kind == "timeout":
            raise httpx.ReadTimeout("timeout")
        if kind == "unavailable":
            raise httpx.ConnectError("offline")
        if kind == "missing_model":
            return httpx.Response(404)
        if kind == "invalid_response":
            return httpx.Response(200, json={})
        return response([0, 0])

    r = diagnostics.probe(2, Settings(), httpx.MockTransport(send))
    assert r["attempts"] == [kind] * count
    assert r["passed"] is None and r["score"] is None


def test_five_cases_use_saved_settings_without_practice(tmp_path, monkeypatch):
    real = diagnostics.probe

    def simulate(number, cfg):
        def send(request):
            assert json.loads(request.content)["model"] == "test"
            return response([0, 1], ["事实错误"] if number in (2, 4, 5) else [])

        return real(number, cfg, httpx.MockTransport(send))

    monkeypatch.setattr(diagnostics, "probe", simulate)
    path = tmp_path / "probe.db"
    with TestClient(create_app(path)) as c:
        c.put("/api/settings", json={"model": "test"}).raise_for_status()
        url = "/api/diagnostics/grade/"
        for i in range(1, 6):
            result = c.post(url + str(i)).json()
            assert result["expected"] == result["passed"] == (i in (1, 3))
        assert c.post(url + "6").status_code == 400
        with diagnostics.lock:
            assert c.post(url + "1").status_code == 400
        c.put("/api/settings", json={"model": ""}).raise_for_status()
        assert c.post(url + "1").status_code == 400
    with db.connect(path) as conn:
        for table in ["question", "attempt", "turn", "session", "checkin"]:
            assert not conn.execute(f"select 1 from {table}").fetchone()


def cli(name, monkeypatch, *args):
    script = Path(__file__).resolve().parents[2] / "scripts" / name
    monkeypatch.setattr(sys, "argv", [str(script), *map(str, args)])
    with pytest.raises(SystemExit) as result:
        runpy.run_path(str(script), run_name="__main__")
    return result.value.code


def test_grade_cli_stops_if_offline(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(db, "DATA", tmp_path)

    def offline(number, cfg):
        assert number == 1 and cfg.model == "example" and cfg.timeout == 15
        return {"passed": None, "expected": False, "attempts": ["unavailable"]}

    monkeypatch.setattr(diagnostics, "probe", offline)
    assert (
        cli("spike_grade.py", monkeypatch, "--model", "example", "--timeout", "15") == 1
    )
    assert json.loads(capsys.readouterr().out)["passed"] is None
    assert not list(tmp_path.iterdir())


def test_asr_cli_summary_and_cleanup(tmp_path, monkeypatch, capsys):
    if not asr.binary("ffmpeg"):
        pytest.skip("未安装 ffmpeg")
    monkeypatch.setattr(asr, "available", lambda base: "")
    files = []

    def fake(base, wav, mode):
        files.append(wav)
        return "个人录音", mode

    monkeypatch.setattr(asr, "recognize", fake)
    clip = tmp_path / "private.wav"
    clip.write_bytes(audio())
    assert cli("spike_asr.py", monkeypatch, clip) == 0
    data = capsys.readouterr().out
    assert "个人录音" not in data and "private.wav" not in data
    assert json.loads(data)["audio_ms"] == 750
    assert not files[0].parent.exists()
    assert cli("spike_asr.py", monkeypatch, "--show-text", clip) == 0
    assert json.loads(capsys.readouterr().out)["text"] == "个人录音"
    assert cli("spike_asr.py", monkeypatch, tmp_path / "absent.wav") == 1
    assert "absent.wav" not in capsys.readouterr().out
