import io
import subprocess
import wave
from threading import Event

import pytest
from bagu import asr
from bagu.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def clean_device(monkeypatch):
    monkeypatch.setattr(asr, "_gpu_failed", Event())


def audio():
    stream = io.BytesIO()
    with wave.open(stream, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(16000)
        file.writeframes(b"\x00\x01" * 12000)
    return stream.getvalue()


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "db")) as c:
        yield c


def test_disabled(client, monkeypatch):
    monkeypatch.setattr(asr, "binary", lambda name: None)
    assert not client.get("/api/asr").json()["ready"]
    assert client.post("/api/asr", files={"audio": audio()}).status_code == 400
    assert client.get("/api/settings").json()["model"] == "qwen4:35b-a3b-nvfp4"


@pytest.mark.parametrize("failed", [False, True])
def test_cleanup(client, monkeypatch, failed):
    if not asr.binary("ffmpeg"):
        pytest.skip("未安装 ffmpeg")
    monkeypatch.setattr(asr, "available", lambda base: "")
    paths = []

    def transcribe(base, wav, mode):
        paths.append(wav)
        with wave.open(str(wav)) as f:
            assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (
                16000,
                1,
                2,
            )
        if failed:
            raise ValueError("转写失败")
        return "中文测试", mode

    monkeypatch.setattr(asr, "recognize", transcribe)
    resp = client.post("/api/asr", files={"audio": audio()})
    assert len(paths) == 1 and not paths[0].parent.exists()
    if failed:
        assert resp.status_code == 400
    else:
        assert resp.json()["text"] == "中文测试"
    assert client.get("/api/today").json()["done"] == 0
    assert not asr.lock.locked()


def test_broken_clip(client, monkeypatch):
    monkeypatch.setattr(asr, "available", lambda base: "")
    assert client.post("/api/asr", files={"audio": b"bad"}).status_code == 400
    assert not asr.lock.locked()


@pytest.mark.parametrize(
    ("mode", "outcome", "expected"),
    [
        ("auto", "ok", "auto"),
        ("auto", "failure", "cpu_fallback"),
        ("cpu", "ok", "cpu"),
    ],
)
def test_gpu_preference_and_clean_fallback(
    tmp_path, monkeypatch, mode, outcome, expected
):
    from pathlib import Path

    calls = []

    def run(args, timeout):
        cpu = "-ng" in args
        calls.append(cpu)
        output = Path(args[args.index("-of") + 1] + ".txt")
        if not cpu and outcome == "failure":
            output.write_text("半截文本")
            raise asr.ExecutionFailed("GPU 初始化失败")
        assert not output.exists()
        output.write_text("完整文本")

    monkeypatch.setattr(asr, "run", run)
    assert asr.recognize(tmp_path, tmp_path / "test.wav", mode) == (
        "完整文本",
        expected,
    )
    assert (
        calls
        == {"auto": [False], "cpu": [True], "cpu_fallback": [False, True]}[expected]
    )


def test_silence_not_a_gpu_failure(tmp_path, monkeypatch):
    from pathlib import Path

    def run(args, timeout):
        assert "-ng" not in args
        Path(args[args.index("-of") + 1] + ".txt").write_text(" ")

    monkeypatch.setattr(asr, "run", run)
    with pytest.raises(ValueError, match="未识别"):
        asr.recognize(tmp_path, tmp_path / "clip.wav")


def test_both_engines_fail_once(tmp_path, monkeypatch):
    calls = []

    def fail(args, timeout):
        cpu = "-ng" in args
        calls.append(cpu)
        raise asr.ExecutionFailed("CPU 失败" if cpu else "GPU 失败")

    monkeypatch.setattr(asr, "run", fail)
    with pytest.raises(ValueError, match="CPU"):
        asr.recognize(tmp_path, tmp_path / "clip.wav")
    assert calls == [False, True]


def test_saved_device_works_on_next_request(client, monkeypatch):
    monkeypatch.setattr(asr, "available", lambda base: "")
    monkeypatch.setattr(
        asr, "transcribe_clip", lambda base, data, mode: {"asr_route": mode}
    )
    assert client.get("/api/settings").json()["asr_mode"] == "auto"
    for mode in ("cpu", "auto"):
        assert client.put("/api/settings", json={"asr_mode": mode}).is_success
        assert (
            client.post("/api/asr", files={"audio": audio()}).json()["asr_route"]
            == mode
        )
    assert (
        client.put("/api/settings", json={"asr_mode": "--unknown"}).status_code == 422
    )


@pytest.mark.parametrize("failure", ["timeout", "output", "launch"])
def test_timeout_or_io_never_retries(tmp_path, monkeypatch, failure):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if failure == "timeout":
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        if failure == "launch":
            raise OSError("launch failed")

    monkeypatch.setattr(asr.subprocess, "run", run)
    with pytest.raises(
        ValueError,
        match={"timeout": "超时", "output": "读取", "launch": "失败"}[failure],
    ):
        asr.recognize(tmp_path, tmp_path / "test.wav")
    assert len(calls) == 1 and not asr._gpu_failed.is_set()


def test_remember_gpu_process_failure(tmp_path, monkeypatch):
    from pathlib import Path

    attempts = []

    def run(args, **kwargs):
        attempts.append("-ng" in args)
        if "-ng" not in args:
            raise subprocess.CalledProcessError(134, args)
        Path(args[args.index("-of") + 1] + ".txt").write_text("回退成功")

    monkeypatch.setattr(asr.subprocess, "run", run)
    wav = tmp_path / "test.wav"
    assert asr.recognize(tmp_path, wav) == ("回退成功", "cpu_fallback")
    assert asr.recognize(tmp_path, wav) == ("回退成功", "cpu")
    assert attempts == [False, True, True]


@pytest.mark.parametrize("cpu_result", ["failed", "empty", "timeout"])
def test_bad_clip_does_not_disable_gpu(tmp_path, monkeypatch, cpu_result):
    from pathlib import Path

    calls = []

    def run(args, timeout):
        cpu = "-ng" in args
        calls.append(cpu)
        if len(calls) == 1 or (cpu and cpu_result == "failed"):
            raise asr.ExecutionFailed("处理失败")
        if cpu and cpu_result == "timeout":
            raise ValueError("超时")
        Path(args[args.index("-of") + 1] + ".txt").write_text(" " if cpu else "正常")

    monkeypatch.setattr(asr, "run", run)
    with pytest.raises(ValueError):
        asr.recognize(tmp_path, tmp_path / "bad.wav")
    assert asr.recognize(tmp_path, tmp_path / "next.wav") == ("正常", "auto")
    assert calls == [False, True, False]


def test_isolated_data_uses_repository_models(tmp_path, monkeypatch):
    monkeypatch.setenv("HALLEY_DATA", str(tmp_path))
    monkeypatch.delenv("HALLEY_MODELS", raising=False)
    monkeypatch.delenv("HALLEY_WHISPER_MODEL", raising=False)
    with TestClient(create_app(tmp_path / "db")) as client:
        status = client.get("/api/asr").json()
    assert status["model_path"] == str(asr.ROOT / "data/models/ggml-large-v3-turbo.bin")


def test_model_directory_for_whisper_and_vad(tmp_path, monkeypatch):
    from pathlib import Path

    models = tmp_path / "custom"
    models.mkdir()
    whisper = models / "ggml-large-v3-turbo.bin"
    vad = models / "ggml-silero-v5.1.2.bin"
    whisper.touch()
    monkeypatch.setenv("HALLEY_MODELS", str(models))
    monkeypatch.delenv("HALLEY_WHISPER_MODEL", raising=False)
    monkeypatch.setattr(asr, "binary", lambda name: name)
    with TestClient(create_app(tmp_path / "other" / "db")) as c:
        status = c.get("/api/asr").json()
        assert status["ready"] and status["model_path"] == str(whisper)
        assert status["vad_path"] is None
        vad.touch()
        override = tmp_path / "alternate.bin"
        override.touch()
        monkeypatch.setenv("HALLEY_WHISPER_MODEL", str(override))
        status = c.get("/api/asr").json()
        assert status["model_path"] == str(override) and status["vad_path"] == str(vad)

        def run(args, timeout):
            assert args[args.index("-m") + 1] == str(override)
            assert args[args.index("-vm") + 1] == str(vad)
            Path(args[args.index("-of") + 1] + ".txt").write_text("语音")

        monkeypatch.setattr(asr, "run", run)
        monkeypatch.setattr(asr, "convert", lambda data, wav: 800)
        assert c.post("/api/asr", files={"audio": audio()}).json()["text"] == "语音"
