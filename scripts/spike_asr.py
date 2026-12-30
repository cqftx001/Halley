"""Run the same local conversion, VAD and recognition path as the recorder."""

import argparse
import sys
import unicodedata
from pathlib import Path
from time import monotonic

from bagu import asr
from bagu.db import dump


def normalize(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFKC", text).casefold()
        if not c.isspace() and not unicodedata.category(c).startswith("P")
    )


def distance(a, b):
    """Levenshtein edit count using one previous row."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        current = [i]
        for j, right in enumerate(b, 1):
            current.append(
                min(previous[j] + 1, current[-1] + 1, previous[j - 1] + (left != right))
            )
        previous = current
    return previous[-1]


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
        "--reference",
        action="append",
        type=Path,
        default=[],
        help="UTF-8 朗读原文。按录音顺序每段指定一次，计算字错率。",
    )
    parser.add_argument(
        "--show-text",
        action="store_true",
        help="将转写原文打印到本机终端，便于核对错字",
    )
    args = parser.parse_args()
    if args.reference and len(args.reference) != len(args.clips):
        parser.error("请按录音顺序为每段录音指定一个 --reference 原文文件")
    references = []
    for number, path in enumerate(args.reference, 1):
        try:
            ref = normalize(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError):
            parser.error(f"无法读取第 {number} 段原文，请检查文件和 UTF-8 编码")
        if not ref:
            parser.error(f"第 {number} 段原文没有可比较的字符")
        references.append(ref)
    models = asr.models_dir()
    reason = asr.available(models)
    if reason:
        parser.error(reason)
    success = True
    for n, path in enumerate(args.clips, 1):
        row = {"number": n, "mode": args.mode, "model": asr.model_path(models).name}
        start = monotonic()
        try:
            with path.open("rb") as f:
                data = f.read(asr.MAX_BYTES + 1)
            result = asr.transcribe_clip(models, data, args.mode)
            text = result.pop("text")
            row.update(result, characters=len(text))
            if references:
                ref = references[n - 1]
                errors = distance(ref, normalize(text))
                row.update(
                    reference_chars=len(ref), edits=errors, cer=errors / len(ref)
                )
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
