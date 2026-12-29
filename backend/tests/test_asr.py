import io
import wave

import pytest
from bagu import asr
from bagu.main import create_app
from fastapi.testclient import TestClient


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

    def transcribe(base, wav):
        paths.append(wav)
        with wave.open(str(wav)) as f:
            assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (
                16000,
                1,
                2,
            )
        if failed:
            raise ValueError("转写失败")
        return "中文测试"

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
