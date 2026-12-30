import json
import time
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .bank import questions
from .db import connect, dump
from .decision import choose
from .grading import grade
from .models import can_practice, settings
from .paper import Options, build, category
from .scheduler import advance, day


class Reply(BaseModel):
    step: int = Field(ge=0)
    answer: str = Field(max_length=16000)
    rating: Literal["会", "模糊", "不会"] | None = None


def clock():
    return int(time.time())


def load(db, sid):
    row = db.execute("select state from mock where sid=?", (sid,)).fetchone()
    if not row:
        raise ValueError("未找到这场面试")
    return json.loads(row[0])


def current(s):
    b = s["blocks"][s["index"]]
    return next((q for q in b["pool"] if q["id"] == s["follow"]), b["main"])


def save(db, s):
    db.execute(
        "update mock set state=?,ended=? where sid=?", (dump(s), s["ended"], s["sid"])
    )


def show(db, s):
    q = current(s)
    if q["uid"] is not None:
        db.execute("insert into mock_seen values(?,?,?)", (s["sid"], q["uid"], day()))


def finish(s):
    if s["ended"] is None:
        s["ended"] = min(clock(), s["deadline"])


def paper_topic(q):
    project = category(q)
    # 旧面试快照没有 project 字段，沿用题库中已有的项目简称。
    if not q.get("project", project in {"SH", "Polaris"}):
        return q["topic"]
    name = "Aquarius" if project == "SH" else project
    return f"{name} · {q['topic']}"


def view(s):
    now = clock()
    ended = s["ended"] or (s["deadline"] if now >= s["deadline"] else None)
    prompt = None
    if not ended:
        q = current(s)
        prompt = {k: q[k] for k in ("id", "title", "planned")}
        prompt["gradable"] = bool(q["points"])
    return {
        **{
            k: s[k]
            for k in ("sid", "day", "options", "history", "notices", "index", "depth")
        },
        "topics": [paper_topic(b["main"]) for b in s["blocks"]],
        "current": prompt,
        "remaining": 0 if ended else s["deadline"] - now,
        "elapsed": (ended or now) - s["started"],
        "finished": ended is not None,
    }


def recent_openings(db):
    # Count only the question actually shown first, not other projects on the paper.
    rows = db.execute(
        """
        select m.sid, json_extract(m.state, '$.blocks[0].main.id') as id
        from mock m
        join question q on q.uid = json_extract(m.state, '$.blocks[0].main.uid')
        where json_extract(q.body, '$.project')
        order by m.sid desc limit 30
        """
    )
    last_opened = {}
    for row in rows:
        last_opened.setdefault(category(row), row["sid"])
    return last_opened


def start(db, opts):
    now = clock()
    active = db.execute(
        "select sid from mock where ended is null and deadline>?", (now,)
    ).fetchone()
    if active:
        raise ValueError("已有进行中的面试，请先继续或结束")
    today = day()
    recent = dict(db.execute("select uid,max(day) from mock_seen group by uid"))
    blocks, notices = build(
        questions(db, settings(db)),
        opts,
        today,
        recent,
        last_opened=recent_openings(db) if opts.projects else {},
    )
    sid = db.execute(
        "insert into session(day,kind) values(?,'mock')", (today,)
    ).lastrowid
    deadline = now + 60 * opts.minutes
    s = {
        "sid": sid,
        "options": opts.model_dump(),
        "day": today,
        "started": now,
        "deadline": deadline,
        "ended": None,
        "blocks": blocks,
        "notices": notices,
        "history": [],
        "depth": 0,
        "index": 0,
        "follow": None,
    }
    db.execute(
        "insert into mock(sid,started,deadline,state) values(?,?,?,?)",
        (sid, now, deadline, dump(s)),
    )
    show(db, s)
    return view(s)


def verify(db, s, reply):
    history = s["history"]
    if reply.step < len(history):
        prev = history[reply.step]
        if reply.answer == prev["answer"] and reply.rating == prev["rating"]:
            return None
        raise ValueError("此轮已提交，请刷新")
    if s["ended"] or reply.step != len(history):
        raise ValueError("面试已结束或轮次已变化，请刷新")
    main = s["blocks"][s["index"]]["main"]
    q = current(s)
    active = {}
    for item in [main, q]:
        uid = item["uid"]
        if uid is None or uid in active:
            continue
        live = questions(db, settings(db), uid)
        if (
            not live
            or not can_practice(live[0])
            or live[0]["version"] != item["version"]
        ):
            raise ValueError("题目已变更或停用，请结束本场面试")
        active[uid] = live[0]
    return active.get(q["uid"], {})


def record(db, s, q, live, reply, result, cfg):
    today = day()
    mode = "self" if reply.rating else "text"
    update, note = advance(live, today, result["passed"], mode, cfg)
    main = s["blocks"][s["index"]]["main"]
    if s["depth"] and result.get("score") is not None and result["passed"]:
        first = s["history"][-s["depth"]]["result"]
        if first.get("score") is not None and first["passed"]:
            db.execute("update question set level=3 where uid=?", (main["uid"],))
            note += " · 主问题已达 L3"
    if update:
        db.execute(
            "update question set "
            + ",".join(k + "=?" for k in update)
            + " where uid=?",
            (*update.values(), q["uid"]),
        )
    result["note"] = note
    turn = db.execute(
        "insert into turn(sid,uid,version,fresh) values(?,?,?,?)",
        (s["sid"], q["uid"], q["version"], int(not live["reps"])),
    ).lastrowid
    db.execute(
        "insert into attempt(turn_id,day,mode,answer,result,passed) values(?,?,?,?,?,?)",
        (
            turn,
            today,
            mode,
            reply.model_dump_json(),
            dump(result),
            int(result["passed"]),
        ),
    )
    return turn, update.get("reps", live["reps"])


def submit(path, sid, reply):
    with connect(path) as db:
        s = load(db, sid)
        if verify(db, s, reply) is None:
            return view(s)
        if clock() >= s["deadline"]:
            raise ValueError("面试已到时，请查看报告")
        cfg = settings(db)
    # Never hold a SQLite lock while waiting for the local model.
    q = current(s)
    block = s["blocks"][s["index"]]
    if not reply.answer.strip() and not reply.rating:
        raise ValueError("回答不能为空")
    if q["uid"] is None or not q["points"]:
        if reply.rating:
            raise ValueError("本题仅供练习")
        result = {"passed": None, "comment": "无独立得分点，本轮仅练习"}
    elif reply.rating:
        result = {"passed": reply.rating == "会", "comment": "自评 · " + reply.rating}
    else:
        result = grade(q, reply.answer, cfg)
    asked = {r["id"] for r in s["history"]} | {q["id"]}
    decision = (
        choose(
            block["main"],
            q,
            reply.answer,
            result,
            block["pool"],
            asked,
            s["depth"],
            cfg,
        )
        if clock() < s["deadline"]
        else None
    )
    with connect(path, True) as db:
        s = load(db, sid)
        live = verify(db, s, reply)
        if live is None:
            return view(s)
        turn, reps = (
            record(db, s, q, live, reply, result, cfg)
            if result["passed"] is not None
            else (None, None)
        )
        if decision is None or clock() >= s["deadline"]:
            finish(s)
            decision = {
                "action": "next",
                "question_id": None,
                "reason": "面试时间已到",
                "by": "rule",
            }
        s["history"].append(
            {
                **reply.model_dump(),
                "turn": turn,
                "reps": reps,
                "index": s["index"],
                "depth": s["depth"],
                "id": q["id"],
                "title": q["title"],
                "topic": q["topic"],
                "points": q["points"],
                "reference": q["answer_short"] or q["answer_detail"],
                "result": result,
                "decision": decision,
            }
        )
        if decision["action"] == "follow_up":
            s["depth"] += 1
            s["follow"] = decision["question_id"]
        else:
            s["index"] += 1
            s["depth"] = 0
            s["follow"] = None
        if s["index"] == len(s["blocks"]):
            finish(s)
        if not s["ended"]:
            show(db, s)
        save(db, s)
        return view(s)


def router(path):
    api = APIRouter(prefix="/api/mock")

    @api.post("")
    def begin(opts: Options):
        with connect(path, True) as db:
            return start(db, opts)

    @api.get("")
    def recent():
        with connect(path) as db:
            return [
                dict(row)
                for row in db.execute(
                    """
                select m.sid, row_number() over (order by m.sid) as number,
                s.day,json_extract(state,'$.options.company') as company,
                json_extract(state,'$.options.direction') as direction,
                json_array_length(state,'$.history') as count,
                ended is not null or deadline<=? as finished
                from mock m join session s on s.id=m.sid order by m.sid desc limit 30""",
                    (clock(),),
                )
            ]

    @api.get("/{sid}")
    def resume(sid: int):
        with connect(path) as db:
            return view(load(db, sid))

    @api.post("/{sid}/answer")
    def answer(sid: int, reply: Reply):
        return submit(path, sid, reply)

    @api.post("/{sid}/end")
    def end(sid: int):
        with connect(path, True) as db:
            s = load(db, sid)
            finish(s)
            save(db, s)
            return view(s)

    return api
