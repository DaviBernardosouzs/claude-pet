import sys, time
import pytest
from PySide6.QtWidgets import QApplication
from claude_pet import shellrun

def test_block_formats_output_exit_code_and_clips():
    assert shellrun.block("echo oi", "oi\n", 0) == "```\n$ echo oi\noi\n```"
    assert "(saiu com código 2)" in shellrun.block("false", "", 2) and "(sem saída)" in shellrun.block("true", "", 0)
    assert "passou de 2 minutos" in shellrun.block("sleep 999", "", -1, True)
    big = "x" * (shellrun.MAX_OUT * 2); c = shellrun.clip(big); assert len(c) < len(big) and "cortados" in c

@pytest.mark.skipif(sys.platform.startswith("win"), reason="usa sh")
def test_bang_command_runs_in_project_dir_and_attaches_output(tmp_path, monkeypatch):
    for k, v in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")): monkeypatch.setenv(k, str(tmp_path / v))
    app = QApplication.instance() or QApplication([])
    from claude_pet.pet import Pet
    (tmp_path / "marcador.txt").write_text("achou\n")
    pet = Pet(cwd=str(tmp_path)); chat = pet.chat; sent = []; monkeypatch.setattr(chat.runner, "ask", lambda p: sent.append(p))
    chat.input.setPlainText("!ls && cat marcador.txt && exit 3"); chat._send()
    t = time.time()
    while chat._shell is not None and time.time() - t < 10: app.processEvents(); time.sleep(0.02)
    assert not sent                                                                     # nada foi para o modelo: so rodou o comando
    txt = str(chat.messages[-1]["parts"][0][1]); assert "$ ls" in txt and "marcador.txt" in txt and "achou" in txt and "código 3" in txt
    assert chat.att and chat.att["kind"] == "texto" and "código 3" in chat.att["sub"] and chat.input.toPlainText().startswith("Explique este erro")
