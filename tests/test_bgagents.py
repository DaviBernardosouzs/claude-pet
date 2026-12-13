import json
from claude_pet import bgagents
from claude_pet.bgagents import clean_log, is_trusted

def test_clean_log_strips_terminal_codes():
    raw = "\x1b[2J\x1b[H\x1b[38;2;215;119;87m ▐▛███▜▌\x1b[39m Claude Code\x1b[1B\n\n\n\x1b[1mok\x1b[22m\r\n"
    out = clean_log(raw)
    assert "\x1b" not in out and "Claude Code" in out and "ok" in out and "\n\n\n" not in out

def test_trust_is_not_inherited_from_parent(tmp_path, monkeypatch):
    parent = tmp_path / "docs"; child = parent / "proj"; child.mkdir(parents=True)
    monkeypatch.setattr(bgagents, "trusted_dirs", lambda: {str(parent)})
    monkeypatch.setattr(bgagents, "git_root", lambda cwd: "")
    assert is_trusted(str(parent)) and not is_trusted(str(child))

def test_trust_by_git_root(tmp_path, monkeypatch):
    root = tmp_path / "repo"; sub = root / "src"; sub.mkdir(parents=True)
    monkeypatch.setattr(bgagents, "trusted_dirs", lambda: {str(root)})
    monkeypatch.setattr(bgagents, "git_root", lambda cwd: str(root))
    assert is_trusted(str(sub))

def test_home_never_trusted(monkeypatch):
    import pathlib
    monkeypatch.setattr(bgagents, "trusted_dirs", lambda: {str(pathlib.Path.home())})
    assert not is_trusted(str(pathlib.Path.home()))

def test_clean_log_turns_cursor_moves_into_lines():
    raw = "\x1b[2J\x1b[H ▐▛███▜▌\x1b[12GClaude Code\x1b[1B\x1b[3G❯ Responda apenas: pronto\x1b[1B──────────────\x1b[1Bpronto"
    out = clean_log(raw).splitlines()
    assert any("Claude Code" in l for l in out) and any(l.strip() == "❯ Responda apenas: pronto" for l in out)
    assert out[-1] == "pronto" and not any("────" in l for l in out)

def test_blocked_now_detects_only_background_agents_waiting():
    from claude_pet.bgagents import blocked_now, waiting_label
    sess = [{"id": "a1", "kind": "background", "status": "waiting", "waitingFor": "permission prompt", "state": "blocked"},
            {"id": "b2", "kind": "background", "status": "busy"},
            {"id": "c3", "kind": "interactive", "status": "waiting", "state": "blocked"},          # sessao do terminal: nao e do pet
            {"kind": "background", "status": "waiting"}]                                           # sem id
    assert list(blocked_now(sess)) == ["a1"] and waiting_label(sess[0]) == "pedindo permissão"

def test_needs_you_emitted_once_per_wait(monkeypatch):
    import json
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from claude_pet.bgagents import BgService
    svc = BgService(); got = []; svc.needs_you.connect(got.append)
    waiting = [{"id": "a1", "kind": "background", "status": "waiting", "state": "blocked"}]
    def fake_run(args, done, cwd=None): done(True, json.dumps(fake_run.data), "")
    monkeypatch.setattr(svc, "_run", fake_run)
    fake_run.data = waiting; svc.poll(); svc.poll()
    assert len(got) == 1                                                                           # nao repete a cada consulta
    fake_run.data = [{"id": "a1", "kind": "background", "status": "busy"}]; svc.poll()
    fake_run.data = waiting; svc.poll()
    assert len(got) == 2                                                                           # voltou a travar: avisa de novo
