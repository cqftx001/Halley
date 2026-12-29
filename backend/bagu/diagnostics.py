"""Local calibration on fixed examples and optional read-only library samples. No questions, attempts or model output are saved."""

import json
from threading import Lock
from time import monotonic

from fastapi import APIRouter

from .db import connect
from .grading import grade
from .models import settings

# Include paraphrase, omission, factual error, and a planned feature described as shipped.
CASES = (
    (
        "缓存击穿怎么处理？",
        ["只有一个请求重建缓存", "其他请求等待并重试"],
        "同一个热点键过期后只让拿到锁的请求查库并回填，没拿到锁的先等一会儿再读缓存。",
        True,
    ),
    (
        "为什么分页游标要带唯一编号？",
        ["时间戳可能重复", "用唯一编号打破并列，形成稳定的顺序"],
        "很多记录可能有相同的创建时间。",
        False,
    ),
    (
        "消息重复消费时怎么避免重复扣库存？",
        ["使用稳定的业务幂等键", "去重记录和扣减在同一事务提交"],
        "同一个业务事件重试时复用同一个编号，数据库用唯一约束去重，插入记录和扣减库存在一个事务里完成。",
        True,
    ),
    (
        "线程池的有界队列满了会怎样？",
        ["未达到最大线程数时尝试创建线程", "达到上限后触发拒绝策略"],
        "还没到最大线程数就尝试新建线程，达到上限则触发拒绝策略。所有拒绝策略都会直接抛异常。",
        False,
    ),
    (
        "当前服务如何部署，接下来如何扩展？",
        ["目前只有一个工作进程", "多进程部署仍在计划中"],
        "目前已经上线了多个工作进程，可以水平扩展。",
        False,
    ),
)
ISSUES = {
    "valid": "格式通过",
    "invalid_response": "返回内容缺少判分消息",
    "invalid_json": "模型未返回合法 JSON",
    "invalid_grade": "JSON 缺少字段或得分点编号不完整",
    "unavailable": "无法连接本机 Ollama，请检查服务与本机访问权限",
    "missing_model": "本机找不到所选模型或接口，请检查模型名称",
    "http_error": "本机 Ollama 请求失败",
    "timeout": "判分超时",
}
lock = Lock()


def probe(number, cfg, transport=None):
    if not 1 <= number <= len(CASES):
        raise ValueError("无效的样题编号")
    title, points, answer, expected = CASES[number - 1]
    q = {
        "title": title,
        "answer_short": "。".join(points),
        "points": points,
        "planned": number == 5,
    }
    return measure(number, cfg, title, q, answer, expected, transport)


def library_samples(db):
    """Use short-answer length quartiles to avoid benchmarking only tiny answers."""
    rows = db.execute("""
        SELECT body FROM question
        WHERE active=1 AND json_extract(body,'$.paused')=0
          AND coalesce(json_extract(body,'$.reference'),0)=0
          AND json_array_length(body,'$.points')=5
          AND length(trim(json_extract(body,'$.answer_short')))>0
        ORDER BY length(json_extract(body,'$.answer_short')),code
    """).fetchall()
    n = len(rows)
    indices = range(n) if n < 3 else (n * k // 4 for k in (1, 2, 3))
    return [json.loads(rows[i][0]) for i in indices]


def library_probe(number, cfg, samples, transport=None):
    index = number - len(CASES) - 1
    if not 0 <= index < len(samples):
        raise ValueError("此样题不可用，请刷新题库后再试")
    q = samples[index]
    # These natural-length answers have no human labels. Do not count them
    # in calibration accuracy, or return the user's question or answer text.
    return measure(
        number, cfg, "题库 " + q["id"], q, q["answer_short"], None, transport
    )


def measure(number, cfg, title, q, answer, expected, transport):
    if not cfg.model.strip():
        raise ValueError("请先在设置中选择本地模型")
    attempts = []
    start = monotonic()
    try:
        result = grade(q, answer, cfg, transport=transport, attempts=attempts)
    except ValueError:
        if not attempts:
            raise
        result = {}
    elapsed = round((monotonic() - start) * 1000)
    return {
        "number": number,
        "point_count": len(q["points"]),
        "answer_chars": len(answer),
        "title": title,
        "expected": expected,
        "passed": result.get("passed"),
        "score": result.get("score"),
        "attempts": attempts,
        "message": ISSUES[attempts[-1]],
        "duration_ms": elapsed,
        "model": cfg.model,
        "timeout": cfg.timeout,
        "threshold": cfg.threshold,
    }


def router(path):
    api = APIRouter(prefix="/api/diagnostics")

    @api.get("/samples")
    def samples():
        with connect(path) as db:
            return {"fixed": len(CASES), "library": len(library_samples(db))}

    @api.post("/grade/{number}")
    def check(number: int):
        with connect(path) as db:
            cfg = settings(db)
            extra = library_samples(db) if number > len(CASES) else []
        if not lock.acquire(blocking=False):
            raise ValueError("正在测试其他样题，请稍后再试")
        try:
            if number > len(CASES):
                return library_probe(number, cfg, extra)
            return probe(number, cfg)
        finally:
            lock.release()

    return api
