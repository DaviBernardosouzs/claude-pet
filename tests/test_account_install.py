import json
from claude_pet import account, install, plat, system

def test_parse_logged_in():
    a = account.parse_status(json.dumps({"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "pro", "email": "ana.souza@exemplo.com", "orgName": "Ana"}))
    assert a.logged_in and a.method_label == "assinatura Claude" and a.plan_label == "Pro" and a.email.endswith("@exemplo.com")

def test_parse_not_logged_in_and_garbage():
    assert not account.parse_status(json.dumps({"loggedIn": False})).logged_in
    assert account.parse_status("nao e json").error
    assert account.parse_status("").logged_in is False

def test_api_method_label():
    assert account.parse_status(json.dumps({"loggedIn": True, "authMethod": "console"})).method_label == "API (Console)"

def test_mask_email_hides_most_of_it():
    assert account.mask_email("ana.souza@exemplo.com") == "an…@exemplo.com"
    assert "souza" not in account.mask_email("ana.souza@exemplo.com") and account.mask_email("sem-arroba") == "sem-arroba"

def test_status_without_claude_installed(monkeypatch):
    monkeypatch.setattr(account.shutil, "which", lambda _: None)
    a = account.status(); assert not a.installed and not a.logged_in

def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(install, "SETTINGS", tmp_path / ".claude" / "settings.json"); (tmp_path / ".claude").mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg")); monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData")); monkeypatch.setattr(system, "HOME", lambda: tmp_path)       # nunca toca no HOME de verdade (LaunchAgents, Menu Iniciar)

def test_install_all_and_uninstall_all_roundtrip(tmp_path, monkeypatch, capsys):
    _isolate(monkeypatch, tmp_path)
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"theme": "dark", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo meu-hook"}]}]}}))
    install.install_all()
    d = json.loads((tmp_path / ".claude" / "settings.json").read_text())
    assert install.hooks_installed() and d["theme"] == "dark"                                    # nao perde o que ja tinha
    assert any("meu-hook" in h["command"] for e in d["hooks"]["Stop"] for h in e["hooks"])         # nem o hook de outra pessoa
    assert (tmp_path / ".claude" / "settings.json.bak-claude-pet").exists()                      # backup
    assert system.autostart_enabled() and system.menu_file().exists() and (system.icon_file().exists() or not plat.IS_LINUX)
    assert "claude_pet/hook.py" in json.dumps(d) and d["hooks"]["PermissionRequest"][0]["hooks"][0]["timeout"] == 70
    install.uninstall_all()
    assert not system.autostart_enabled() and not system.menu_file().exists()
    d2 = json.loads((tmp_path / ".claude" / "settings.json").read_text())
    assert not install.hooks_installed() and any("meu-hook" in h["command"] for e in d2["hooks"]["Stop"] for h in e["hooks"])
    assert not system.autostart_enabled() and not system.menu_file().exists()

def test_install_is_idempotent(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    install.install(); install.install()
    d = json.loads((tmp_path / ".claude" / "settings.json").read_text())
    assert all(sum("claude_pet/hook.py" in h["command"] for e in v for h in e["hooks"]) == 1 for v in d["hooks"].values())

def test_hook_command_uses_pets_own_python():
    import pathlib, sys
    assert install._cmd().lstrip('"').startswith(pathlib.Path(sys.executable).as_posix())            # barras normais, valem no bash e no Windows

def test_auto_sync_connects_only_when_logged_in(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"theme": "dark"}))          # o caso real: a pessoa ja tem configuracao
    monkeypatch.setattr(account, "status", lambda: account.Account(installed=True, logged_in=False))
    assert install.auto_sync() == [] and not install.hooks_installed()            # sem conta: nao mexe em nada
    monkeypatch.setattr(account, "status", lambda: account.Account(installed=True, logged_in=True))
    assert install.auto_sync() == ["hooks"] and install.hooks_installed()          # com conta: conecta sozinho
    assert (tmp_path / ".claude" / "settings.json.bak-claude-pet").exists()
    assert install.auto_sync() == []                                                # ja conectado: nao repete
    monkeypatch.setattr(account, "status", lambda: account.Account(installed=False))
    install.uninstall(); assert install.auto_sync() == []                           # sem Claude Code: nada a fazer

def test_session_updates_force_session_scope_and_never_bypass():
    from claude_pet.runner import session_label, session_updates
    sugg = [{"type": "addRules", "rules": [{"toolName": "Read", "ruleContent": "//tmp/**"}], "behavior": "allow", "destination": "localSettings"},
            {"type": "setMode", "mode": "bypassPermissions", "destination": "userSettings"},
            {"type": "setMode", "mode": "acceptEdits", "destination": "localSettings"}, {"type": "unknown"}]
    out = session_updates(sugg)
    assert [u["type"] for u in out] == ["addRules", "setMode"] and all(u["destination"] == "session" for u in out)
    assert not any(u.get("mode") == "bypassPermissions" for u in out)               # este botao nunca liga o «sem travas»
    assert "Read" in session_label(sugg) and "nesta sessão" in session_label(sugg) and session_label([]) == ""

def test_make_visible_flips_entrypoint_in_place(tmp_path):
    import json
    from claude_pet.sessions import make_visible
    d = tmp_path / "-proj"; d.mkdir(); f = d / "abc.jsonl"
    lines = [json.dumps({"type": "user", "entrypoint": "sdk-cli", "n": i}, separators=(",", ":")) for i in range(3)]
    f.write_text("\n".join(lines) + "\n"); size = f.stat().st_size
    assert make_visible("abc", str(tmp_path)) == 3
    assert f.stat().st_size == size and make_visible("abc", str(tmp_path)) == 0
    assert all(json.loads(l)["entrypoint"] == "cli" for l in f.read_text().splitlines())
    assert make_visible("../x", str(tmp_path)) == 0 and make_visible("", str(tmp_path)) == 0

def test_platform_pieces_are_well_formed(tmp_path, monkeypatch):
    import plistlib
    from claude_pet import system, term
    agent = plistlib.loads(system.launch_agent_plist())
    assert agent["Label"] == "com.claude-pet" and agent["RunAtLoad"] is True and agent["ProgramArguments"]
    files = system.app_bundle_files()
    assert plistlib.loads(files["Contents/Info.plist"])["LSUIElement"] is True and files["Contents/MacOS/claude-pet"].startswith(b"#!/bin/bash")
    ps = system.shortcut_script(tmp_path / "O'Brien" / "x.lnk")
    assert "CreateShortcut" in ps and "O''Brien" in ps                                   # aspas simples escapadas para o PowerShell
    m = term.mac_script(["claude", "--resume", "a b"], "/tmp/my dir")
    assert m[:2] == ["-e", 'tell application "Terminal"'] and "cd '/tmp/my dir' && claude --resume 'a b'" in " ".join(m)
    assert term.windows_command(r"C:\wt.exe", ["claude"], "C:/x") == [r"C:\wt.exe", "-d", "C:/x", "claude"]
    assert term.windows_command("cmd.exe", ["claude", "-r"])[:5] == ["cmd.exe", "/c", "start", "", "cmd"]

def test_hook_command_is_quoted_only_when_needed(monkeypatch):
    from claude_pet import install
    monkeypatch.setattr(install.sys, "executable", "/opt/my python/bin/python")
    assert install._cmd().startswith('"/opt/my python/bin/python" "')
    monkeypatch.setattr(install.sys, "executable", "/usr/bin/python3")
    assert install._cmd().startswith("/usr/bin/python3 ") and '"' not in install._cmd()

def test_install_hooks_works_without_dot_claude_folder(tmp_path, monkeypatch):
    from claude_pet import install
    monkeypatch.setattr(install, "SETTINGS", tmp_path / "novo" / ".claude" / "settings.json")
    install.install(); assert install.hooks_installed()
    install.uninstall(); assert not install.hooks_installed()

def test_make_visible_handles_spaced_format_and_flags_unknown_format(tmp_path):
    from claude_pet import sessions
    d = tmp_path / "-p"; d.mkdir()
    (d / "a.jsonl").write_text('{"entrypoint": "sdk-cli","n":1}\n'); assert sessions.make_visible("a", str(tmp_path)) == 1 and not sessions.broken
    assert b'"cli"' in (d / "a.jsonl").read_bytes() and sessions.check_recent(str(tmp_path)) == ""
    (d / "b.jsonl").write_text('{"entrypoint" :  "sdk-cli"}\n')                         # formato novo que nao conhecemos
    assert sessions.make_visible("b", str(tmp_path)) == 0 and sessions.broken
    assert "não reconhecem" in sessions.check_recent(str(tmp_path)) or "não reconhece" in sessions.check_recent(str(tmp_path))
    sessions.broken = False

def test_rtk_state_and_commands(tmp_path, monkeypatch):
    import json
    from claude_pet import rtk
    monkeypatch.setattr(rtk, "SETTINGS", tmp_path / "s.json")
    monkeypatch.setattr(rtk.shutil, "which", lambda n: None)
    assert rtk.state() == "ausente" and rtk.gain() == ""
    monkeypatch.setattr(rtk.shutil, "which", lambda n: "/usr/bin/rtk" if n == "rtk" else None)
    assert rtk.state() == "sem-hook"
    (tmp_path / "s.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"command": "rtk hook claude"}]}]}}))
    assert rtk.state() == "ativo"
    monkeypatch.setattr(rtk, "IS_WIN", False); monkeypatch.setattr(rtk.shutil, "which", lambda n: "/opt/homebrew/bin/brew" if n == "brew" else None)
    assert rtk.install_steps() == ["brew install rtk", "rtk init -g"]
    monkeypatch.setattr(rtk.shutil, "which", lambda n: None)
    assert rtk.install_steps()[0].startswith("curl -fsSL https://raw.githubusercontent.com/rtk-ai/rtk") and rtk.install_steps()[-1] == "rtk init -g"
    cmd = rtk.terminal_command(["a", "b"]); assert cmd[:2] == ["bash", "-lc"] and cmd[2].startswith("a && b;")

def test_rename_session_is_read_back_and_keeps_file_valid(tmp_path):
    import json
    from claude_pet import history
    f = tmp_path / "abc.jsonl"
    f.write_text(json.dumps({"type": "user", "cwd": "/x", "message": {"role": "user", "content": "primeira pergunta"}}) + "\n" + '{"type":"assistant"}', encoding="utf-8")   # sem \n final
    assert history.custom_title(f) == "" and history.rename_session(f, "  Meu   plano  ")
    assert history.custom_title(f) == "Meu plano"
    assert all(json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l)               # continua JSON Lines valido
    assert history.rename_session(f, "Outro"); assert history.custom_title(f) == "Outro"            # vale o ultimo
    assert not history.rename_session(f, "   ") and not history.rename_session(tmp_path / "nao.jsonl", "x")
