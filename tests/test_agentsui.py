import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

def test_edit_schedule_updates_same_item(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg")); monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    QApplication.instance() or QApplication([])
    import importlib, claude_pet.schedules as sch, claude_pet.tasks as tk
    importlib.reload(sch); importlib.reload(tk)
    from claude_pet import agentsui
    importlib.reload(agentsui)
    from claude_pet.settings import Settings
    panel = agentsui.AgentsPanel(tk.TaskManager(Settings()), lambda: str(tmp_path))
    s = panel.sched.add(name="Resumo", prompt="resuma o dia", cwd=str(tmp_path), project="p", kind="daily", time="08:00", where="pet", model="")
    panel.edit_schedule(s)
    assert panel.editing is s and panel.f_prompt.toPlainText() == "resuma o dia" and panel.f_time.text() == "08:00" and panel.f_go.text() == "Salvar alterações"
    panel.f_time.setText("09:30"); panel.f_name.setText("Resumo da manhã"); panel.submit_form()
    assert len(panel.sched.items) == 1 and panel.sched.items[0].id == s.id and s.time == "09:30" and s.name == "Resumo da manhã"
    assert panel.editing is None and panel.f_go.text() != "Salvar alterações"
    panel.edit_schedule(s); panel.f_time.setText("25:99"); panel.submit_form()
    assert s.time == "09:30" and panel.f_err.isVisible() is not None and panel.editing is s           # hora invalida nao salva

def test_paste_image_becomes_attachment_with_thumbnail(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg")); monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data")); monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    QApplication.instance() or QApplication([])
    import importlib, claude_pet.quick as quick
    importlib.reload(quick)
    from PySide6.QtCore import QMimeData
    from PySide6.QtGui import QColor, QImage
    from claude_pet.pet import Pet
    pet = Pet(cwd=str(tmp_path)); chat = pet.chat
    img = QImage(80, 40, QImage.Format.Format_RGB32); img.fill(QColor("#d97757"))
    m = QMimeData(); m.setImageData(img)
    chat.input.insertFromMimeData(m)
    assert chat.att and chat.att["kind"] == "imagem" and "80×40" in chat.att["sub"] and not chat.att_thumb.pixmap().isNull()
    chat.input.insertFromMimeData(QMimeData()); t = QMimeData(); t.setText("ola"); chat.input.insertFromMimeData(t)
    assert chat.input.toPlainText() == "ola"                                                      # texto colado continua indo para a caixa

def test_slash_menu_picks_saved_prompt_and_skill(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    QApplication.instance() or QApplication([])
    import importlib, claude_pet.tasks as tk, claude_pet.slash as slash
    importlib.reload(tk); importlib.reload(slash)
    (tmp_path / "skills" / "revisar-pr").mkdir(parents=True); (tmp_path / "skills" / "revisar-pr" / "SKILL.md").write_text("---\nname: revisar-pr\ndescription: Revisa um pull request\n---\n", encoding="utf-8")
    monkeypatch.setattr(slash, "SKILLS", tmp_path / "skills")
    assert slash.save_prompt("Resumo rápido", "Resuma o diff em 3 linhas") and not slash.save_prompt(" ", "x")
    names = [e[1] for e in slash.entries()]; assert "Resumo rápido" in names and "revisar-pr" in names
    assert [e[1] for e in slash.match("/revisar-", slash.entries())] == ["revisar-pr"] and slash.match("/zzzz", slash.entries()) == []
    from claude_pet.chatwidgets import Composer
    c = Composer(); c.show(); c.setPlainText("/resumo")
    assert c.pop.isVisible() and c.pop.count() >= 2
    c.pop.setCurrentRow([e[1] for e in c._all].index("Resumo rápido")); c._pick(); assert c.toPlainText() == "Resuma o diff em 3 linhas" and not c.pop.isVisible()
    c.setPlainText("/revisar-"); c._pick(); assert c.toPlainText() == "/revisar-pr "
    c.setPlainText("oi /nao e comando"); assert not c.pop.isVisible()

def test_region_picker_crops_in_real_pixels(tmp_path):
    QApplication.instance() or QApplication([])
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtTest import QTest
    from claude_pet.regionui import RegionPicker
    shot = QImage(400, 200, QImage.Format.Format_RGB32); shot.fill(QColor("#336699"))        # tela com escala 2x: 200x100 logicos
    pk = RegionPicker(shot); pk.resize(200, 100); pk.show(); got = []; gone = []
    pk.picked.connect(got.append); pk.cancelled.connect(lambda: gone.append(1))
    QTest.mousePress(pk, Qt.MouseButton.LeftButton, pos=QPoint(20, 10)); QTest.mouseMove(pk, QPoint(120, 60))
    QTest.mouseRelease(pk, Qt.MouseButton.LeftButton, pos=QPoint(120, 60))
    assert len(got) == 1 and (got[0].width(), got[0].height()) == (200, 100) and not gone               # 100x50 logicos = 200x100 pixels
    pk2 = RegionPicker(shot); pk2.resize(200, 100); pk2.show(); pk2.picked.connect(got.append); pk2.cancelled.connect(lambda: gone.append(1))
    QTest.mouseClick(pk2, Qt.MouseButton.LeftButton, pos=QPoint(50, 50))                                   # clique sem arrastar = cancela
    assert len(got) == 1 and gone == [1]

def test_form_chains_task_with_priority_and_retries(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg")); monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    QApplication.instance() or QApplication([])
    import importlib, claude_pet.schedules as sch, claude_pet.tasks as tk
    importlib.reload(sch); importlib.reload(tk)
    from claude_pet import agentsui
    importlib.reload(agentsui)
    from claude_pet.settings import Settings
    mgr = tk.TaskManager(Settings()); monkeypatch.setattr(mgr, "_launch", lambda t: setattr(t, "status", "running"))
    panel = agentsui.AgentsPanel(mgr, lambda: str(tmp_path))
    first = mgr.add("primeira", str(tmp_path))
    panel.toggle_form(); assert panel.f_after.count() == 2                                      # lista a tarefa em andamento
    panel.f_after.setCurrentIndex(1); panel.f_prio.setChecked(True); panel.f_retry.setCurrentIndex(2)
    panel.f_prompt.setPlainText("segunda"); panel.submit_form()
    second = mgr.tasks[-1]
    assert second.prompt == "segunda" and second.deps == [first.id] and second.priority == 1 and second.max_retries == 2 and second.status == "queued"
