import json
from pathlib import Path

from .parser import CATS


def load_folder(batch, cfg):
    root = Path(cfg.interview).expanduser().resolve()
    notes = Path(cfg.mynotes).expanduser().resolve()

    def read(base, name, required=True):
        file = (base / name).resolve()
        if not file.is_relative_to(base):
            raise ValueError("文件不在题源目录内")
        if not file.is_file():
            if not required:
                return ""
            raise ValueError(f"未找到 {name}，请检查题源路径")
        if file.stat().st_size > 20_000_000:
            raise ValueError("文件过大")
        return file.read_text(encoding="utf-8-sig")

    try:
        for name in ("topics.md", "topics-detail.md", "project-questions.md"):
            batch.files[name] = read(root, "index/" + name)
            if not batch.files[name].strip():
                raise ValueError(name + " 内容为空")
        for cat in CATS:
            name = (
                f"projects/{cat}/00_项目考点速记.md"
                if cat in ("StreamHub", "Polaris")
                else f"notes/{cat}/00_面经{cat}题速记.md"
            )
            batch.files[name] = read(root, name)
        raw = read(notes, "tools/points_all.json", False)
        if raw:
            from pydantic import TypeAdapter

            batch.points = TypeAdapter(dict[str, list[str]]).validate_python(
                json.loads(raw)
            )
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        raise ValueError("无法读取题源，请核对目录和编码") from e
