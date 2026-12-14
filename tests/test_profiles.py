import os
from PySide6.QtWidgets import QApplication

def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg")); monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data")); monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    QApplication.instance() or QApplication([])

def test_profile_lookup_inherit_and_nearest_parent(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    from claude_pet import profiles
    from claude_pet.settings import Settings
    st = Settings(model="opus", perm_mode="manual"); st.save = lambda: None
    proj = tmp_path / "proj"; sub = proj / "api" / "deep"; sub.mkdir(parents=True)
    assert profiles.get(str(proj)) == {} and profiles.get_pref(st, str(proj), "model") == "opus"            # sem perfil: herda do geral
    profiles.put(str(proj), {"model": "haiku", "prompt": "Fale em português.", "mcp_off": ["context7"], "chrome": None})
    assert profiles.get_pref(st, str(sub), "model") == "haiku" and profiles.get_pref(st, str(sub), "perm_mode") == "manual"      # subpasta usa o perfil; o que falta herda
    assert profiles.prompt_of(str(sub)) == "Fale em português." and profiles.get_pref(st, str(proj), "mcp_off") == ["context7"]
    assert profiles.get_pref(st, str(tmp_path / "outro"), "model") == "opus"
    assert profiles.set_pref(st, str(proj), "model", "sonnet") is True and profiles.get(str(proj))["model"] == "sonnet"        # chave do perfil: grava nele
    assert profiles.set_pref(st, str(proj), "perm_mode", "plan") is False and st.perm_mode == "plan"                            # chave herdada: grava no geral
    profiles.remove(str(sub)); assert profiles.get(str(proj)) == {}

def test_chat_applies_profile_when_project_changes(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    from claude_pet import profiles
    from claude_pet.pet import Pet
    proj = tmp_path / "proj"; proj.mkdir(); profiles.put(str(proj), {"model": "haiku", "perm_mode": "plan", "prompt": "Seja breve."})
    pet = Pet(cwd=str(tmp_path)); chat = pet.chat; r = chat.runner
    assert r.model == "" and r.prompt == ""
    r.cwd = str(proj); chat._label()
    assert r.model == "haiku" and r.mode == "plan" and r.prompt == "Seja breve." and "haiku" in chat.model_b.text().lower()
    chat._set_model("sonnet"); assert profiles.get(str(proj))["model"] == "sonnet" and chat.settings.model == ""        # o chip editou o perfil
    r.cwd = str(tmp_path); chat._label(); assert r.model == "" and r.prompt == "" and r.mode == chat.settings.perm_mode

def test_runner_sends_profile_prompt_flag(monkeypatch):
    QApplication.instance() or QApplication([])
    from PySide6.QtCore import QProcess
    from claude_pet.runner import ClaudeRunner
    seen = []
    monkeypatch.setattr(QProcess, "start", lambda self, prog, args=None: seen.append(list(args or [])))
    monkeypatch.setattr(ClaudeRunner, "_write", lambda self, o: None)
    r = ClaudeRunner("/tmp"); r.prompt = "Seja breve."; r._spawn()
    a = seen[-1]; assert a[a.index("--append-system-prompt") + 1] == "Seja breve."
    r2 = ClaudeRunner("/tmp"); r2._spawn(); assert "--append-system-prompt" not in seen[-1]

def test_profile_dialog_builds_only_overridden_keys(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    from claude_pet import profiles
    from claude_pet.profileui import ProfileDialog, INHERIT
    models = [("", "Padrão"), ("haiku", "Haiku")]; modes = [("", "Padrão", ""), ("plan", "Só planejar", ""), ("bypassPermissions", "Sem travas", "")]
    d = ProfileDialog(None, str(tmp_path / "p"), models, modes, ["context7", "figma"])
    assert d.values() == {} and d.mode.findData("bypassPermissions") == -1                                  # tudo herdado; sem travas nunca entra
    d.model.setCurrentIndex(d.model.findData("haiku")); d.custom_mcp.setChecked(True); d.mcps.item(1).setCheckState(__import__("PySide6.QtCore", fromlist=["Qt"]).Qt.CheckState.Unchecked)
    d.prompt.setPlainText("  oi  ")
    assert d.values() == {"model": "haiku", "mcp_off": ["figma"], "prompt": "oi"}
    d._save(); assert profiles.get(str(tmp_path / "p"))["model"] == "haiku"
    d2 = ProfileDialog(None, str(tmp_path / "p"), models, modes, ["context7", "figma"]); assert d2.model.currentData() == "haiku" and d2.rm.isHidden() is False

def test_result_popup_offers_actions_for_finished_task(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    from claude_pet.pet import Pet
    from claude_pet.tasks import Task
    pet = Pet(cwd=str(tmp_path)); pet.settings.notify = True
    t = Task(id="p1", title="Atualizar a documentação", prompt="p", cwd=str(tmp_path), project="proj", status="done",
             changes=[{"path": "README.md", "status": "M", "add": 5, "del": 1, "sensitive": False}, {"path": ".env", "status": "M", "add": 1, "del": 0, "sensitive": True}])
    got = {}
    monkeypatch.setattr(pet.tasks, "request_commit", lambda x: got.setdefault("commit", x)); monkeypatch.setattr(pet.tasks, "dismiss", lambda x: got.setdefault("dismiss", x))
    monkeypatch.setattr(pet.chat, "open_task", lambda x: got.setdefault("open", x)); pet.chat.hide()
    pet._task_done(t)
    assert pet.popup.isVisible() and "2 arquivos" in pet.popup.sub.text() and "sensível" in pet.popup.warn.text() and pet.popup.b_ok.text() == "Commitar"
    pet.popup.b_ok.click(); assert got["commit"] is t and not pet.popup.isVisible()
    pet._task_done(t); pet.popup.b_no.click(); assert got["dismiss"] is t
    pet._task_done(t); pet.popup.b_view.click(); assert got["open"] is t

def test_clipboard_error_detection_and_popup(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    from claude_pet.clipwatch import looks_like_error
    assert looks_like_error('Traceback (most recent call last):\n  File "a.py", line 3, in <module>\nValueError: x')
    assert looks_like_error("npm ERR! code ELIFECYCLE\nnpm ERR! errno 1") and looks_like_error("TypeError: Cannot read properties of undefined (reading 'x')")
    assert not looks_like_error("https://example.com/erro") and not looks_like_error("lista de compras: pão, leite e ovos") and not looks_like_error("Error")
    from PySide6.QtWidgets import QApplication
    from claude_pet.pet import Pet
    pet = Pet(cwd=str(tmp_path)); pet.chat.hide()
    cb = QApplication.clipboard(); cb.setText("Traceback (most recent call last):\n  File \"a.py\", line 3\nValueError: ruim")
    QApplication.processEvents(); assert not pet.clip_popup.isVisible()                          # desligado por padrao: nao le nada
    pet.settings.clip_watch = True; cb.setText("Traceback (most recent call last):\n  File \"b.py\", line 9\nKeyError: 'k'"); QApplication.processEvents()
    pet._clip_changed(); assert pet.clip_popup.isVisible() and "linhas" in pet.clip_popup.sub.text()
    pet.clip_popup.ask.emit(); assert pet.chat.att and pet.chat.att["kind"] == "texto" and pet.chat.input.toPlainText().startswith("Explique este erro")

def test_repeat_detector_offers_on_third_similar_request(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    import importlib, claude_pet.repeat as repeat
    importlib.reload(repeat)
    a = "Rode os testes e corrija o que falhar no módulo de pagamentos"
    assert repeat.record(a) == 1 and repeat.record(a.replace("corrija", "conserte")) == 2 and repeat.record(a + "!") == 3
    assert repeat.record("ok") == 0 and repeat.record("Escreva um poema sobre o mar e o vento do sul da ilha") == 1          # curto ou diferente nao conta
    assert repeat.suggest_name(a) == "Rode os testes e corrija"
