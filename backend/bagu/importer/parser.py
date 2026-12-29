import re

from pydantic import BaseModel, ConfigDict, Field

CATS = dict(
    zip(
        [
            "Java基础与并发",
            "JVM",
            "Spring",
            "MySQL",
            "Redis",
            "网络",
            "OS",
            "分布式",
            "AI-Agent",
            "其他",
            "StreamHub",
            "Polaris",
        ],
        [
            "Java",
            "JVM",
            "Spring",
            "MySQL",
            "Redis",
            "Net",
            "OS",
            "Dist",
            "Agent",
            "Other",
            "SH",
            "Polaris",
        ],
        strict=True,
    )
)


class Card(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]+-\d+\.\d+$")
    title: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    answer_short: str = ""
    answer_detail: str = ""
    points: list[str] = Field(default_factory=list)
    follow_ups: list[dict[str, str]] = Field(default_factory=list)
    source: str = ""
    topic_total: int = Field(default=0, ge=0)
    freq: int = Field(default=0, ge=0)
    freq_by_company: dict[str, int] = Field(default_factory=dict)
    exp_sets: int = Field(default=0, ge=0)
    project: bool = False
    hook: bool = False
    planned: bool = False
    paused: bool = False
    reference: bool = Field(default=False, exclude_if=lambda v: not v)
    warning: str = ""
    refs: list[dict] = Field(default_factory=list)

    def validate_payload(self):
        if any(not s.strip() for s in self.points):
            raise ValueError(self.id + " 得分点不能为空")
        if any(not {"q", "a"} <= set(f) for f in self.follow_ups):
            raise ValueError(self.id + " 追问缺少 q 或 a")
        for ref in self.refs:
            if (
                not all(isinstance(ref.get(k), str) for k in ("id", "company", "text"))
                or not isinstance(ref.get("count"), int)
                or not isinstance(ref.get("month", ""), str)
            ):
                raise ValueError(self.id + " 原题来源字段不正确")


class SectionSources(BaseModel):
    id: str
    topic: str
    source: str
    project: bool
    refs: list[dict] = Field(default_factory=list)
    freq: int = 0
    freq_by_company: dict[str, int] = Field(default_factory=dict)
    exp_sets: int = 0


def parse_note(text, category, points, *, project=False, sections=None):
    header = re.split(r"^## ", text, maxsplit=1, flags=re.MULTILINE)[0]
    notices = [
        line
        for line in header.splitlines()
        if line.lstrip().startswith((">", "🛑", "⚠", "**警告"))
    ]
    expired = re.compile(r"过时|过期|待重写|已失效|已废弃|待更新")
    warning = "\n".join(
        line for line in notices if expired.search(line) or "🛑" in line or "⚠" in line
    )
    paused = project and bool(expired.search(warning))
    cards = []
    for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        title = section.partition("\n")[0]
        match = re.match(r"(\d+)\. (.*)", title)
        if not match:
            continue
        no, topic = match.groups()
        total = re.search(r"合计\s*(\d+)", topic)
        intro, *blocks = re.split(r"^### ", section, flags=re.MULTILINE)
        citations = re.findall(r"^来源：(.*)$", intro, re.MULTILINE)
        if sections is not None and citations:
            sections.append(
                SectionSources(
                    id=f"{category}-{no}",
                    topic=topic,
                    project=project,
                    source="、".join(citations),
                )
            )
        for block in blocks:
            head, _, body = block.partition("\n")
            number, _, name = head.partition(" ")
            if not number.startswith(no + "."):
                raise ValueError(f"{category} 题号异常 {head}")
            key = f"{category}-{number}"
            source = ""
            short = []
            multiline = False
            inline = []
            follow = []
            detail = []
            skip = False
            for line in body.splitlines():
                if line.startswith("<a id="):
                    break
                if line.startswith(("**", "来源：")):
                    multiline = False
                if line.startswith("**接回项目"):
                    skip = True
                    continue
                if line.startswith("**"):
                    skip = False
                if skip or line.strip() == "---":
                    continue
                if line.startswith("来源："):
                    source = "、".join(filter(None, [source, line[3:]]))
                    continue
                if line.startswith("**得分点：**"):
                    inline = [
                        v.strip()
                        for v in line.split("**", 2)[2].split("｜")
                        if v.strip()
                    ]
                    continue
                if m := re.match(r"\*\*30 秒版[^*]*\*\*\s*(.*)", line):
                    multiline = not m[1].strip()
                    short = [] if multiline else [m[1]]
                    continue
                if m := re.match(r"\*\*追问：(.*?)\*\*\s*(.*)", line):
                    follow.append({"q": m[1], "a": m[2]})
                    continue
                (short if multiline else detail).append(line)
            cards.append(
                Card(
                    id=key,
                    title=name,
                    topic=topic,
                    answer_short="\n".join(short),
                    answer_detail="\n".join(detail),
                    points=inline or points.get(key, []),
                    follow_ups=follow,
                    source=source,
                    project=project,
                    hook=bool(
                        re.search(
                            r"简历(?:钩子|第\s*[0-9一二三四五六七八九十]+\s*条)", source
                        )
                    ),
                    reference=project and no == "0" and "口径" in topic,
                    planned="计划中" in name,
                    warning=warning,
                    paused=paused,
                    topic_total=int(total[1]) if total else 0,
                )
            )
    if not cards or len(cards) != len(re.findall(r"^### ", text, re.MULTILINE)):
        raise ValueError(f"{category} 文件为空或题目标题格式异常，请检查后重试")
    return cards
