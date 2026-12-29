import json
from pathlib import Path

import pytest
from bagu import asr
from test_diagnostics import cli


def test_reference_per_clip_and_privacy(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(asr, "available", lambda base: "")
    texts = iter(["数据  AbＣ。", "缓冲", "甲", "甲乙丙"])
    monkeypatch.setattr(asr, "transcribe_clip", lambda *args: {"text": next(texts)})
    clip = tmp_path / "audio.wav"
    clip.write_bytes(b"sample")
    args = [clip] * 4
    for i, text in enumerate(["数据，ＡＢＣ！", "缓存", "甲乙", "甲"]):
        ref = tmp_path / f"{i}.txt"
        ref.write_text(text, encoding="utf-8-sig")
        args.extend(["--reference", ref])
    assert cli("spike_asr.py", monkeypatch, *args) == 0
    output = capsys.readouterr().out
    assert all(
        word not in output for word in ("数据", "缓存", "缓冲", "audio.wav", ".txt")
    )
    assert [
        (r["reference_chars"], r["edits"], r["cer"])
        for r in map(json.loads, output.splitlines())
    ] == [(5, 0, 0), (2, 1, 0.5), (2, 1, 0.5), (1, 2, 2.0)]


@pytest.mark.parametrize("data", [None, b"\xff", " ，。".encode()])
def test_reference_invalid_before_recognition(tmp_path, monkeypatch, capsys, data):
    monkeypatch.setattr(asr, "available", lambda base: pytest.fail("started ASR"))
    ref = tmp_path / "secret.txt"
    if data is not None:
        ref.write_bytes(data)
    assert cli("spike_asr.py", monkeypatch, "a.wav", "--reference", ref) == 2
    assert "secret.txt" not in capsys.readouterr().err
    assert cli("spike_asr.py", monkeypatch, "a.wav", "b.wav", "--reference", ref) == 2
    assert "每段录音" in capsys.readouterr().err


def test_simplified_prompt(tmp_path, monkeypatch):
    def run(args, timeout):
        assert "简体中文" in args[args.index("--prompt") + 1]
        assert args[args.index("-l") + 1] == "zh"
        Path(args[args.index("-of") + 1] + ".txt").write_text("数据")

    monkeypatch.setattr(asr, "run", run)
    assert asr.recognize(tmp_path, tmp_path / "audio.wav", "cpu") == ("数据", "cpu")
