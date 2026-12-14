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

def test_undo_reverts_only_what_the_agent_left_untouched(tmp_path):
    r = repo(tmp_path); (r / "b.txt").write_text("b\n"); sh(r, "git", "add", "."); sh(r, "git", "commit", "-qm", "b")
    before = gitutil.snapshot(str(r))
    (r / "a.txt").write_text("um\nlinha do agente\n"); (r / "novo.txt").write_text("criado\n"); (r / "b.txt").unlink(); (r / ".env").write_text("X=1\n")
    after = gitutil.snapshot(str(r)); ch = gitutil.changes(str(r), before, after)
    assert {c["path"] for c in ch} == {"a.txt", "novo.txt", "b.txt", ".env"}
    (r / "a.txt").write_text("um\nlinha do agente\ne eu mexi depois\n")                       # o usuario editou depois do agente
    todo, skipped = gitutil.undo_plan(str(r), before, after, ch)
    assert {p for p, _ in todo} == {"novo.txt", "b.txt"} and {p for p, _ in skipped} == {"a.txt", ".env"}      # a.txt (editado) e .env (sensivel) nao sao tocados
    ok, n, err = gitutil.undo_apply(str(r), todo)
    assert ok and n == 2 and not (r / "novo.txt").exists() and (r / "b.txt").read_text() == "b\n"            # criado some; apagado volta
    assert (r / "a.txt").read_text().endswith("e eu mexi depois\n") and (r / ".env").exists()

def test_risk_flags_are_local_and_specific():
    t = tasks.Task(id="1", title="t", prompt="p", cwd="/x", project="x")
    assert tasks.risk_flags(t) == []
    t.changes = [{"path": ".env", "status": "M", "add": 1, "del": 0, "sensitive": True}, {"path": "src/a.py", "status": "D", "add": 0, "del": 30, "sensitive": False},
                 {"path": "tests/test_a.py", "status": "D", "add": 0, "del": 10, "sensitive": False}, {"path": "uv.lock", "status": "M", "add": 900, "del": 5, "sensitive": False}]
    fl = " | ".join(tasks.risk_flags(t))
    assert "sensível" in fl and "apagou 2 arquivos" in fl and "mudança grande" in fl and "uv.lock" in fl and "apagou testes" in fl

def test_idle_only_tasks_wait_for_idle_and_pause_when_user_returns(tmp_path, monkeypatch):
    m, launched = _mgr(tmp_path, monkeypatch)
    t = m.add("de madrugada", "/x"); m.tasks.clear(); t.status = "queued"; t.idle_only = True; m.tasks.append(t)
    monkeypatch.setenv("CLAUDE_PET_FAKE_IDLE", "30"); m._pump(); assert t.status == "queued"            # 30 s parado: ainda nao (precisa de 2 min)
    monkeypatch.setenv("CLAUDE_PET_FAKE_IDLE", "400"); m._pump(); assert t.status == "running"
    import signal
    if not hasattr(signal, "SIGSTOP"):
        return                                                                                          # Windows: nao ha pausa de processo; so o inicio quando ocioso
    sent = []; monkeypatch.setattr(tasks.os, "kill", lambda pid, sig: sent.append((pid, int(sig))))
    class R:
        def pid(self): return 4242
    m._runners[t.id] = R()
    monkeypatch.setenv("CLAUDE_PET_FAKE_IDLE", "1"); m._idle_at = 0; m._idle_watch()
    assert t.paused and sent[-1] == (4242, int(signal.SIGSTOP))                                              # voce voltou: pausa
    monkeypatch.setenv("CLAUDE_PET_FAKE_IDLE", "500"); m._idle_at = 0; m._idle_watch()
    assert not t.paused and sent[-1] == (4242, int(signal.SIGCONT))                                          # parou de novo: retoma

def test_undo_through_manager_asks_first_and_marks_task(tmp_path, monkeypatch):
    m, _ = _mgr(tmp_path, monkeypatch); r = repo(tmp_path)
    before = gitutil.snapshot(str(r)); (r / "novo.txt").write_text("x\n"); (r / "a.txt").write_text("mudou\n"); after = gitutil.snapshot(str(r))
    t = tasks.Task(id="u1", title="t", prompt="p", cwd=str(r), project="proj", status="done", before=before, after=after, changes=gitutil.changes(str(r), before, after))
    m.tasks.append(t); asked = []
    m.permission.connect(lambda msg, h: asked.append((msg, h)))
    m.request_undo(t); assert len(asked) == 1 and "Desfazer" in asked[0][0]["question"] and (r / "novo.txt").exists()      # nada acontece antes do Sim
    asked[0][1].answer("deny"); assert (r / "novo.txt").exists() and not t.reverted
    m.request_undo(t); asked[1][1].answer("allow")
    assert not (r / "novo.txt").exists() and (r / "a.txt").read_text() == "um\n" and t.reverted and t.reviewed and not t.pending_review

def test_review_uses_cheap_helper_and_stores_short_answer(tmp_path, monkeypatch):
    m, _ = _mgr(tmp_path, monkeypatch); r = repo(tmp_path)
    before = gitutil.snapshot(str(r)); (r / "a.txt").write_text("mudou\n"); after = gitutil.snapshot(str(r))
    t = tasks.Task(id="r1", title="t", prompt="troque o texto", cwd=str(r), project="proj", status="done", before=before, after=after, changes=gitutil.changes(str(r), before, after))
    seen = {}
    monkeypatch.setattr(tasks.llm, "quick", lambda owner, label, prompt, cb: (seen.update(label=label, prompt=prompt), cb("RISCO: a.txt perdeu conteúdo\n\nOK: resto\nlinha3\nlinha4\nlinha5")))
    m.request_review(t)
    assert seen["label"] == "revisao-do-resultado" and "troque o texto" in seen["prompt"] and "-um" in seen["prompt"] and "+mudou" in seen["prompt"]
    assert t.review.splitlines()[0].startswith("RISCO:") and len(t.review.splitlines()) == 4                 # no maximo 4 linhas
