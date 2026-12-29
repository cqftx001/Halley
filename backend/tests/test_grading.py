import json

import httpx
import pytest
from bagu.grading import grade
from bagu.models import Settings

q = {"title": "测试", "answer_short": "短答", "points": ["甲", "乙"], "planned": False}


def response(indices, errors=None):
    if errors is None:
        errors = []
    data = {
        "points": [
            {"index": i, "verdict": "hit" if i == 0 else "partial", "evidence": "甲"}
            for i in indices
        ],
        "errors": errors,
        "comment": "反馈",
    }
    return httpx.Response(
        200,
        json={
            "choices": [
                {"message": {"content": "<think>略</think>" + json.dumps(data)}}
            ]
        },
    )


def test_grade():
    rs = iter([response([0, 0]), response([1, 0])])
    result = grade(
        q, "回答", Settings(model="test"), httpx.MockTransport(lambda r: next(rs))
    )
    assert result["passed"] and result["score"] == 0.75
    assert not grade(
        q,
        "回答",
        Settings(model="test"),
        httpx.MockTransport(lambda r: response([0, 1], ["错"])),
    )["passed"]


def test_failed():
    for f in [
        lambda r: response([1]),
        lambda r: httpx.Response(200, text="bad"),
        lambda r: httpx.Response(500),
    ]:
        with pytest.raises(ValueError):
            grade(q, "回答", Settings(model="test"), httpx.MockTransport(f))
