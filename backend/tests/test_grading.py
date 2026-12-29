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


@pytest.mark.parametrize(
    "wrapper",
    [
        "```json\n{}\n```",
        "<think>已分析</think>\n```JSON\n{}\n```",
        "<think>未结束\n{}",
        "<think>需要返回 {{points, errors}}，还有未闭合的 {{\n{}",
        '<think>示例 {{"index":0}}，以下是实际判分结果\n{}  \n',
        "{}<think>未结束",
        "<think>示例 {{}} 不是结论\n```json\n{}\n```",
    ],
)
def test_wrapped_grade_without_retry(wrapper):
    def reply(req):
        result = response([0, 1]).json()
        msg = result["choices"][0]["message"]
        msg["content"] = wrapper.format(msg["content"].split("</think>")[1])
        return httpx.Response(200, json=result)

    attempts = []
    result = grade(q, "回答", Settings(), httpx.MockTransport(reply), attempts=attempts)
    assert result["passed"] and attempts == ["valid"]


@pytest.mark.parametrize(
    "bad",
    [
        "<think>只有思考",
        '<think>未闭合\n{"points":[',
        '```json\n{"a":\n```',
        '<think>未闭合\n{"a":1}还有正文',
        '{"a":1}{"b":2}',
    ],
)
def test_reject_incomplete_or_trailing_content(bad):
    from bagu.grading import model_json

    with pytest.raises(ValueError):
        model_json(bad)


def test_truncated_outer_object_cannot_supply_an_incomplete_grade():
    # The inner object reaches EOF, but is not a valid grading result.
    def reply(req):
        content = '<think>未闭合\n{"outer":{"a":1}'
        return httpx.Response(
            200, json={"choices": [{"message": {"content": content}}]}
        )

    attempts = []
    with pytest.raises(ValueError, match="判分失败"):
        grade(q, "回答", Settings(), httpx.MockTransport(reply), attempts=attempts)
    assert attempts == ["invalid_grade", "invalid_grade"]


def test_tag_inside_json_is_literal():
    from bagu.grading import model_json

    data = {"comment": "<think>不要删除用户原文</think>"}
    assert model_json(json.dumps(data)) == data
