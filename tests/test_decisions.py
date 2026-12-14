import os
from PySide6.QtWidgets import QApplication

def _env(tmp_path, monkeypatch):
    for k, v in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")): monkeypatch.setenv(k, str(tmp_path / v))
    QApplication.instance() or QApplication([])

def test_decisions_inherit_dedupe_cap_and_block(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    from claude_pet import decisions
    proj = str(tmp_path / "proj"); sub = str(tmp_path / "proj" / "api"); os.makedirs(sub)
    assert decisions.block(proj) == "" and not decisions.add(proj, "  ")
    assert decisions.add(proj, "Usamos Postgres 17"); assert decisions.add(proj, "usamos postgres 17")        # igual (sem diferenciar maiusculas): nao duplica
    assert decisions.add(proj, "Nada de classes: so funcoes")
    assert [x["text"] for x in decisions.items(sub)] == ["usamos postgres 17", "Nada de classes: so funcoes"]  # subpasta herda do projeto
    b = decisions.block(sub); assert b.startswith("Decisões já tomadas") and b.index("Nada de classes") < b.index("postgres")      # mais recente primeiro
    for i in range(40): decisions.add(proj, f"decisao numero {i} " + "x" * 80)
    assert len(decisions.items(proj)) == decisions.MAX_ITEMS and len(decisions.block(proj)) <= decisions.MAX_CHARS + 10
    decisions.remove(proj, 0); assert len(decisions.items(proj)) == decisions.MAX_ITEMS - 1

def test_chat_saves_decision_instead_of_sending_and_injects_into_prompt(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    from claude_pet import decisions
    from claude_pet.pet import Pet
    pet = Pet(cwd=str(tmp_path)); chat = pet.chat; sent = []
    monkeypatch.setattr(chat, "_send_text", lambda *a, **k: sent.append(a))
    chat.input.setPlainText("# Usamos Postgres 17 em produção"); chat._send()
    assert not sent and decisions.items(str(tmp_path))[0]["text"].startswith("Usamos Postgres") and "Postgres 17" in chat.runner.prompt
    chat.input.setPlainText("/decidir sempre responder em português"); chat._send(); assert len(decisions.items(str(tmp_path))) == 2 and not sent
    chat.input.setPlainText("# Título\nCorpo do markdown que é um pedido"); chat._send(); assert sent                            # varias linhas = pedido normal
    pet.settings.use_decisions = False; chat._apply_to_runner(); assert "Postgres" not in chat.runner.prompt                    # desligavel

def test_decisions_dialog_add_and_delete(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    from claude_pet import decisions
    from claude_pet.decisionsui import DecisionsDialog
    d = DecisionsDialog(None, str(tmp_path)); d.inp.setText("Testes com pytest"); d._add()
    assert decisions.items(str(tmp_path))[0]["text"] == "Testes com pytest"
    decisions.remove(str(tmp_path), 0); d.refresh(); assert decisions.items(str(tmp_path)) == []
