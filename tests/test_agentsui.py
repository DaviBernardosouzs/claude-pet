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
