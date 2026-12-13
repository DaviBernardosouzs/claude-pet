import json, os, subprocess, sys
import pytest
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="controle do PC so existe no Linux")
from claude_pet.computer import server, uinput, screen

def test_parse_combo_orders_modifiers_first_and_rejects_unknown():
    assert uinput.parse_combo("ctrl+shift+t") == [29, 42, 20] and uinput.parse_combo("T+ctrl") == [29, 20]
    assert uinput.parse_combo("Return") == [28] and uinput.parse_combo("super+Up") == [125, 103]
    for bad in ("", "ctrl+foo", "+"):
        with pytest.raises(ValueError): uinput.parse_combo(bad)

def test_screen_scaling_roundtrip():
    sc = screen.scale_for(1920, 1200); assert sc == pytest.approx(1280 / 1920)
    x, y = screen.to_physical(640, 400, sc); assert (round(x), round(y)) == (960, 600)
    assert screen.scale_for(800, 600) == 1.0                                       # nunca amplia

@pytest.fixture
def mcp(tmp_path):
    """Sobe o servidor de verdade (processo separado) com entrada e tela falsas: registra as acoes em vez de mexer no seu PC."""
    from PySide6.QtGui import QImage, QColor
    img = QImage(1600, 1000, QImage.Format.Format_RGB32); img.fill(QColor("#336699")); shot = tmp_path / "tela.png"; img.save(str(shot))
    log = tmp_path / "acoes.log"
    def start(confirm="allow"):
        env = dict(os.environ, CLAUDE_PET_FAKE_INPUT=str(log), CLAUDE_PET_FAKE_SCREEN=str(shot), CLAUDE_PET_COMPUTER_CONFIRM=confirm, QT_QPA_PLATFORM="offscreen")
        p = subprocess.Popen([sys.executable, "-m", "claude_pet.computer.server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
        def rpc(method, params=None, id_=1):
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": id_, "method": method, "params": params or {}}) + "\n"); p.stdin.flush()
            return json.loads(p.stdout.readline())
        return p, rpc, log
    return start

def test_handshake_and_tool_list(mcp):
    p, rpc, _ = mcp()
    r = rpc("initialize", {"protocolVersion": "2024-11-05"}); assert r["result"]["serverInfo"]["name"] == "pet-computer"
    names = [t["name"] for t in rpc("tools/list", id_=2)["result"]["tools"]]
    assert {"computer_screenshot", "computer_click", "computer_key", "computer_type"} <= set(names); p.kill()

def test_screenshot_returns_image_and_click_maps_coordinates(mcp):
    p, rpc, log = mcp()
    shot = rpc("tools/call", {"name": "computer_screenshot", "arguments": {}})["result"]
    assert shot["content"][0]["type"] == "image" and "1280x800" in shot["content"][1]["text"]      # 1600x1000 reduzido
    r = rpc("tools/call", {"name": "computer_click", "arguments": {"x": 640, "y": 400}}, id_=3)["result"]
    assert not r["isError"]
    lines = log.read_text().splitlines()
    assert lines[0] == "move 0.5000 0.5000" and "button left down" in lines and "button left up" in lines   # (640,400) da imagem = centro da tela
    p.kill()

def test_denied_action_does_nothing(mcp):
    p, rpc, log = mcp(confirm="deny")
    rpc("tools/call", {"name": "computer_screenshot", "arguments": {}})
    r = rpc("tools/call", {"name": "computer_click", "arguments": {"x": 10, "y": 10}}, id_=3)["result"]
    assert r["isError"] and "NAO realizada" in r["content"][0]["text"] and not log.exists()
    r = rpc("tools/call", {"name": "computer_key", "arguments": {"keys": "enter"}}, id_=4)["result"]; assert r["isError"] and not log.exists()
    p.kill()

def test_out_of_bounds_and_bad_key_are_errors_not_actions(mcp):
    p, rpc, log = mcp()
    rpc("tools/call", {"name": "computer_screenshot", "arguments": {}})
    r = rpc("tools/call", {"name": "computer_click", "arguments": {"x": 5000, "y": 5}}, id_=3)["result"]; assert r["isError"] and "fora da tela" in r["content"][0]["text"]
    r = rpc("tools/call", {"name": "computer_key", "arguments": {"keys": "ctrl+nada"}}, id_=4)["result"]; assert r["isError"]
    assert not log.exists(); p.kill()

def test_unknown_tool_and_no_pet_means_no_action(mcp, tmp_path):
    p, rpc, log = mcp()
    assert rpc("tools/call", {"name": "rm_rf", "arguments": {}}, id_=5)["result"]["isError"]; p.kill()
    env = dict(os.environ, CLAUDE_PET_FAKE_INPUT=str(log), XDG_RUNTIME_DIR=str(tmp_path), QT_QPA_PLATFORM="offscreen", CLAUDE_PET_FAKE_SCREEN=str(tmp_path / "x.png"))
    env.pop("CLAUDE_PET_COMPUTER_CONFIRM", None)
    from PySide6.QtGui import QImage, QColor
    im = QImage(100, 100, QImage.Format.Format_RGB32); im.fill(QColor("white")); im.save(str(tmp_path / "x.png"))
    q = subprocess.Popen([sys.executable, "-m", "claude_pet.computer.server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
    def rpc2(m, params=None, i=1):
        q.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": params or {}}) + "\n"); q.stdin.flush(); return json.loads(q.stdout.readline())
    rpc2("tools/call", {"name": "computer_screenshot", "arguments": {}})
    r = rpc2("tools/call", {"name": "computer_click", "arguments": {"x": 5, "y": 5}}, 3)["result"]
    assert r["isError"] and "pet nao esta aberto" in r["content"][0]["text"] and not log.exists()                # sem pet, sem aprovacao, sem acao
    q.kill()

def test_type_text_is_logged_without_touching_the_clipboard(mcp):
    p, rpc, log = mcp()
    r = rpc("tools/call", {"name": "computer_type", "arguments": {"text": "olá, ação!"}}, id_=7)["result"]
    assert not r["isError"] and log.read_text().splitlines()[-1] == "type olá, ação!"; p.kill()

class FakeHandle:
    def __init__(self, id_="pc-1"):
        self.id, self.answers, self.chat = id_, [], False
    def answer(self, d):
        self.answers.append(d)

def _pet(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg")); monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data")); monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from claude_pet.pet import Pet
    return Pet(cwd=str(tmp_path))

def test_master_switch_off_denies_everything(tmp_path, monkeypatch):
    pet = _pet(tmp_path, monkeypatch); h = FakeHandle()
    assert not pet.computer_on
    pet._ask_in({"kind": "computer", "question": "Clicar na tela?", "detail": "x=1", "x": 10.0, "y": 10.0}, h)
    assert h.answers == ["deny"] and not pet.asks and not pet.askbox.isVisible()

def test_each_action_is_queued_until_the_user_answers(tmp_path, monkeypatch):
    pet = _pet(tmp_path, monkeypatch); pet.computer_on = True; h = FakeHandle()
    pet._ask_in({"kind": "computer", "question": "Clicar na tela?", "detail": "x=1", "x": 10.0, "y": 10.0}, h)
    assert h.answers == [] and len(pet.asks) == 1 and pet.askbox.isVisible() and pet.askbox.always.text() == "Liberar por 5 min"
    pet.askbox._done("deny"); assert h.answers == ["deny"]

def test_five_minute_grant_then_auto_allow_but_never_for_danger(tmp_path, monkeypatch):
    pet = _pet(tmp_path, monkeypatch); pet.computer_on = True; h1 = FakeHandle("a")
    pet._ask_in({"kind": "computer", "question": "Clicar na tela?", "detail": "x=1", "x": 10.0, "y": 10.0}, h1)
    pet.askbox._done("session")                                                    # «Liberar por 5 min»
    assert h1.answers == ["allow"] and pet.computer_grant_until > __import__("time").time() + 250
    h2 = FakeHandle("b"); pet._ask_in({"kind": "computer", "question": "Clicar na tela?", "detail": "x=2", "x": 20.0, "y": 20.0}, h2)
    assert h2.answers == ["allow"]                                                 # dentro da janela: sem perguntar
    h3 = FakeHandle("c"); pet._ask_in({"kind": "computer", "question": "Pressionar tecla?", "detail": "alt+f4", "danger": True}, h3)
    assert h3.answers == [] and pet.askbox.isVisible() and not pet.askbox.always.isVisible()      # perigosa: sempre pergunta, sem janela

def test_emergency_stop_denies_pending_and_turns_off(tmp_path, monkeypatch):
    pet = _pet(tmp_path, monkeypatch); pet.computer_on = True; pet.chat.computer = True
    h1, h2 = FakeHandle("a"), FakeHandle("b")
    pet._ask_in({"kind": "computer", "question": "Clicar?", "detail": "", "x": 1.0, "y": 1.0}, h1)
    pet._ask_in({"kind": "computer", "question": "Clicar?", "detail": "", "x": 2.0, "y": 2.0}, h2)
    pet.stop_computer()
    assert "deny" in h1.answers and h2.answers == ["deny"] and not pet.computer_on and not pet.chat.computer
    h3 = FakeHandle("c"); pet._ask_in({"kind": "computer", "question": "Clicar?", "detail": "", "x": 3.0, "y": 3.0}, h3); assert h3.answers == ["deny"]

def test_tools_are_not_loaded_when_off():
    from claude_pet.runner import ClaudeRunner
    r = ClaudeRunner("/tmp"); assert r.computer is False
