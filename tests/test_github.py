import os, stat, subprocess, sys
import pytest
from PySide6.QtWidgets import QApplication
from claude_pet import github, gitutil, tasks

def sh(cwd, *a, env=None):
    subprocess.run(a, cwd=cwd, check=True, capture_output=True, env=env)

def test_parse_ref_and_attachment():
    r = github.parse_ref("olha isso https://github.com/acme/api-server/issues/42 por favor")
    assert r == {"repo": "acme/api-server", "kind": "issue", "number": 42, "url": "https://github.com/acme/api-server/issues/42"}
    p = github.parse_ref("https://github.com/acme/api.v2/pull/7#discussion_r1"); assert p["kind"] == "pr" and p["repo"] == "acme/api.v2" and p["number"] == 7
    assert github.parse_ref("https://github.com/acme/api") is None and github.parse_ref("texto") is None
    kind, ref, label, sub = github.attachment(r); assert kind == "issue" and label == "acme/api-server#42" and "gh issue view 42 -R acme/api-server" in ref
    assert "NÃO comente" in github.review_prompt(p) and "Não faça push" in github.resolve_prompt(r)         # os dois prompts proibem agir no GitHub sozinho

def test_pasted_link_becomes_github_attachment():
    from PySide6.QtCore import QMimeData
    from claude_pet.quick import from_mime
    QApplication.instance() or QApplication([])
    m = QMimeData(); m.setText("https://github.com/acme/api/issues/9"); att = from_mime(m)
    assert att[0] == "issue" and att[2] == "acme/api#9"

def test_parse_reviews_and_remote_match(tmp_path):
    rows = github.parse_reviews('[{"title":"Fix x","url":"https://github.com/a/b/pull/3","repository":{"nameWithOwner":"a/b"},"number":3,"updatedAt":"2026-12-13"}]')
    assert rows == [{"title": "Fix x", "url": "https://github.com/a/b/pull/3", "repo": "a/b", "number": 3, "updated": "2026-12-13"}] and github.parse_reviews("lixo") == []
    r = tmp_path / "r"; r.mkdir(); sh(r, "git", "init", "-q"); sh(r, "git", "remote", "add", "origin", "git@github.com:Acme/API.git")
    assert github.remote_matches(str(r), "acme/api") and not github.remote_matches(str(r), "acme/outro")

@pytest.mark.skipif(sys.platform.startswith("win"), reason="usa shell script")
def test_request_pr_pushes_branch_and_calls_gh_only_after_yes(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(tasks, "DATA", tmp_path / "data")
    origin = tmp_path / "origin.git"; origin.mkdir(); sh(origin, "git", "init", "-q", "--bare", "-b", "main")
    r = tmp_path / "proj"; r.mkdir(); sh(r, "git", "init", "-q", "-b", "main"); sh(r, "git", "config", "user.email", "t@t"); sh(r, "git", "config", "user.name", "t")
    (r / "a.txt").write_text("um\n"); sh(r, "git", "add", "."); sh(r, "git", "commit", "-qm", "base"); sh(r, "git", "remote", "add", "origin", str(origin)); sh(r, "git", "push", "-q", "origin", "main")
    wt = str(tmp_path / "wt"); assert gitutil.worktree_add(str(r), wt, "claude-pet/pr1")[0]
    (tmp_path / "wt" / "novo.txt").write_text("do agente\n")
    bindir = tmp_path / "bin"; bindir.mkdir(); log = tmp_path / "gh.log"
    gh = bindir / "gh"; gh.write_text(f'#!/bin/sh\necho "$@" >> {log}\nif [ "$1" = auth ]; then exit 0; fi\necho https://github.com/acme/proj/pull/99\n'); gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    from claude_pet.settings import Settings
    m = tasks.TaskManager(Settings()); t = tasks.Task(id="pr1", title="Resolver issue 9", prompt="p", cwd=wt, project="proj", status="done", origin_cwd=str(r), worktree=wt, branch="claude-pet/pr1",
                                                    changes=[{"path": "novo.txt", "status": "A", "add": 1, "del": 0, "sensitive": False}]); m.tasks.append(t)
    asked = []; m.permission.connect(lambda msg, h: asked.append((msg, h)))
    m.request_pr(t); assert asked and "pull request" in asked[0][0]["question"] and not log.exists() or "pr create" not in log.read_text()      # nada sai antes do Sim
    refs_before = subprocess.run(["git", "branch", "-a"], cwd=origin, capture_output=True, text=True).stdout; assert "claude-pet/pr1" not in refs_before
    asked[0][1].answer("allow")
    assert t.pr_url == "https://github.com/acme/proj/pull/99" and "pr create" in log.read_text() and "--head claude-pet/pr1" in log.read_text()
    assert "claude-pet/pr1" in subprocess.run(["git", "branch", "-a"], cwd=origin, capture_output=True, text=True).stdout          # a branch realmente chegou ao origin
    n = len(asked); m.request_pr(t); assert len(asked) == n                                                                           # ja aberto: nao pergunta de novo
