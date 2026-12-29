"""Git 使用临时目录中的测试仓库，完全离线，不接触用户凭据。"""

import json
import subprocess

import pytest
from bagu.importer.parser import CATS
from bagu.main import create_app
from fastapi.testclient import TestClient


def run(repo, *args):
    return subprocess.run(
        [
            "git",
            "-c",
            "user.email=tests@example.invalid",
            "-c",
            "user.name=Halley",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def commit(path):
    run(path, "add", ".")
    run(path, "commit", "-m", "测试快照")
    return run(path, "rev-parse", "HEAD")


@pytest.fixture
def repos(tmp_path, monkeypatch):
    base = tmp_path / "remote"
    a = base / "Interview.md"
    b = base / "myNotes"
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "url." + base.as_uri() + "/.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "https://github.com/cqftx001/")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    for folder in (a, b):
        folder.mkdir(parents=True)
        run(folder, "init", "-b", "main")
    (a / "index").mkdir()
    for name in ("topics.md", "topics-detail.md", "project-questions.md"):
        (a / "index" / name).write_text("索引")
    for cat in CATS:
        rel = (
            f"projects/{cat}/00_项目考点速记.md"
            if cat in ("Polaris", "StreamHub")
            else f"notes/{cat}/00_面经{cat}题速记.md"
        )
        f = a / rel
        f.parent.mkdir(parents=True)
        f.write_text("## 2. 主题\n### 2.1 标题\n**30 秒版：** 答案")
    (b / "tools").mkdir()
    (b / "tools/points_all.json").write_text(json.dumps({"Java-2.1": ["一"]}))
    commit(a)
    commit(b)
    with TestClient(create_app(tmp_path / "data" / "test.db")) as client:
        yield client, a, b, tmp_path / "data/sources"


def preview(c):
    return c.post("/api/import/preview", json={"source": True})


def apply(c, r):
    return c.post(
        "/api/import/apply", json={"source": True, "token": r.json()["token"]}
    )


def test_git_sync(repos):
    c, a, b, cache = repos
    assert not cache.exists()
    r = preview(c)
    assert r.status_code == 200, r.text
    assert len(r.json()["added"]) == 12
    for name in ("Interview.md", "myNotes"):
        assert run(cache / name, "rev-parse", "--is-shallow-repository") == "true"
    assert not c.get("/api/questions").json()
    f = a / "notes/JVM/00_面经JVM题速记.md"
    f.write_text(f.read_text() + "修订")
    new = commit(a)
    assert apply(c, r).status_code == 200
    assert run(cache / "Interview.md", "rev-parse", "HEAD") != new
    r = preview(c)
    assert r.json()["changed"] == ["JVM-2.1"]
    assert r.json()["sources"]["Interview.md"]["commit"] == new
    assert apply(c, r).status_code == 200
    assert preview(c).json()["unchanged"] == 12
    run(b, "checkout", "-b", "review/v2")
    (b / "tools/points_all.json").write_text(json.dumps({"Java-2.1": ["二"]}))
    expected = commit(b)
    c.put("/api/settings", json={"mynotes_branch": "review/v2"})
    r = preview(c)
    assert r.json()["sources"]["myNotes"]["commit"] == expected
    assert r.json()["changed"] == ["Java-2.1"]
    assert apply(c, r).status_code == 200
    assert (
        c.get("/api/import/runs").json()[0]["sources"]["myNotes"]["branch"]
        == "review/v2"
    )


def test_failure_preserves_both(repos):
    c, a, b, cache = repos
    assert apply(c, preview(c)).status_code == 200
    before = c.get("/api/questions").json()
    old = [run(cache / p.name, "rev-parse", "HEAD") for p in (a, b)]
    pending = preview(c)
    (a / "index/topics.md").write_text("新索引")
    commit(a)
    b.rename(b.parent / "offline")
    r = preview(c)
    assert r.status_code == 400 and "myNotes" in r.json()["detail"]
    assert [run(cache / p.name, "rev-parse", "HEAD") for p in (a, b)] == old
    assert apply(c, pending).status_code == 400
    assert c.get("/api/questions").json() == before
    assert len(c.get("/api/import/runs").json()) == 1


def test_local_override(repos):
    c, a, _b, cache = repos
    assert c.put("/api/settings", json={"interview": str(a)}).status_code == 200
    r = preview(c)
    assert r.status_code == 200, r.text
    assert not (cache / "Interview.md").exists() and (cache / "myNotes").exists()
    assert r.json()["sources"]["Interview.md"] == {"local": True}
    assert apply(c, r).status_code == 200


def test_no_credentials(repos):
    c, _a, _b, cache = repos
    for overrides in [
        {"mynotes_url": "https://example:secret@github.com/cqftx001/myNotes"},
        {"interview_url": "file:///tmp/fake"},
        {"interview_branch": "--upload-pack=x"},
        {"mynotes_url": "https://github.com/cqftx001/myNotes?token=secret"},
    ]:
        invalid = c.put("/api/settings", json=overrides)
        assert invalid.status_code == 422 and "secret" not in invalid.text
    assert "secret" not in c.get("/api/settings").text
    assert not cache.exists()


def test_first_clone_failure(repos):
    c, _a, _b, cache = repos
    c.put("/api/settings", json={"mynotes_branch": "absent"})
    r = preview(c)
    assert r.status_code == 400 and "分支" in r.json()["detail"]
    assert list(cache.iterdir()) == []
    assert not c.get("/api/import/runs").json()


def test_invalid_source_snapshot(repos):
    c, a, _b, cache = repos
    r = preview(c)
    assert apply(c, r).status_code == 200
    old = run(cache / "Interview.md", "rev-parse", "HEAD")
    (a / "index/topics-detail.md").unlink()
    commit(a)
    assert preview(c).status_code == 400
    assert run(cache / "Interview.md", "rev-parse", "HEAD") == old
    assert len(c.get("/api/questions").json()) == 12
