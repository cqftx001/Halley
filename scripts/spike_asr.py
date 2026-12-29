"""Run the same local conversion, VAD and recognition path as the recorder."""

import argparse
import sys
from pathlib import Path
from time import monotonic

from bagu import asr
from bagu.db import DATA, dump


def main():
    parser = argparse.ArgumentParser(
        description="本地转写测试，可按 30、60、90 秒顺序传入录音。"
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "cpu"],
        default="auto",
        help="默认 GPU 优先并自动回退。cpu 强制仅 CPU。",
    )
    parser.add_argument("clips", nargs="+", type=Path)
    parser.add_argument(
        "--show-text",
        action="store_true",
        help="将转写原文打印到本机终端，便于核对错字",
    )
    args = parser.parse_args()
    reason = asr.available(DATA)
    if reason:
        parser.error(reason)
    success = True
    for n, path in enumerate(args.clips, 1):
        row = {"number": n, "mode": args.mode, "model": asr.model_path(DATA).name}
        start = monotonic()
        try:
            with path.open("rb") as f:
                data = f.read(asr.MAX_BYTES + 1)
            result = asr.transcribe_clip(DATA, data, args.mode)
            text = result.pop("text")
            row.update(result, characters=len(text))
            if args.show_text:
                row["text"] = text
        except (ValueError, OSError) as exc:
            row.update(
                error=str(exc)
                if isinstance(exc, ValueError)
                else "无法读取录音或模型文件",
                duration_ms=round((monotonic() - start) * 1000),
            )
            success = False
        print(dump(row), flush=True)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
