import json
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, StrictInt

from . import points, stats
from .bank import questions
from .db import connect, dump
from .grading import grade
from .models import can_practice, settings
from .scheduler import advance, daily, day


class Start(BaseModel):
    kind: Literal["daily", "drill", "sweep"] = "daily"
    ids: list[int] = Field(default_factory=list, max_length=100)


class Submission(BaseModel):
    turn: int
    mode: Literal["self", "text", "mcq", "points"]
    answer: str = Field("", max_length=16000)
    choices: list[StrictInt] = Field(default_factory=list)


def lookup(db, sid):
    s = db.execute("select * from session where id=?", (sid,)).fetchone()
    if not s or s["kind"] == "mock" or s["day"] != day():
        raise ValueError("题单已过期，请回到今日页")
    return s


def rows(db, sid):
    return db.execute(
        """select t.*,a.passed,a.result from turn t left join attempt a on t.id=a.turn_id
    where sid=? and skipped=0 order by t.id""",
        (sid,),
    ).fetchall()


def counts(db, sid):
    items = rows(db, sid)
    return {
        "goal": sum(1 for r in items if not r["retry"]),
        "done": sum(1 for r in items if not r["retry"] and r["result"]),
        "total": len(items),
        "answered": sum(r["passed"] is not None for r in items),
        "correct": sum(r["passed"] or 0 for r in items),
        "fresh": sum(r["fresh"] for r in items),
    }


def checkin(db, sid, today):
    c = counts(db, sid)
    db.execute(
        "insert or replace into checkin values(?,?,?)", (today, c["goal"], c["done"])
    )


def current(db, sid):
    s = lookup(db, sid)
    c = counts(db, sid)
    result = dict(sid=sid, kind=s["kind"], **c, item=None)
    row = next((r for r in rows(db, sid) if r["result"] is None), None)
    if row:
        q = next(
            (
                q
                for q in questions(db, settings(db), row["uid"])
                if q["uid"] == row["uid"] and can_practice(q)
            ),
            None,
        )
        if not q or q["version"] != row["version"]:
            raise ValueError("题库已更新，请重新开始")
        mcq = None
        if row["mcq_id"]:
            m = db.execute(
                "select body from mcq where id=? and retired=0", (row["mcq_id"],)
            ).fetchone()
            if m:
                data = json.loads(m[0])
                mcq = {k: data[k] for k in ("stem", "options", "type")}
        if row["point_options"]:
            result["point_review"] = points.view(json.loads(row["point_options"]))
        result.update(item=q, turn=row["id"], retry=bool(row["retry"]), mcq=mcq)
    return result


def choose_mcq(db, uid):
    r = db.execute(
        """select m.id from mcq m left join turn t on t.mcq_id=m.id left join attempt a on a.turn_id=t.id and a.mode='mcq'
    where m.retired=0 and m.uid=? group by m.id order by coalesce((select a2.passed from turn t2 join attempt a2 on t2.id=a2.turn_id where t2.mcq_id=m.id and a2.mode='mcq' order by t2.id desc limit 1),1),count(a.turn_id),m.id limit 1""",
        (uid,),
    ).fetchone()
    return r[0] if r else None


def begin(db, body):
    today = day()
    cfg = settings(db)
    pool = {q["uid"]: q for q in questions(db, cfg) if can_practice(q)}
    if body.kind == "daily":
        existing = db.execute(
            "select id from session where day=? and kind='daily'", (today,)
        ).fetchone()
        if existing:
            return current(db, existing[0])
        due, fresh = daily(pool.values(), today, cfg)
        selected = due + fresh
    elif body.kind == "sweep":
        selected = sorted(
            (
                q
                for q in pool.values()
                if q["tier"] == "extended"
                and not q["reps"]
                and q["mcqs"]
                and (cfg.projects or not q["project"])
            ),
            key=lambda q: -q["freq"],
        )[:10]
    else:
        selected = [pool[i] for i in dict.fromkeys(body.ids) if i in pool]
    if not selected:
        raise ValueError("此范围暂无可练题目")
    sid = db.execute(
        "insert into session(day,kind) values(?,?)", (today, body.kind)
    ).lastrowid
    for q in selected:
        db.execute(
            "insert into turn(sid,uid,version,fresh,mcq_id) values(?,?,?,?,?)",
            (sid, q["uid"], q["version"], int(not q["reps"]), choose_mcq(db, q["uid"])),
        )
    if body.kind == "daily":
        checkin(db, sid, today)
    return current(db, sid)


def verify(db, body):
    row = db.execute("select * from turn where id=?", (body.turn,)).fetchone()
    if not row:
        raise ValueError("无效题目")
    saved = db.execute(
        "select result,answer from attempt where turn_id=?", (body.turn,)
    ).fetchone()
    if saved:
        if saved["answer"] != body.model_dump_json():
            raise ValueError("本轮已经作答，请刷新")
        return None, json.loads(saved["result"])
    state = current(db, row["sid"])
    if state.get("turn") != body.turn:
        raise ValueError("当前轮次已变化")
    return state, None


def submit(path, body):
    with connect(path) as db:
        state, saved = verify(db, body)
        if saved:
            return saved
        cfg = settings(db)
    # 模型等待期间释放连接。写入时复查轮次、内容版本和学习日。
    if state["kind"] == "sweep" and body.mode != "mcq":
        raise ValueError("扫盲区仅支持选择题")
    if body.mode == "text":
        if not body.answer.strip():
            raise ValueError("回答不能为空")
        feedback = grade(state["item"], body.answer, cfg)
    elif body.mode == "self":
        if body.answer not in ("会", "模糊", "不会"):
            raise ValueError("无效自评")
        feedback = {"passed": body.answer == "会", "comment": "自评 · " + body.answer}
    with connect(path, True) as db:
        now, saved = verify(db, body)
        if saved:
            return saved
        q = now["item"]
        today = day()
        if body.mode == "points":
            if not now.get("point_review"):
                raise ValueError("请先打开要点多选")
            stored = db.execute(
                "select point_options from turn where id=?", (body.turn,)
            ).fetchone()[0]
            feedback = points.evaluate(json.loads(stored), body.choices)
        if body.mode == "mcq":
            if not now["mcq"]:
                raise ValueError("选择题已停用")
            mcq = json.loads(
                db.execute(
                    "select body from mcq join turn on mcq.id=turn.mcq_id where turn.id=?",
                    (body.turn,),
                ).fetchone()[0]
            )
            if (
                not body.choices
                or len(set(body.choices)) != len(body.choices)
                or not set(body.choices) <= set(range(4))
            ):
                raise ValueError("请选择有效选项")
            ok = sorted(body.choices) == sorted(mcq["answer"])
            feedback = {
                "passed": ok,
                "comment": "正确" if ok else "未完全选对",
                "explanations": mcq["explanations"],
                "answer": mcq["answer"],
            }
        passed = feedback["passed"]
        guided = body.mode == "text" and now.get("point_review") is not None
        update, note = advance(
            q, today, passed, "points" if guided else body.mode, cfg, now["retry"]
        )
        if guided:
            note = "已查看要点，本轮按识别练习记录 · " + note
        if update:
            db.execute(
                "update question set "
                + ",".join(k + "=?" for k in update)
                + " where uid=?",
                (*update.values(), q["uid"]),
            )
        result = dict(**feedback, note=note, stage=update.get("stage", q["stage"]))
        db.execute(
            "insert into attempt(turn_id,day,mode,answer,result,passed) values(?,?,?,?,?,?)",
            (
                body.turn,
                today,
                body.mode,
                body.model_dump_json(),
                dump(result),
                int(passed),
            ),
        )
        if not passed and not now["retry"] and update:
            db.execute(
                "insert into turn(sid,uid,version,fresh,retry,mcq_id) select sid,uid,version,0,1,mcq_id from turn where id=?",
                (body.turn,),
            )
        if now["kind"] == "daily":
            checkin(db, now["sid"], today)
        return result


def router(path):
    api = APIRouter(prefix="/api")

    @api.post("/sessions")
    def start(body: Start):
        with connect(path, True) as db:
            return begin(db, body)

    @api.get("/sessions/{sid}/next")
    def get(sid: int):
        with connect(path) as db:
            return current(db, sid)

    @api.post("/turns/{turn}/points")
    def reveal(turn: int):
        with connect(path, True) as db:
            state, saved = verify(db, Submission(turn=turn, mode="points"))
            if saved or state["kind"] == "sweep":
                raise ValueError("此轮不可打开要点")
            if state.get("point_review"):
                return state["point_review"]
            options = points.make_options(db, state["item"])
            db.execute(
                "update turn set point_options=? where id=?", (dump(options), turn)
            )
            return points.view(options)

    @api.post("/attempts")
    def answer(body: Submission):
        return submit(path, body)

    @api.get("/stats")
    def statistics():
        with connect(path) as db:
            return stats.summarize(db, questions(db, settings(db)), day())

    @api.get("/today")
    def dashboard():
        with connect(path) as db:
            today = day()
            cfg = settings(db)
            cards = questions(db, cfg)
            row = db.execute(
                "select id from session where day=? and kind='daily'", (today,)
            ).fetchone()
            due, fresh = daily(cards, today, cfg)
            c = (
                counts(db, row[0])
                if row
                else {
                    "goal": len(due) + len(fresh),
                    "done": 0,
                    "fresh": len(fresh),
                    "total": len(due) + len(fresh),
                    "answered": 0,
                    "correct": 0,
                }
            )
            days = {r["day"]: dict(r) for r in db.execute("select * from checkin")}
            wins = {d for d, r in days.items() if r["done"] == r["goal"] and r["goal"]}
            cursor = date.fromisoformat(today) - timedelta(days=today not in wins)
            streak = 0
            while cursor.isoformat() in wins:
                streak += 1
                cursor -= timedelta(days=1)
            return dict(
                **c,
                day=today,
                days=days,
                streak=streak,
                checked=today in wins,
                started=bool(row),
                wins=len(wins),
                weak=stats.summarize(db, cards, today)["weak"],
                sweep=min(
                    10,
                    sum(
                        1
                        for q in cards
                        if can_practice(q)
                        and q["mcqs"]
                        and not q["reps"]
                        and q["tier"] == "extended"
                        and (cfg.projects or not q["project"])
                    ),
                ),
            )

    return api
