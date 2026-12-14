import pytest
from PySide6.QtWidgets import QApplication
from claude_pet import planner

OK = '''Aqui está o plano:
{"tasks":[{"title":"Criar rota de login","prompt":"Crie a rota /auth/google","after":[],"simple":false},
 {"title":"Escrever testes","prompt":"Teste a rota","after":[1],"simple":false},
 {"title":"Atualizar README","prompt":"Documente o login","after":[1,2,9,"x"],"simple":true}]}'''

def test_parse_validates_dependencies_and_ignores_prose():
    plan = planner.parse(OK)
    assert [p["title"] for p in plan] == ["Criar rota de login", "Escrever testes", "Atualizar README"]
    assert plan[1]["after"] == [0] and plan[2]["after"] == [0, 1] and plan[2]["simple"] is True        # 9 e "x" descartados; so aponta para tras
    plan = planner.parse('{"tasks":[{"prompt":"a","after":[2]},{"prompt":"b","after":[1]}]}'); assert plan[0]["after"] == []      # dependencia para frente (ciclo) vira nenhuma
    for bad in ("", "sem json", '{"tasks":[]}', '{"tasks":[{"title":"x"}]}'):
        with pytest.raises(ValueError): planner.parse(bad)
    assert len(planner.parse('{"tasks":[' + ",".join('{"prompt":"p%d"}' % i for i in range(20)) + ']}')) == planner.MAX_TASKS

def test_run_chains_only_chosen_tasks(tmp_path, monkeypatch):
    for k, v in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data")): monkeypatch.setenv(k, str(tmp_path / v))
    QApplication.instance() or QApplication([])
    import claude_pet.tasks as tk
    monkeypatch.setattr(tk, "DATA", tmp_path / "data")
    from claude_pet.settings import Settings
    m = tk.TaskManager(Settings()); launched = []; monkeypatch.setattr(m, "_launch", lambda t: (launched.append(t.title), setattr(t, "status", "running")))
    plan = planner.parse(OK); ts = planner.run(plan, str(tmp_path), m, chosen=[0, 2])
    assert [t.title for t in ts] == ["Criar rota de login", "Atualizar README"] and ts[1].deps == [ts[0].id] and ts[1].model == "haiku" and launched == ["Criar rota de login"]
    assert len(planner.run(plan, str(tmp_path), m)) == 3

def test_dialog_uses_one_cheap_call_and_lists_tasks(tmp_path, monkeypatch):
    for k, v in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data")): monkeypatch.setenv(k, str(tmp_path / v))
    QApplication.instance() or QApplication([])
    import claude_pet.tasks as tk
    from claude_pet import planui
    from claude_pet.settings import Settings
    calls = []; monkeypatch.setattr(planui.llm, "quick", lambda owner, kind, prompt, cb, model="haiku": (calls.append((kind, model, prompt)), cb(OK)))
    d = planui.PlanDialog(None, str(tmp_path), tk.TaskManager(Settings())); d.goal.setPlainText("Adicionar login com Google"); d.generate()
    assert len(calls) == 1 and calls[0][0] == "planejador" and "Adicionar login com Google" in calls[0][2]
    assert d.list.count() == 3 and d.chosen() == [0, 1, 2] and "depois de 1" in d.list.item(1).text()
