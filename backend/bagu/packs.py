import json
import uuid
from random import shuffle
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, StrictInt, ValidationError, model_validator

from .bank import questions
from .db import connect, dump
from .models import can_practice, settings


class Distractor(BaseModel):
    text: str = Field(min_length=1)
    why: str = Field(min_length=1)


class Choice(BaseModel):
    point_distractors: list[Distractor] = Field(default_factory=list, max_length=8)
    type: Literal["single", "multiple"]
    stem: str = Field(min_length=1)
    options: list[str] = Field(min_length=4, max_length=4)
    explanations: list[str] = Field(min_length=4, max_length=4)
    answer: list[StrictInt] = Field(min_length=1, max_length=4)
    point_refs: list[StrictInt]

    @model_validator(mode="after")
    def validate_choices(self):
        if (
            not all(s.strip() for s in [self.stem, *self.options, *self.explanations])
            or len({s.strip() for s in self.options}) != 4
        ):
            raise ValueError("选项必须互异，题干、选项及解释不能为空")
        if (
            (self.type == "single") != (len(self.answer) == 1)
            or len(set(self.answer)) != len(self.answer)
            or not set(self.answer) <= set(range(4))
        ):
            raise ValueError("正确选项数量或下标有误")
        if self.point_distractors and self.type != "multiple":
            raise ValueError("原题干扰项仅填写在多选题中")
        return self


def shuffled_choice(choice: Choice) -> Choice:
    # order 的每一项是该位置对应的原下标，得分点编号与选项顺序无关。
    order = list(range(len(choice.options)))
    shuffle(order)
    return choice.model_copy(
        update={
            "options": [choice.options[i] for i in order],
            "explanations": [choice.explanations[i] for i in order],
            "answer": [new for new, old in enumerate(order) if old in choice.answer],
        }
    )


class Pair(BaseModel):
    question_id: str
    mcqs: list[Choice] = Field(min_length=2, max_length=2)


class Output(BaseModel):
    pack_id: str
    items: list[Pair]


class Selection(BaseModel):
    ids: list[int]


def router(path):
    api = APIRouter(prefix="/api")

    @api.post("/packs/mcq/export")
    def export(body: Selection):
        with connect(path, True) as db:
            pool = [
                q
                for q in questions(db, settings(db))
                if q["uid"] in body.ids
                and can_practice(q)
                and q["points"]
                and q["answer_short"]
            ]
            if not pool:
                raise ValueError("范围内没有同时具备短答和得分点的可用题")
            packs = []
            for i in range(0, len(pool), 30):
                group = pool[i : i + 30]
                key = "mcq-" + uuid.uuid4().hex
                manifest = {q["id"]: [q["uid"], q["version"]] for q in group}
                db.execute(
                    "insert into pack(id,manifest) values(?,?)", (key, dump(manifest))
                )
                packs.append(
                    {
                        "pack_id": key,
                        "input": [
                            {k: q[k] for k in ("id", "title", "answer_short", "points")}
                            for q in group
                        ],
                    }
                )
            return {
                "prompt": "每个批次单独输出一个符合 schema 的 JSON，原样返回 pack_id。每题各出一单选和一多选，四个选项和逐项解释，用常见误解作干扰项，所有下标从零开始。正确选项的位置要随机。另在 multiple 的 point_distractors 中提供 2 到 3 条针对原始 title 的错误要点，每条 text 是独立且有迷惑性的错误陈述，why 说明错因。不要重用正确得分点。只用提供的短答和得分点，中文作答，不补充外部知识。",
                "schema": Output.model_json_schema(),
                "packs": packs,
            }

    @api.post("/packs/mcq/import")
    def upload(body: dict):
        if (
            not isinstance(body.get("pack_id"), str)
            or not isinstance(body.get("items"), list)
            or not body["items"]
        ):
            raise ValueError("缺少批次或题目")
        with connect(path, True) as db:
            row = db.execute(
                "select manifest from pack where id=?", (body["pack_id"],)
            ).fetchone()
            if not row:
                raise ValueError("未找到本机生成批次")
            manifest = json.loads(row[0])
            errors = []
            accepted = []
            for i, item in enumerate(body["items"]):
                try:
                    pair = Pair.model_validate(item)
                    code = pair.question_id
                    if code not in manifest:
                        raise ValueError("不在本批次或已导入")
                    uid, version = manifest[code]
                    q = db.execute(
                        "select body from question where uid=? and version=? and code=? and active=1",
                        (uid, version, code),
                    ).fetchone()
                    if not q or not can_practice(json.loads(q[0])):
                        raise ValueError("题目已变更或停用")
                    if {m.type for m in pair.mcqs} != {"single", "multiple"}:
                        raise ValueError("需各一道单选和多选")
                    for m in pair.mcqs:
                        known = {p.strip() for p in json.loads(q[0])["points"]}
                        for d in m.point_distractors:
                            if (
                                not d.text.strip()
                                or not d.why.strip()
                                or d.text.strip() in known
                            ):
                                raise ValueError("干扰项不可重复或为空，且需注明错因")
                            known.add(d.text.strip())
                        if not set(m.point_refs) <= set(
                            range(len(json.loads(q[0])["points"]))
                        ):
                            raise ValueError("得分点越界")
                except (ValidationError, ValueError) as e:
                    errors.append(f"第 {i + 1} 项：{str(e).split(' [type=')[0][:240]}")
                    continue
                db.execute("update mcq set retired=1 where uid=?", (uid,))
                db.executemany(
                    "insert into mcq(uid,body) values(?,?)",
                    [(uid, shuffled_choice(m).model_dump_json()) for m in pair.mcqs],
                )
                accepted.append(code)
                del manifest[code]
            db.execute(
                "update pack set manifest=? where id=?",
                (dump(manifest), body["pack_id"]),
            )
            return {"accepted": accepted, "errors": errors}

    @api.get("/questions/{uid}/history")
    def history(uid: int):
        with connect(path) as db:
            return {
                "choices": [
                    dict(id=r["id"], **json.loads(r["body"]))
                    for r in db.execute(
                        "select * from mcq where uid=? and retired=0", (uid,)
                    )
                ],
                "answers": [
                    dict(r)
                    for r in db.execute(
                        "select day,mode,passed from attempt a join turn t on a.turn_id=t.id where t.uid=? order by a.turn_id desc limit 20",
                        (uid,),
                    )
                ],
            }

    @api.post("/mcq/{mid}/retire")
    def retire(mid: int):
        with connect(path, True) as db:
            db.execute("update mcq set retired=1 where id=?", (mid,))
        return {"ok": True}

    return api
