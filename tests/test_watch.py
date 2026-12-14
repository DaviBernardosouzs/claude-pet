from claude_pet import watch

P = lambda name, args="": {"name": name, "args": args or name}

def test_classify_code_vs_desktop_vs_noise():
    assert watch.classify([P("claude", "/home/u/.local/bin/claude")]) == {"code": True, "desktop": False}
    assert watch.classify([P("claude", "claude --resume abc")])["code"] is True
    for noise in ("claude -p diga oi --model haiku", "claude --print --input-format stream-json", "claude --bg --name x tarefa", "claude agents --json", "claude mcp list", "claude auth status --json", "claude --version"):
        assert watch.classify([P("claude", noise)]) == {"code": False, "desktop": False}, noise              # chamadas de fundo nao abrem o pet
    assert watch.classify([P("Claude", "/Applications/Claude.app/Contents/MacOS/Claude")]) == {"code": False, "desktop": True}
    assert watch.classify([P("claude.exe", r"C:\Users\u\AppData\Local\AnthropicClaude\app-1.0\claude.exe")]) == {"code": False, "desktop": True}
    assert watch.classify([P("claude.exe", r"C:\Users\u\.local\bin\claude.exe")]) == {"code": True, "desktop": False}      # mesmo nome no Windows, outro caminho
    assert watch.classify([P("node", "node /usr/lib/node_modules/@anthropic-ai/claude-code/cli.js")])["code"] is True
    assert watch.classify([P("claude-desktop", "claude-desktop --no-sandbox")])["desktop"] is True
    assert watch.classify([P("vim", "vim notas-claude.txt")]) == {"code": False, "desktop": False} and watch.classify([]) == {"code": False, "desktop": False}

def test_launch_only_on_closed_to_open_transition():
    launched = []; state = {"snap": []}
    snap = lambda: state["snap"]; run = [False]; launch = lambda: (launched.append(1), run.__setitem__(0, True))
    prev = watch.classify([P("claude", "claude")])                                  # ja estava aberto: vigia comeca sem disparar
    prev = watch.step(prev, snap=lambda: [P("claude", "claude")], running=lambda: run[0], launch=launch); assert launched == []
    prev = watch.step(prev, snap=lambda: [], running=lambda: run[0], launch=launch); assert launched == []             # fechou
    run[0] = False
    prev = watch.step(prev, snap=lambda: [P("claude", "claude")], running=lambda: run[0], launch=launch); assert launched == [1]   # abriu: dispara
    run[0] = False                                                                  # voce fecha o pet com o Claude ainda aberto...
    prev = watch.step(prev, snap=lambda: [P("claude", "claude")], running=lambda: run[0], launch=launch); assert launched == [1]  # ...e ele NAO volta sozinho
    prev = watch.step({"code": False, "desktop": False}, snap=lambda: [P("Claude", "/Applications/Claude.app/Contents/MacOS/Claude")], running=lambda: True, launch=launch); assert launched == [1]   # pet ja rodando
    watch.step({"code": False, "desktop": False}, snap=lambda: [P("Claude", "/Applications/Claude.app/Contents/MacOS/Claude")], running=lambda: False, launch=launch, want={"code": True, "desktop": False}); assert launched == [1]  # desktop desligado nas preferencias

def test_single_watcher_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert watch.lock() is True and watch.lock() is True                          # o mesmo processo pode retomar
    import os
    (tmp_path / "claude-pet" / "watch.pid").write_text(str(os.getppid()))        # o processo pai esta vivo e nao e este
    assert watch.lock() is False
    (tmp_path / "claude-pet" / "watch.pid").write_text("999999999"); assert watch.lock() is True        # pid morto: assume

def test_autostart_runs_watcher_in_with_claude_mode(tmp_path, monkeypatch):
    import plistlib
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    from claude_pet import system
    from claude_pet.settings import Settings
    s = Settings(launch_mode="with-claude"); s.save()
    assert system.autostart_args()[-1] == "watch" and plistlib.loads(system.launch_agent_plist())["ProgramArguments"][-1] == "watch"
    s.launch_mode = "login"; s.save()
    assert system.autostart_args()[-1] != "watch" and "watch" not in plistlib.loads(system.launch_agent_plist())["ProgramArguments"]

def test_hook_launches_pet_once_for_interactive_sessions_only(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg")); monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    from claude_pet import hook
    spawned = []; monkeypatch.setattr(subprocess, "Popen", lambda cmd, **k: spawned.append((cmd, k.get("env", {}).get("CLAUDE_PET_BY_WATCHER"))))
    monkeypatch.setattr(hook, "connect", lambda t: (_ for _ in ()).throw(OSError("pet fechado"))); monkeypatch.setattr(hook, "parent_is_background", lambda: False)
    hook.maybe_launch_pet(); assert len(spawned) == 1 and spawned[0][0][-2:] == ["-m", "claude_pet"] and spawned[0][1] == "1"
    hook.maybe_launch_pet(); assert len(spawned) == 1                                                     # carimbo: nao abre de novo em 25 s
    (tmp_path / "cache" / "claude-pet" / "launched").unlink(); monkeypatch.setattr(hook, "parent_is_background", lambda: True)
    hook.maybe_launch_pet(); assert len(spawned) == 1                                                     # claude -p / agente: nao abre
    monkeypatch.setattr(hook, "parent_is_background", lambda: False); (tmp_path / "cfg" / "claude-pet").mkdir(parents=True); (tmp_path / "cfg" / "claude-pet" / "settings.json").write_text('{"open_with_claude": false}')
    hook.maybe_launch_pet(); assert len(spawned) == 1                                                     # desligado nas preferencias
