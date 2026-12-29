import json
import sqlite3
from datetime import datetime

from fastapi import APIRouter

from .db import connect
from .importer.remote import SourceManager
from .importer.sync import Batch, sync
from .models import Settings, settings, tier


def questions(db, cfg, uid=None):
    data = []
    for row in db.execute(
        "select *, (select count(*) from mcq m where m.uid=question.uid and retired=0) as mcqs from question where active=1 and (? is null or uid=?) order by code",
        (uid, uid),
    ):
        q = dict(row)
        q.update(json.loads(q.pop("body")))
        q["tier"] = tier(q, cfg)
        data.append(q)
    return data


def router(path):
    sources = SourceManager(path)
    api = APIRouter(prefix="/api")

    @api.get("/settings")
    def config():
        with connect(path) as db:
            return settings(db)

    @api.put("/settings")
    def update(body: Settings):
        with connect(path, True) as db:
            db.execute(
                "insert or replace into setting values('config',?)",
                (body.model_dump_json(),),
            )
        return body

    @api.post("/backup")
    def backup():
        target = (
            path.parent
            / "backups"
            / datetime.now().strftime("halley-%Y%m%d-%H%M%S-%f.db")
        )
        target.parent.mkdir(exist_ok=True)
        with connect(path) as db:
            out = sqlite3.connect(target)
            try:
                db.backup(out)
            finally:
                out.close()
        return {"file": str(target)}

    @api.get("/questions")
    def bank():
        with connect(path) as db:
            return questions(db, settings(db))

    @api.post("/import/preview")
    def preview(body: Batch):
        if body.source or body.local:
            return sources.run()
        with connect(path) as db:
            return sync(db, body)

    @api.post("/import/apply")
    def apply(body: Batch):
        if body.source or body.local:
            return sources.run(body.token)
        with connect(path, True) as db:
            return sync(db, body, True)

    @api.get("/import/runs")
    def runs():
        with connect(path) as db:
            return [
                dict(stamp=r["stamp"], **json.loads(r["report"]))
                for r in db.execute(
                    "select * from import_run order by id desc limit 10"
                )
            ]

    return api
