"""O pet nao pode gastar token por existir: ao abrir e navegar por todas as abas, so podem rodar subcomandos locais do claude."""
import subprocess, time
import pytest
from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QApplication

LOCAL_SUBCOMMANDS = {"plugin", "agents", "auth", "--version", "logs", "stop", "rm", "attach"}      # nenhum fala com o modelo
LLM_FLAGS = {"-p", "--print", "--bg", "--background", "--resume", "--input-format"}

@pytest.fixture
def spy(monkeypatch):
    calls = []
    real_start, real_run, real_popen = QProcess.start, subprocess.run, subprocess.Popen
    def start(self, program, args=None, *a, **k):
        calls.append([str(program)] + [str(x) for x in (args or [])]); return real_start(self, program, args or [], *a, **k)
    def run(cmd, *a, **k):
        if isinstance(cmd, (list, tuple)): calls.append([str(x) for x in cmd])
        return real_run(cmd, *a, **k)
    def popen(cmd, *a, **k):
        if isinstance(cmd, (list, tuple)): calls.append([str(x) for x in cmd])
        return real_popen(cmd, *a, **k)
    monkeypatch.setattr(QProcess, "start", start); monkeypatch.setattr(subprocess, "run", run); monkeypatch.setattr(subprocess, "Popen", popen)
    return calls

def test_opening_and_browsing_never_calls_the_model(spy, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg")); monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data")); monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    app = QApplication.instance() or QApplication([])
    from claude_pet.pet import Pet
    pet = Pet(cwd=str(tmp_path)); pet.show()
    pet.chat.show(); pet.chat.toggle_history()
    for mode in ("tasks", "recent", "projects", "memory", "plugins", "economy"):
        pet.chat.history.set_mode(mode)
        for _ in range(12): app.processEvents(); time.sleep(0.02)
    time.sleep(0.6); [app.processEvents() for _ in range(10)]
    claude_calls = [c for c in spy if c and c[0].rsplit("/", 1)[-1] == "claude"]
    assert pet.runner._proc is None and not pet.runner.busy                                  # nenhum chat foi aberto sozinho
    for c in claude_calls:
        if c[1:3] == ["-p", "/usage"]:                        # unica excecao: o /usage e um comando local do Claude (num_turns 0, custo 0), nao chama o modelo
            assert "--no-session-persistence" in c and "--output-format" in c
            continue
        assert c[1] in LOCAL_SUBCOMMANDS, f"chamada inesperada: {c}"
        assert not (LLM_FLAGS & set(c)), f"chamada ao modelo sem o usuario pedir: {c}"
    pet.chat.runner.stop(); pet.tasks.shutdown()

def test_helper_calls_are_lean():
    from claude_pet import llm
    assert "--setting-sources" in llm.LEAN and "--strict-mcp-config" in llm.LEAN and "--disable-slash-commands" in llm.LEAN
    assert "--tools" in llm.BASE and "--no-session-persistence" in llm.BASE

def test_parse_and_ledger(tmp_path, monkeypatch):
    from claude_pet import llm
    monkeypatch.setattr(llm, "LEDGER", tmp_path / "led.json")
    text, usage, cost = llm.parse('{"result":" feat: x ","usage":{"input_tokens":2,"cache_creation_input_tokens":300,"cache_read_input_tokens":3000,"output_tokens":9},"total_cost_usd":0.0001}')
    assert text == "feat: x" and cost == 0.0001
    llm.record("teste", usage, cost); llm.record("teste", usage, cost)
    t = llm.totals(); assert t["calls"] == 2 and t["tokens"] == 2 * 3311
    assert llm.parse("lixo") == ("", {}, 0.0) and llm.parse('{"is_error":true}')[0] == ""
