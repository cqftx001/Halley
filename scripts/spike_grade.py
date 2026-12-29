"""Run the same calibration cases as the settings page, with no database writes."""

import argparse
import sqlite3
import sys

from bagu.db import DATA, dump
from bagu.diagnostics import CASES, library_probe, library_samples, probe
from bagu.models import Settings, settings
from pydantic import ValidationError


def main():
    parser = argparse.ArgumentParser(
        description="用 5 道固定样题及最多 3 道题库样题测试本机 Ollama，默认读取已保存设置。"
    )
    parser.add_argument("--model")
    parser.add_argument("--timeout", type=int)
    args = parser.parse_args()
    db = DATA / "bagu.db"
    try:
        cfg = Settings()
        extra = []
        if db.exists():
            conn = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
            try:
                cfg = settings(conn)
                extra = library_samples(conn)
            finally:
                conn.close()
        cfg = Settings.model_validate(
            {
                **cfg.model_dump(),
                **{k: v for k, v in vars(args).items() if v is not None},
            }
        )
    except (sqlite3.Error, ValidationError):
        parser.error("无法读取本地配置，请检查数据库和超时设置")
    success = True
    for number in range(1, len(CASES) + len(extra) + 1):
        try:
            row = (
                probe(number, cfg)
                if number <= len(CASES)
                else library_probe(number, cfg, extra)
            )
        except ValueError as exc:
            parser.error(str(exc))
        print(dump(row), flush=True)
        if row["passed"] is None or (
            row["expected"] is not None and row["passed"] != row["expected"]
        ):
            success = False
        if row["attempts"][-1] in ("unavailable", "missing_model", "http_error"):
            print("已停止，剩余样题未测试。", file=sys.stderr)
            break
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
