"""要点自查与带干扰项的多选共用评分逻辑，不访问语言模型。"""

import json
from random import SystemRandom


def make_options(db, q):
    options = [{"text": p, "point": i} for i, p in enumerate(q["points"])]
    if not options:
        raise ValueError("这张卡片没有得分点，请使用翻面自评")
    # 仅使用专门针对原始卡片生成的干扰项。普通选择题题干可能是反问，不能直接复用错误选项。
    for row in db.execute(
        "select body from mcq where uid=? and retired=0 order by id desc", (q["uid"],)
    ):
        extra = json.loads(row[0]).get("point_distractors", [])
        if extra:
            options.extend(
                {"text": d["text"], "point": None, "why": d["why"]} for d in extra
            )
            SystemRandom().shuffle(options)
            break
    return options


def view(options):
    return {
        "options": [o["text"] for o in options],
        "quiz": any(o["point"] is None for o in options),
    }


def evaluate(options, chosen):
    if (
        not options
        or len(set(chosen)) != len(chosen)
        or any(i < 0 or i >= len(options) for i in chosen)
    ):
        raise ValueError("要点选择无效，请刷新题目")
    chosen = set(chosen)
    correct = [i for i, o in enumerate(options) if o["point"] is not None]
    hits = {options[i]["point"] for i in correct if i in chosen}
    errors = [
        options[i]["text"] + " · " + options[i]["why"]
        for i in sorted(chosen - set(correct))
    ]
    count = len(correct)
    return {
        "passed": not errors and len(hits) == count,
        "points": [
            {"verdict": "hit" if i in hits else "miss", "evidence": ""}
            for i in range(count)
        ],
        "answer": correct,
        "errors": errors,
        "comment": f"覆盖 {len(hits)}/{count} 个要点，遗漏 {count - len(hits)} 个，误选 {len(errors)} 个",
    }
