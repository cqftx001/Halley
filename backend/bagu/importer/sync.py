import hashlib
import json
from collections import Counter, defaultdict

from pydantic import BaseModel

from ..db import dump
from ..models import settings, tier
from .parser import CATS, Card, parse_note
from .sources import enrich


class Batch(BaseModel):
    cards: list[Card] = []
    files: dict[str, str] = {}
    points: dict[str, list[str]] = {}
    source: bool = False
    local: bool = False
    token: str = ""


def digest(data):
    return hashlib.sha256(dump(data).encode()).hexdigest()


def parse(batch, warnings, sections=None):
    if sections is None:
        sections = []
    cards = batch.cards.copy()
    scopes = set()
    if cards and batch.files:
        raise ValueError("请分开导入题包和笔记")
    for path, text in batch.files.items():
        parts = path.split("/")
        if len(parts) < 2 or parts[-2] not in CATS or not parts[-1].startswith("00_"):
            continue
        cat = CATS[parts[-2]]
        if cat in scopes:
            raise ValueError("同一分类存在多份速记")
        scopes.add(cat)
        notes = parse_note(
            text, cat, batch.points, project=parts[0] == "projects", sections=sections
        )
        cards.extend(q for q in notes if not q.id.startswith("Other-1."))
    if not cards:
        raise ValueError("未找到有效题目，请选择 Interview.md 根目录或上传 JSON 题包")
    if len({c.id for c in cards}) != len(cards):
        raise ValueError("题号重复")
    if scopes:
        if scopes - {"SH", "Polaris"} and not batch.files.get("topics-detail.md"):
            raise ValueError("缺少 topics-detail.md，请选择完整目录")
        enrich([*cards, *sections], batch.files, warnings)
    for q in cards:
        q.validate_payload()
        if not q.answer_short and not q.answer_detail:
            raise ValueError(q.id + " 缺少答案")
        if not q.reference and not q.answer_short:
            warnings.append(q.id + " 缺少短答")
        if not q.reference and not q.points:
            warnings.append(q.id + " 缺少得分点，仅可自评或做选择题")
        if q.warning and q.warning not in warnings:
            warnings.append(q.warning)
    return [q.model_dump() for q in cards], scopes


def version(q):
    return digest(
        [
            q[k]
            for k in (
                "title",
                "answer_short",
                "answer_detail",
                "points",
                "follow_ups",
                "planned",
            )
        ]
    )


def sync(db, batch, apply=False, *, sources=None):
    warnings = []
    if sources and not batch.points:
        warnings.append("未找到得分点，缺少评分依据的题目需自评")
    sections = []
    cards, scopes = parse(batch, warnings, sections)
    cfg = settings(db)
    old = list(
        db.execute("select uid,code,body,version,active from question order by uid")
    )
    by_code = {r["code"]: r for r in old if r["active"]}
    by_title = defaultdict(list)
    for row in old:
        by_title[(row["code"].split("-")[0], json.loads(row["body"])["title"])].append(
            row
        )
    token = digest(
        [
            sources,
            batch.model_dump(exclude={"token"}),
            [list(i) for i in old],
            cfg.model_dump(),
        ]
    )
    if apply and batch.token != token:
        raise ValueError("预览已过期，请重新预览")
    report = {
        "sources": sources or {},
        "added": [],
        "changed": [],
        "removed": [],
        "unchanged": 0,
        "warnings": warnings,
        "section_sources": [s.model_dump() for s in sections],
        "token": token,
        "tiers": dict(Counter(tier(q, cfg) for q in cards)),
    }
    changes = []
    used = set()
    for q in cards:
        code = q["id"]
        row = by_code.get(code)
        if not row or json.loads(row["body"])["title"] != q["title"]:
            matches = by_title[(code.split("-")[0], q["title"])]
            if len(matches) > 1:
                raise ValueError(f"{code} 题名匹配不唯一，请核对题号")
            if matches and (scopes or matches[0]["code"] == code):
                row = matches[0]
                if row["code"] != code:
                    warnings.append(f"题号变化 {row['code']} → {code}，请核对得分点")
            elif (
                row
                and q["project"]
                and scopes
                and not q["paused"]
                and json.loads(row["body"])["paused"]
            ):
                # Rewritten project notes may reuse an obsolete question's number.
                # Archive the old UID with its attempts and start a fresh record.
                row = None
            elif row:
                raise ValueError(f"{code} 同号换题，请为新题使用独立题号")
        if row:
            if (
                sources
                and not batch.points
                and not q["project"]
                and not q["points"]
                and json.loads(row["body"])["points"]
            ):
                raise ValueError(
                    "本次无法读取 myNotes 得分点，已停止同步以保留原评分依据。请检查路径。"
                )
            if row["uid"] in used:
                raise ValueError("多题匹配同一历史记录")
            used.add(row["uid"])
            if row["active"] and row["body"] == dump(q):
                report["unchanged"] += 1
                continue
        report["changed" if row else "added"].append(code)
        changes.append((row, q))
    removed = [
        r
        for r in by_code.values()
        if r["uid"] not in used and r["code"].split("-")[0] in scopes
    ]
    report["removed"] = [r["code"] for r in removed]
    if not apply:
        return report
    for row in removed + [r for r, q in changes if r]:
        db.execute("update question set active=0 where uid=?", (row["uid"],))
    for row, q in changes:
        args = (q["id"], dump(q), version(q))
        if not row:
            db.execute("insert into question(code,body,version) values(?,?,?)", args)
            continue
        uid = row["uid"]
        db.execute(
            "insert into question_history(uid,body,version) values(?,?,?)",
            (uid, row["body"], row["version"]),
        )
        downgrade = int(row["version"] != args[2])
        if downgrade:
            db.execute("update mcq set retired=1 where uid=?", (uid,))
        db.execute(
            "update question set code=?,body=?,version=?,stage=max(stage-?,0),active=1 where uid=?",
            (*args, downgrade, uid),
        )
    # 更新后旧版本不再可答，保留已答轮次，未答的冲突项不计入当日目标。
    from ..practice import checkin, counts
    from ..scheduler import day

    today = day()
    db.execute(
        """update turn set skipped=1 where sid in (select id from session where day=?)
        and id not in (select turn_id from attempt)
        and not exists (select 1 from question q where q.uid=turn.uid and q.active=1
        and q.version=turn.version and not json_extract(q.body,'$.paused')
        and not coalesce(json_extract(q.body,'$.reference'),0))""",
        (today,),
    )
    daily = db.execute(
        "select id from session where day=? and kind='daily'", (today,)
    ).fetchone()
    if daily:
        checkin(db, daily[0], today)
        if not counts(db, daily[0])["goal"]:
            db.execute("update session set kind='archived' where id=?", (daily[0],))
    db.execute("insert into import_run(report) values(?)", (dump(report),))
    return report
