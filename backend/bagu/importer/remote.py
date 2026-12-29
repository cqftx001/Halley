"""同步只操作应用专用的 Git 副本。确认入库时仅读取预览版本。"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from threading import Lock

from ..db import connect
from ..models import settings
from .local import load_folder
from .sync import Batch, sync

SOURCES = (("interview", "Interview.md"), ("mynotes", "myNotes"))


def git(cwd, *args):
    # 不经 shell，不把 Git 的原始 stderr、代理地址或凭据回传给页面。
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in {
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_INDEX_FILE",
            "GIT_COMMON_DIR",
            "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            "GIT_TRACE",
            "GIT_TRACE_CURL",
            "GIT_CURL_VERBOSE",
        }
    }
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", LC_ALL="C")
    try:
        r = subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "submodule.recurse=false",
                *args,
            ],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=90,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        raise ValueError("Git 请求超时，请检查网络") from e
    except FileNotFoundError as e:
        raise ValueError("未找到 Git，请检查本机安装") from e
    if r.returncode:
        msg = r.stderr.lower()
        if any(
            t in msg
            for t in (
                b"permission denied",
                b"authentication",
                b"could not read username",
                b"repository not found",
                b"403",
                b"401",
            )
        ):
            raise ValueError("仓库不可访问，请检查地址和本机 Git 凭据")
        if any(t in msg for t in (b"remote branch", b"remote ref")):
            raise ValueError("没有找到指定分支")
        if any(
            t in msg
            for t in (
                b"could not resolve",
                b"failed to connect",
                b"network is unreachable",
                b"timed out",
            )
        ):
            raise ValueError("无法连接 GitHub，请检查网络")
        raise ValueError("Git 操作失败，请检查仓库、分支和本机权限")
    return r.stdout.decode("utf-8", errors="replace").strip()


def validate_copy(path):
    if (
        path.is_symlink()
        or (path / ".git").is_symlink()
        or not (path / ".git").is_dir()
        or not (path / ".git" / "halley-source").is_file()
    ):
        raise ValueError("题源目录不是 Halley 管理的副本，已停止更新")


def refresh(target, stage, url, branch):
    if target.exists() or target.is_symlink():
        validate_copy(target)
        shutil.copytree(target, stage, symlinks=True)
        git(stage, "remote", "set-url", "origin", url)
        # 显式指定 refspec，浅克隆切换分支时也能拿到新分支。
        ref = "refs/remotes/origin/" + branch
        git(
            stage,
            "fetch",
            "--depth=1",
            "--no-tags",
            "origin",
            f"+refs/heads/{branch}:{ref}",
        )
        git(stage, "reset", "--hard", ref)
    else:
        git(
            stage.parent,
            "clone",
            "--depth",
            "1",
            "--single-branch",
            "--branch",
            branch,
            "--",
            url,
            stage.name,
        )
        (stage / ".git" / "halley-source").write_text("1\n")
        # clone --branch 同时接受标签，题源必须是远程分支。
        git(stage, "rev-parse", "--verify", "refs/remotes/origin/" + branch)
    return git(stage, "rev-parse", "HEAD")


def install(staged):
    # 只有两份题源都解析通过才发布。若第二个 rename 失败，还原第一份。
    swaps = []
    try:
        for stage, target in staged:
            old = stage.parent / ("old-" + stage.name)
            if target.exists():
                target.rename(old)
            swaps.append((stage, target, old))
            stage.rename(target)
    except OSError:
        for stage, target, old in reversed(swaps):
            if target.exists():
                target.rename(stage)
            if old.exists():
                old.rename(target)
        raise


class SourceManager:
    def __init__(self, path):
        self.path = path
        self.cache = path.parent / "sources"
        self.lock = Lock()
        self.pending = None

    def run(self, token=None):
        if not self.lock.acquire(blocking=False):
            raise ValueError("已有同步正在执行，请稍后重试")
        try:
            apply = token is not None
            if apply and (not token or token != self.pending):
                raise ValueError("本次预览已失效，请重新同步")
            self.pending = None
            with connect(self.path) as db:
                cfg = settings(db)
            if self.cache.is_symlink():
                raise ValueError("题源缓存不能是符号链接")
            remote = not (cfg.interview and cfg.mynotes)
            if remote:
                self.cache.mkdir(mode=0o700, exist_ok=True)
            # 本地模式不会创建或更新任何仓库。
            with tempfile.TemporaryDirectory(
                dir=self.path.parent, prefix=".sync-"
            ) as temp:
                copies = []
                metadata = {}
                paths = {}
                for key, label in SOURCES:
                    local = getattr(cfg, key)
                    if local:
                        paths[key] = local
                        metadata[label] = {"local": True}
                        continue
                    url = getattr(cfg, key + "_url")
                    branch = getattr(cfg, key + "_branch")
                    target = self.cache / url.split("/")[-1]
                    try:
                        if apply:
                            validate_copy(target)
                            sha = git(target, "rev-parse", "HEAD")
                            source = target
                        else:
                            source = Path(temp) / key
                            sha = refresh(target, source, url, branch)
                            copies.append((source, target))
                    except ValueError as exc:
                        raise ValueError(
                            f"{label} · {exc}。未替换已有副本，题库未改动。"
                        ) from exc
                    paths[key] = str(source)
                    metadata[label] = {"url": url, "branch": branch, "commit": sha}
                batch = Batch(token=token or "")
                load_folder(batch, cfg.model_copy(update=paths))
                if not cfg.mynotes and not batch.points:
                    raise ValueError("远程 myNotes 未包含有效的得分点，保留已有副本")
                with connect(self.path, write=apply) as db:
                    if settings(db) != cfg:
                        raise ValueError("设置有变化，请重新预览")
                    report = sync(db, batch, apply, sources=metadata)
                if not apply:
                    install(copies)
                    self.pending = report["token"]
                return report
        except OSError as exc:
            raise ValueError("题源目录无法读写，未应用同步。请检查磁盘和权限") from exc
        finally:
            self.lock.release()
