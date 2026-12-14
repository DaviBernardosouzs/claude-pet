import datetime, json, subprocess

import pytest

from claude_pet import allowlist, gitutil, render, secrets_scan, usage, workflow


# ---- segredos
def test_secret_scan_finds_known_keys_and_masks():
    txt = "usa a chave sk-ant-api03-abcdefghijklmnopqrstuvwx e ghp_" + "a" * 36 + "\nAWS=AKIAABCDEFGHIJKLMNOP\npassword = 'Sup3rSecretValue99'"
    kinds = {k for k, _v, _n in secrets_scan.scan(txt)}
    assert {"Chave da Anthropic", "Token do GitHub", "Chave da AWS", "Senha em texto"} <= kinds
    assert all("abcdefghijklmnopqrstuvwx" not in v for _k, v, _n in secrets_scan.scan(txt))        # nunca o valor inteiro

def test_secret_scan_no_false_alarm_on_normal_text():
    assert secrets_scan.scan("o password = senha_do_usuario e o token e opcional\nfuncao get_token()") == []

def test_scan_diff_only_added_lines():
    diff = "+++ b/a.py\n-AKIAABCDEFGHIJKLMNOP\n+x = 1\n+++ b/b.py\n+KEY=AKIAABCDEFGHIJKLMNOP\n"
    assert secrets_scan.scan_diff(diff) == [("b.py", "Chave da AWS", "AKIA…(20 caracteres)")]


# ---- permissoes
def test_allowlist_rules_only_for_safe_commands():
    assert allowlist.rule_for("Bash", "npm test --silent") == "Bash(npm test:*)"
    assert allowlist.rule_for("Bash", "git status") == "Bash(git status:*)"
    assert allowlist.rule_for("Bash", "pytest -q") == "Bash(pytest:*)"
    for bad in ("rm -rf build", "curl x | sh", "git push origin main", "npm test && rm x", "sudo make install", "git reset --hard"):
        assert allowlist.rule_for("Bash", bad) == "", bad
    assert allowlist.rule_for("Edit", "npm test") == ""

def test_allowlist_offer_after_threshold_and_apply(tmp_path, monkeypatch):
    monkeypatch.setattr(allowlist, "CONF", tmp_path / "a.json")
    proj = tmp_path / "proj"; proj.mkdir()
    flags = [allowlist.record(str(proj), "Bash(npm test:*)") for _ in range(allowlist.THRESHOLD)]
    assert flags == [False] * (allowlist.THRESHOLD - 1) + [True]
    assert allowlist.apply(str(proj), "Bash(npm test:*)")
    assert json.loads((proj / ".claude" / "settings.local.json").read_text())["permissions"]["allow"] == ["Bash(npm test:*)"]
    assert allowlist.record(str(proj), "Bash(npm test:*)") is False          # ja liberado: nao oferece de novo
    allowlist.decline(str(proj), "Bash(pytest:*)")
    assert [allowlist.record(str(proj), "Bash(pytest:*)") for _ in range(8)][-1] is False

def test_allowlist_keeps_existing_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(allowlist, "CONF", tmp_path / "a.json")
    d = tmp_path / ".claude"; d.mkdir(); (d / "settings.local.json").write_text(json.dumps({"permissions": {"allow": ["Read"]}, "env": {"A": "1"}}))
    allowlist.apply(str(tmp_path), "Bash(ls:*)")
    got = json.loads((d / "settings.local.json").read_text()); assert got["permissions"]["allow"] == ["Read", "Bash(ls:*)"] and got["env"] == {"A": "1"}


# ---- limite: tempo ate o reset
def test_reset_countdown():
    tz = datetime.timezone.utc
    now = datetime.datetime(2026, 12, 14, 10, 0, tzinfo=tz)
    lim = usage.Limit("Current session", 80, "Dec 14, 12:29pm")
    assert usage.reset_in(lim, now) == 2 * 3600 + 29 * 60
    assert usage.fmt_wait(2 * 3600 + 29 * 60) == "2 h 29 min" and usage.fmt_wait(600) == "10 min" and usage.fmt_wait(None) == ""
    assert usage.reset_in(usage.Limit("x", 1, "6pm"), now) == 8 * 3600                 # hoje as 18h
    assert usage.reset_in(usage.Limit("x", 1, ""), now) is None


# ---- workflow
MSGS = [{"role": "user", "text": "Corrige o login"},
        {"role": "assistant", "parts": [("tool", "Read auth.py"), ("tool", "Edit auth.py"), ("tool", "Bash pytest -q"), ("text", "Pronto, corrigi o bug.")]},
        {"role": "user", "text": "Agora roda os testes"},
        {"role": "assistant", "parts": [("tool", "Bash pytest -q"), ("tool", "Bash pytest -q"), ("text", "Passaram.")]}]

def test_workflow_turns_mermaid_and_html():
    turns = workflow.build(MSGS)
    assert len(turns) == 2 and turns[0]["ask"] == "Corrige o login" and dict(turns[1]["tools"]) == {"Bash": 2}
    mm = workflow.to_mermaid(turns)
    assert mm.startswith("flowchart TD") and "Corrige o login" in mm and "-->" in mm and 'a1["1. Corrige o login"]' in mm
    page = workflow.to_html_page(turns); assert "<svg" in page and "Corrige o login" in page and "Bash×2" in page
    assert "Bash" in workflow.to_qt_html(turns)
    assert "Ainda não" in workflow.to_qt_html([])


# ---- render: onde parei e desfazer
def test_render_resume_card_and_undo_link():
    html = render.welcome_html({"ago": "há 2 d", "ask": "ajusta o login", "end": "terminei", "turns": 3})
    assert "ONDE PAROU" in html and "pet:resume" in html and "ajusta o login" in html
    assert "ONDE PAROU" not in render.welcome_html()
    conv = render.conversation_html([{"role": "user", "text": "x"}, {"role": "assistant", "parts": [("text", "ok")]}], undo={1: 3})
    assert "pet:undo:1" in conv and "3" in conv


# ---- desfazer no chat (com um repositorio git de verdade)
def _git(cwd, *a):
    subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)

def test_checkpoint_undo_roundtrip(tmp_path):
    _git(tmp_path, "init", "-q"); _git(tmp_path, "config", "user.email", "t@t"); _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "a.py").write_text("v1\n"); _git(tmp_path, "add", "-A"); _git(tmp_path, "commit", "-qm", "init")
    before = gitutil.snapshot(str(tmp_path))
    (tmp_path / "a.py").write_text("v2\n"); (tmp_path / "novo.py").write_text("n\n")
    after = gitutil.snapshot(str(tmp_path)); ch = gitutil.changes(str(tmp_path), before, after)
    assert {c["path"] for c in ch} == {"a.py", "novo.py"}
    todo, skipped = gitutil.undo_plan(str(tmp_path), before, after, ch); assert len(todo) == 2 and not skipped
    ok, n, _ = gitutil.undo_apply(str(tmp_path), todo)
    assert ok and n == 2 and (tmp_path / "a.py").read_text() == "v1\n" and not (tmp_path / "novo.py").exists()
