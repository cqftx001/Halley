import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Tier = Literal["core", "common", "extended"]
TIERS = ["core", "common", "extended"]


class Settings(BaseModel):
    interview: str = ""
    mynotes: str = ""
    interview_url: str = "https://github.com/cqftx001/Interview.md"
    mynotes_url: str = "https://github.com/cqftx001/myNotes"
    interview_branch: str = "main"
    mynotes_branch: str = "main"

    @field_validator("interview_url", "mynotes_url")
    @classmethod
    def github_url(cls, value):
        value = value.strip().rstrip("/").removesuffix(".git")
        if not re.fullmatch(
            r"https://github\.com/[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_-][a-zA-Z0-9._-]{0,99}",
            value,
        ):
            raise ValueError("请填写不含凭据的 GitHub HTTPS 仓库地址")
        return value

    @field_validator("interview_branch", "mynotes_branch")
    @classmethod
    def branch(cls, value):
        name = value.strip()
        if (
            not re.fullmatch(r"[\w][\w./-]{0,199}", name)
            or ".." in name
            or any(
                not part or part.startswith(".") or part.endswith((".", ".lock"))
                for part in name.split("/")
            )
        ):
            raise ValueError("分支名格式不正确")
        return name

    @field_validator("interview", "mynotes")
    @classmethod
    def directory(cls, value):
        value = value.strip()
        if value and (not value.startswith(("/", "~/")) or "://" in value):
            raise ValueError("本地目录应为绝对路径或以 ~/ 开头")
        return value

    goal: int = Field(20, ge=1, le=100)
    new_limit: int = Field(8, ge=0, le=100)
    tiers: list[Tier] = Field(default_factory=lambda: ["core"], min_length=1)
    projects: bool = False
    core: int = Field(10, ge=1)
    common: int = Field(5, ge=1)
    main: int = Field(15, ge=1)
    intervals: list[int] = Field(
        default_factory=lambda: [1, 2, 4, 7, 15, 30], min_length=6, max_length=6
    )
    asr_mode: Literal["auto", "cpu"] = "auto"
    model: str = Field("qwen4:35b-a3b-nvfp4", max_length=120)
    decision_timeout: int | None = Field(None, ge=1, le=300)
    timeout: int = Field(60, ge=1, le=300)
    threshold: float = Field(0.7, gt=0, le=1)

    @model_validator(mode="after")
    def valid(self):
        if (
            self.core <= self.common
            or self.intervals != sorted(self.intervals)
            or not 1 <= min(self.intervals) <= max(self.intervals) <= 365
        ):
            raise ValueError("请检查分层阈值和复习间隔")
        if (
            not self.interview
            and not self.mynotes
            and self.interview_url.split("/")[-1].lower()
            == self.mynotes_url.split("/")[-1].lower()
        ):
            raise ValueError("两个仓库的目录名不能相同")
        return self


def settings(db):
    row = db.execute("select value from setting where key='config'").fetchone()
    return Settings.model_validate_json(row[0]) if row else Settings()


def can_practice(card):
    return not card["paused"] and not card.get("reference", False)


def tier(card, cfg):
    if card["freq"] >= cfg.core or (
        card["hook"]
        if card["project"]
        else card["exp_sets"] >= 2
        or card["id"].endswith(".1")
        and card["topic_total"] >= cfg.main
    ):
        return "core"
    return "common" if card["freq"] >= cfg.common else "extended"
