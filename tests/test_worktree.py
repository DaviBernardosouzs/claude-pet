import os, subprocess
from claude_pet import gitutil, tasks

def sh(cwd, *a):
    subprocess.run(a, cwd=cwd, check=True, capture_output=True)

def repo(tmp_path):
    r = tmp_path / "proj"; r.mkdir()
    sh(r, "git", "init", "-q", "-b", "main"); sh(r, "git", "config", "user.email", "t@t"); sh(r, "git", "config", "user.name", "t")
    (r / "a.txt").write_text("um\n"); sh(r, "git", "add", "."); sh(r, "git", "commit", "-qm", "base")
    return r

def test_worktree_isolates_then_merges(tmp_path):
    r = repo(tmp_path); wt = str(tmp_path / "wt")
    ok, _ = gitutil.worktree_add(str(r), wt, "claude-pet/x"); assert ok and os.path.isdir(wt)
    (tmp_path / "wt" / "novo.txt").write_text("feito pelo agente\n")
    assert not (r / "novo.txt").exists()                                          # o projeto nao foi tocado
    assert gitutil.uncommitted(wt) == ["novo.txt"]
    ok, _ = gitutil.commit(wt, ["novo.txt"], "feat: novo"); assert ok
    ok, info = gitutil.merge(str(r), "claude-pet/x", "mescla"); assert ok and info == "main"
    assert (r / "novo.txt").read_text() == "feito pelo agente\n"
    gitutil.worktree_remove(str(r), wt, "claude-pet/x")
    assert not os.path.isdir(wt) and "claude-pet/x" not in subprocess.run(["git", "branch"], cwd=r, capture_output=True, text=True).stdout

def test_conflicting_merge_is_aborted_cleanly(tmp_path):
    r = repo(tmp_path); wt = str(tmp_path / "wt"); gitutil.worktree_add(str(r), wt, "claude-pet/y")
    (tmp_path / "wt" / "a.txt").write_text("do agente\n"); gitutil.commit(wt, ["a.txt"], "agente")
    (r / "a.txt").write_text("seu\n"); sh(r, "git", "commit", "-qam", "seu")
    ok, info = gitutil.merge(str(r), "claude-pet/y", "m")
    assert not ok and "conflito" in info
    assert (r / "a.txt").read_text() == "seu\n" and gitutil.uncommitted(str(r)) == []        # nada pela metade: sem marcas de conflito

def test_route_model_and_limits():
    assert tasks.route_model("liste os arquivos") == "haiku"
    assert tasks.route_model("refatore o módulo de pagamentos") == "" and tasks.route_model("x" * 300) == ""
    t = tasks.Task(id="1", title="t", prompt="p", cwd="/x", project="x", max_minutes=1, max_cost=0.5)
    import time; t.started = time.time() - 30
    assert tasks.over_limit(t, 0.1) == "" and "US$ 0.50" in tasks.over_limit(t, 0.6)
    t.started = time.time() - 90; assert "1 min" in tasks.over_limit(t, 0.0)
    t.max_minutes = t.max_cost = 0; assert tasks.over_limit(t, 99) == ""

def test_auto_isolation_when_another_agent_is_in_same_repo(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(tasks, "DATA", tmp_path / "data")
    from claude_pet.settings import Settings
    r = repo(tmp_path); mgr = tasks.TaskManager(Settings())
    first = tasks.Task(id="aaa", title="1", prompt="p", cwd=str(r), project="proj", status="running", origin_cwd=str(r))
    second = tasks.Task(id="bbb", title="2", prompt="p", cwd=str(r), project="proj", origin_cwd=str(r))
    mgr.tasks = [first, second]
    mgr._isolate(second)
    assert second.isolate and second.worktree and second.cwd == second.worktree and os.path.isdir(second.cwd) and second.branch == "claude-pet/bbb"
    third = tasks.Task(id="ccc", title="3", prompt="p", cwd=str(r), project="proj", origin_cwd=str(r)); mgr.tasks = [third]
    mgr._isolate(third); assert not third.isolate and third.cwd == str(r)                    # sozinho no repo: roda direto
    assert second.repo_cwd == second.worktree

def _mgr(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(tasks, "DATA", tmp_path / "data")
    from claude_pet.settings import Settings
    m = tasks.TaskManager(Settings()); launched = []
    monkeypatch.setattr(m, "_launch", lambda t: (launched.append(t.id), setattr(t, "status", "running")))
    return m, launched

def test_queue_priority_and_dependencies(tmp_path, monkeypatch):
    m, launched = _mgr(tmp_path, monkeypatch)
    monkeypatch.setattr(tasks, "MAX_PARALLEL", 1)
    busy = m.add("ocupa", "/x"); assert launched == [busy.id]                           # ocupa o unico slot
    normal = m.add("normal", "/x"); urgent = m.add("urgente", "/x", priority=1)
    child = m.add("depois", "/x", deps=[normal.id])
    busy.status = "done"; m._pump()
    assert launched[-1] == urgent.id                                                    # prioridade alta passa na frente
    urgent.status = "done"; m._pump()
    assert launched[-1] == normal.id                                                    # child ainda espera o normal
    assert m.dep_state(child) == "wait" and child.status == "queued"
    normal.status = "done"; m._pump()
    assert launched[-1] == child.id

def test_broken_dependency_cancels_dependents(tmp_path, monkeypatch):
    m, launched = _mgr(tmp_path, monkeypatch)
    a = m.add("a", "/x"); b = m.add("b", "/x", deps=[a.id])
    a.status = "failed"; m._pump()
    assert b.status == "canceled" and "dependia" in b.note and b.id not in launched

def test_retry_requeues_failed_task_until_limit(tmp_path, monkeypatch):
    m, launched = _mgr(tmp_path, monkeypatch)
    t = m.add("flaky", "/x", max_retries=2)
    for expected in (1, 2):
        m._on_finished(t, False)
        assert t.attempts == expected and t.status == "running" and f"de 3" in t.note             # voltou para a fila e foi relancada
    m._on_finished(t, False); assert t.status == "failed" and t.attempts == 2                    # acabaram as tentativas
    u = m.add("cancelada", "/x", max_retries=3); u.status = "canceled"; m._on_finished(u, False); assert u.status == "canceled"
