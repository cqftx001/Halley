from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter

from .bank import questions
from .db import connect
from .interview import load, save, view
from .models import can_practice, settings
from .paper import category
from .scheduler import day


def completed(db, sid):
    s = load(db, sid)
    if not view(s)["finished"]:
        raise ValueError("请先结束面试")
    return s


def summary(s):
    history = s["history"]
    categories = {}
    weak = []
    scores = []
    decisions = Counter()
    reasons = Counter()
    for r in history:
        result = r["result"]
        decisions[r["decision"]["by"]] += 1
        if reason := r["decision"].get("fallback_reason"):
            reasons[reason] += 1
        if result["passed"] is None:
            continue
        name = category(s["blocks"][r["index"]]["main"])
        group = categories.setdefault(name, {"total": 0, "passed": 0})
        group["total"] += 1
        group["passed"] += int(result["passed"])
        if not result["passed"] and r["topic"] not in weak:
            weak.append(r["topic"])
        if "score" in result:
            scores.append(result["score"])
    return {
        "total": sum(g["total"] for g in categories.values()),
        "passed": sum(g["passed"] for g in categories.values()),
        "average": sum(scores) / len(scores) if scores else None,
        "graded": len(scores),
        "categories": categories,
        "decisions": decisions,
        "fallback_count": reasons.total(),
        "fallback_reasons": reasons,
        "weak": weak,
        "review": s.get("review"),
    }


def markdown(s):
    opts = s["options"]
    direction = "智能体" if opts["direction"] == "Agent" else opts["direction"]
    lines = [
        "# 模拟面试复盘",
        "",
        s["day"] + " · " + direction + " · " + opts["company"],
        "",
    ]

    stats = summary(s)
    counts = stats["decisions"]
    lines.append(
        f"模型决策 {counts['model']} 次，规则决策 {counts['rule']} 次，其中模型失败回退 {stats['fallback_count']} 次。"
    )
    lines.extend(f"- {why} {n} 次" for why, n in stats["fallback_reasons"].items())
    lines.append("")

    def quote(value):
        # Keep answers as literal text, including any embedded Markdown or HTML.
        lines.extend("    " + part for part in value.splitlines())
        lines.append("")

    for r in s["history"]:
        label = f"第 {r['index'] + 1} 题" if not r["depth"] else f"追问 {r['depth']}"
        lines.extend(["## " + label, ""])
        quote(r["title"])
        lines.extend(["我的回答", ""])
        quote(r["answer"] or "未填写")
        lines.extend(["回答要点", ""])
        quote("\n".join(r["points"]) or r["reference"] or "暂无")
        result = r["result"]
        if result["passed"] is None:
            mark = "仅练习，未评分"
        elif result["passed"]:
            mark = "✅"
        elif (
            r["rating"] == "模糊"
            or result.get("score", 0) > 0
            and not result.get("errors")
        ):
            mark = "🟡"
        else:
            mark = "❌"
        lines.extend(["自评　" + mark, ""])
        quote("\n".join([result["comment"], *result.get("errors", [])]))
        for point in result.get("points", []):
            if point["verdict"] != "hit":
                quote(
                    ("漏答　" if point["verdict"] == "miss" else "部分答到　")
                    + r["points"][point["index"]]
                )
    return "\n".join(lines)


def review(db, s):
    if "review" in s:
        return s["review"]
    today = day()
    tomorrow = (date.fromisoformat(today) + timedelta(days=1)).isoformat()
    scheduled = skipped = 0
    for r in s["history"]:
        if r["result"]["passed"] is not False:
            continue
        item = db.execute(
            "select uid,version from turn where id=?", (r["turn"],)
        ).fetchone()
        live = questions(db, settings(db), item["uid"])
        if (
            not live
            or not can_practice(live[0])
            or item["version"] != live[0]["version"]
            or live[0]["reps"] != r.get("reps")
        ):
            skipped += 1
            continue
        q = live[0]
        if q["due"] and q["due"] <= today:
            skipped += 1
            continue
        if q["stage"] != 1 or q["due"] != tomorrow:
            db.execute(
                "update question set stage=1,due=?,scheduled=? where uid=?",
                (tomorrow, today, q["uid"]),
            )
        scheduled += 1
    s["review"] = {"scheduled": scheduled, "skipped": skipped, "due": tomorrow}
    save(db, s)
    return s["review"]


def router(path):
    api = APIRouter(prefix="/api/mock")

    @api.get("/{sid}/report")
    def report(sid: int):
        with connect(path) as db:
            s = completed(db, sid)
            return {**view(s), "summary": summary(s)}

    @api.post("/{sid}/review")
    def enqueue(sid: int):
        with connect(path, True) as db:
            return review(db, completed(db, sid))

    @api.post("/{sid}/export")
    def export(sid: int):
        with connect(path) as db:
            s = completed(db, sid)
            number = db.execute(
                "select count(*) from mock where sid<=?", (sid,)
            ).fetchone()[0]
        folder = path.parent / "exports"
        if folder.is_symlink():
            raise ValueError("导出目录不能是符号链接")
        dest = folder / f"{s['day']}-综合-面试复盘第{number}场.md"
        content = markdown(s)
        try:
            folder.mkdir(exist_ok=True)
            with dest.open("x", encoding="utf-8") as f:
                f.write(content)
        except FileExistsError:
            if (
                dest.is_symlink()
                or not dest.is_file()
                or dest.read_text(encoding="utf-8") != content
            ):
                raise ValueError("已有同名文件，未覆盖，请先移走旧文件") from None
        except OSError as e:
            raise ValueError("无法写入本机导出目录") from e
        return {"file": str(dest)}

    return api
