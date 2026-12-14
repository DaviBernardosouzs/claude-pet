import os
from PySide6.QtWidgets import QApplication

def _env(tmp_path, monkeypatch):
    for k, v in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")): monkeypatch.setenv(k, str(tmp_path / v))
    QApplication.instance() or QApplication([])

def test_recipe_creates_chained_tasks_and_failure_cancels_the_rest(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    import importlib, claude_pet.recipes as recipes, claude_pet.tasks as tk
    importlib.reload(recipes); importlib.reload(tk)
    from claude_pet.settings import Settings
    m = tk.TaskManager(Settings()); launched = []; monkeypatch.setattr(m, "_launch", lambda t: (launched.append(t.id), setattr(t, "status", "running")))
    r = recipes.get("Investigar um erro"); assert r and recipes.needs_text(r) and len(recipes.load()) >= 3          # exemplos criados na primeira vez
    ts = recipes.run(r, str(tmp_path), m, "o login devolve 500")
    assert len(ts) == 2 and "o login devolve 500" in ts[0].prompt and ts[1].deps == [ts[0].id] and launched == [ts[0].id]
    ts[0].status = "failed"; m._pump(); assert ts[1].status == "canceled" and ts[1].id not in launched               # falhou: o proximo nao roda
    ts2 = recipes.run(recipes.get("Preparar para commit"), str(tmp_path), m); ts2[0].status = "done"; m._pump(); assert launched[-1] == ts2[1].id

def test_recipe_dialog_and_slash_entry(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    import importlib, claude_pet.recipes as recipes, claude_pet.slash as slash
    importlib.reload(recipes); importlib.reload(slash)
    from claude_pet.recipeui import RecipeDialog
    d = RecipeDialog(None); d.name.setText("Minha receita"); d.steps.setPlainText("Passo um\ncontinua\n\nPasso dois"); d._save()
    assert recipes.get("Minha receita")["steps"] == ["Passo um continua", "Passo dois"]
    assert ("recipe", "Minha receita", "", "2 passos em sequência") in slash.entries()
    d2 = RecipeDialog(None, recipes.get("Minha receita")); d2.name.setText("Renomeada"); d2._save()
    assert recipes.get("Minha receita") is None and recipes.get("Renomeada")
    from claude_pet.chatwidgets import Composer
    c = Composer(); got = []; c.recipe_picked.connect(got.append); c.show(); c.setPlainText("/renomeada")
    c._pick(); assert got == ["Renomeada"] and c.toPlainText() == ""
