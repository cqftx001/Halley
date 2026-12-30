"""可选的离线语音输入。此接口只转写，不接触复习状态及评分。"""

import os
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from threading import Event, Lock

from fastapi import APIRouter, UploadFile

from .db import ROOT, connect
from .models import settings

MAX_BYTES = 16 * 1024 * 1024
MAX_SECONDS = 120
lock = Lock()
_gpu_failed = Event()


class ExecutionFailed(ValueError):
    """The process ran and exited unsuccessfully, rather than timing out."""


def binary(name):
    return shutil.which(name) or shutil.which(
        name, path="/opt/homebrew/bin:/usr/local/bin"
    )


def models_dir():
    path = os.environ.get("HALLEY_MODELS") or ROOT / "data" / "models"
    return Path(path).expanduser().absolute()


def model_path(base):
    path = os.environ.get("HALLEY_WHISPER_MODEL") or base / "ggml-large-v3-turbo.bin"
    return Path(path).expanduser().absolute()


def vad_path(base):
    return base / "ggml-silero-v5.1.2.bin"


def available(base):
    if not binary("ffmpeg") or not binary("whisper-cli"):
        return "本机需要 ffmpeg 和 whisper-cli，仍可直接打字。"
    if not model_path(base).is_file():
        return "未找到本地 Whisper 模型，请检查模型路径或直接打字。"
    return ""


def run(args, timeout, audio=None):
    try:
        subprocess.run(
            args,
            input=audio,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as e:
        raise ValueError("语音处理超时，请缩短录音或直接打字。") from e
    except subprocess.CalledProcessError as e:
        raise ExecutionFailed("本地语音处理失败，请重试或直接打字。") from e
    except OSError as e:
        raise ValueError("本地语音处理失败，请重试或直接打字。") from e


def convert(audio, wav):
    run(
        [
            binary("ffmpeg"),
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "pipe",
            "-format_whitelist",
            "matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,wav,ogg",
            "-i",
            "pipe:0",
            "-map",
            "0:a:0",
            "-t",
            str(MAX_SECONDS + 2),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(wav),
        ],
        15,
        audio,
    )
    with wave.open(str(wav)) as f:
        frames = f.getnframes()
        if frames > 16000 * (MAX_SECONDS + 1):
            raise ValueError("录音过长，请分段输入。")
        if frames < 4000 or not any(f.readframes(frames)):
            raise ValueError("没有听到声音，请靠近麦克风后重试。")
        return round(frames / 16)


def recognize(base, wav, mode="auto"):
    # Separate outputs prevent a failed GPU process from leaking a partial transcript.
    vad = vad_path(base)
    args = [
        binary("whisper-cli"),
        "-l",
        "zh",
        "--prompt",
        "以下是简体中文的技术面试回答，包含英文技术术语。",
        "-m",
        str(model_path(base)),
        "-f",
        str(wav),
        "-nt",
        "-otxt",
    ]
    if vad.is_file():
        args.extend(["--vad", "-vm", str(vad)])

    def attempt(cpu):
        prefix = wav.parent / ("answer-cpu" if cpu else "answer-auto")
        run([*args, "-of", str(prefix), *(["-ng"] if cpu else [])], 180)
        try:
            return prefix.with_suffix(".txt").read_text(encoding="utf8").strip()
        except (OSError, UnicodeError) as exc:
            raise ValueError("未能读取本地转写结果。") from exc

    route = mode
    if mode == "cpu" or _gpu_failed.is_set():
        route = "cpu"
        text = attempt(True)
    else:
        try:
            text = attempt(False)
        except ExecutionFailed:
            route = "cpu_fallback"
            text = attempt(True)
    # A successful silent recording is not a device failure.
    if not text:
        raise ValueError("未识别到语音，请重试或继续打字。")
    if route == "cpu_fallback":
        _gpu_failed.set()
    return text, route


def transcribe_clip(base, data, mode="auto"):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("录音为空或超过 16 MB。")
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="halley-asr-") as tmp:
        wav = Path(tmp) / "clip.wav"
        audio_ms = convert(data, wav)
        text, route = recognize(base, wav, mode)
        return {
            "text": text,
            "asr_route": route,
            "audio_ms": audio_ms,
            "duration_ms": round((time.monotonic() - start) * 1000),
        }


def router(path):
    base = models_dir()
    api = APIRouter(prefix="/api")

    @api.get("/asr")
    def status():
        reason = available(base)
        vad = vad_path(base)
        return {
            "ready": not reason,
            "reason": reason,
            "model_path": str(model_path(base)),
            "vad_path": str(vad) if vad.is_file() else None,
        }

    @api.post("/asr")
    def transcribe(audio: UploadFile):
        reason = available(base)
        if reason:
            raise ValueError(reason)
        if not lock.acquire(blocking=False):
            raise ValueError("正在转写另一段录音，稍后再试。")
        try:
            with connect(path) as db:
                mode = settings(db).asr_mode
            return transcribe_clip(base, audio.file.read(MAX_BYTES + 1), mode)
        finally:
            lock.release()

    return api
