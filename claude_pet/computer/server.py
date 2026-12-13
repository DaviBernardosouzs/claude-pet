"""Servidor MCP (stdio) do controle do computador. O Claude Code o carrega so quando voce liga «Controle do PC» no chat.

Ver a tela nao pede aprovacao; mexer (clicar, arrastar, rolar, teclar, digitar) pede a sua aprovacao no bichinho, a cada acao,
ou dentro da janela de minutos que voce liberar. Se o pet nao responder, a acao e negada.
"""
import json, os, shutil, socket, subprocess, sys, time

from . import uinput
from .screen import b64, grab, to_physical

PROTOCOL = "2024-11-05"
MAX_PER_MIN = 60
DANGEROUS_KEYS = ("alt+f4", "ctrl+q", "ctrl+alt+delete", "ctrl+alt+backspace", "super+l", "ctrl+shift+delete", "ctrl+w", "ctrl+shift+q")

def sock_path() -> str:
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "claude-pet.sock")

TOOLS = [
    {"name": "computer_screenshot", "description": "Tira um print da tela inteira. As coordenadas das outras ferramentas sao pixels DESTA imagem. Tire um print antes de agir e depois de cada acao importante para conferir o resultado.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "computer_click", "description": "Move o cursor ate (x, y) e clica. Pede a aprovacao do usuario.",
     "inputSchema": {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}, "button": {"type": "string", "enum": ["left", "right", "middle"]}, "double": {"type": "boolean"}}, "required": ["x", "y"]}},
    {"name": "computer_move", "description": "Move o cursor ate (x, y) sem clicar. Pede a aprovacao do usuario.",
     "inputSchema": {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}}, "required": ["x", "y"]}},
    {"name": "computer_drag", "description": "Arrasta com o botao esquerdo de (x1, y1) ate (x2, y2). Pede a aprovacao do usuario.",
     "inputSchema": {"type": "object", "properties": {"x1": {"type": "number"}, "y1": {"type": "number"}, "x2": {"type": "number"}, "y2": {"type": "number"}}, "required": ["x1", "y1", "x2", "y2"]}},
    {"name": "computer_scroll", "description": "Rola a roda do mouse sobre (x, y). amount positivo = para baixo, negativo = para cima. Pede a aprovacao do usuario.",
     "inputSchema": {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}, "amount": {"type": "integer"}}, "required": ["x", "y", "amount"]}},
    {"name": "computer_key", "description": "Pressiona uma tecla ou combinacao, por exemplo 'enter', 'ctrl+c', 'alt+tab', 'super'. Pede a aprovacao do usuario.",
     "inputSchema": {"type": "object", "properties": {"keys": {"type": "string"}}, "required": ["keys"]}},
    {"name": "computer_type", "description": "Digita um texto no campo em foco (cola pelo clipboard, entao aceita acentos). Em terminais a colagem e ctrl+shift+v: use computer_key. Pede a aprovacao do usuario.",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "computer_wait", "description": "Espera alguns segundos (no maximo 5), por exemplo para uma pagina carregar.",
     "inputSchema": {"type": "object", "properties": {"seconds": {"type": "number"}}, "required": ["seconds"]}},
]

class State:
    def __init__(self):
        self.scale = None; self.phys = None; self.dev = None; self.times = []; self.n = 0

    def device(self):
        if self.dev is None:
            self.dev = uinput.Virtual()
        return self.dev

S = State()

def confirm(question: str, detail: str, x=None, y=None, danger: bool = False) -> tuple:
    """Pergunta ao pet. -> (permitido, motivo)"""
    forced = os.environ.get("CLAUDE_PET_COMPUTER_CONFIRM")
    if forced:                                                    # so para testes
        return forced == "allow", "" if forced == "allow" else "negado (teste)"
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(1.0); s.connect(sock_path()); s.settimeout(58.0)
    except OSError:
        return False, "o pet nao esta aberto, entao nao ha como aprovar. Abra o claude-pet."
    S.n += 1
    msg = {"ask": True, "kind": "computer", "id": f"pc-{os.getpid()}-{S.n}", "question": question, "detail": detail, "danger": danger, "cwd": "Controle do PC", "x": x, "y": y}
    try:
        s.sendall((json.dumps(msg, ensure_ascii=False) + "\n").encode()); buf = b""
        while b"\n" not in buf:
            chunk = s.recv(4096)
            if not chunk: break
            buf += chunk
        dec = json.loads(buf.decode().splitlines()[0]).get("decision", "") if buf else ""
    except (OSError, ValueError):
        dec = ""
    finally:
        s.close()
    return dec == "allow", "" if dec == "allow" else "o usuario nao aprovou (ou nao respondeu a tempo)"

def rate_ok() -> bool:
    now = time.time(); S.times = [t for t in S.times if now - t < 60]
    if len(S.times) >= MAX_PER_MIN:
        return False
    S.times.append(now); return True

def ensure_shot():
    if S.scale is None:
        grab_result = grab(); S.scale, S.phys = grab_result[5], (grab_result[3], grab_result[4])

def point(x: float, y: float) -> tuple:
    """Coordenada da imagem -> normalizada (0..1) do monitor, validando os limites."""
    ensure_shot()
    px, py = to_physical(float(x), float(y), S.scale)
    if not (0 <= px < S.phys[0] and 0 <= py < S.phys[1]):
        raise ValueError(f"({x:.0f}, {y:.0f}) esta fora da tela (a imagem tem {S.phys[0] * S.scale:.0f}x{S.phys[1] * S.scale:.0f})")
    return px / S.phys[0], py / S.phys[1], px, py

_app = None

def _qt_app():
    """Um QGuiApplication sem janela, so para ser dono da area de transferencia (precisa estar vivo para entregar o texto na colagem)."""
    global _app
    if _app is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
        from PySide6.QtGui import QGuiApplication
        _app = QGuiApplication.instance() or QGuiApplication([])
    return _app

def _pump(seconds: float):
    app = _qt_app(); end = time.time() + seconds
    while time.time() < end:
        app.processEvents(); time.sleep(0.02)

def _system_clipboard(cb) -> str:
    """O que o sistema (e nao so este processo) enxerga no clipboard: confirma que a troca chegou."""
    if shutil.which("qdbus6"):
        r = subprocess.run(["qdbus6", "org.kde.klipper", "/klipper", "org.kde.klipper.klipper.getClipboardContents"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        if r.returncode == 0:
            return r.stdout.rstrip("\n")
    return cb.text()

def paste_text(text: str):
    """Digita pelo clipboard (aceita acentos e qualquer layout). So cola depois de confirmar que o texto novo chegou; senao nao digita nada."""
    if S.device().fake:
        S.device()._log("type " + text); return
    cb = _qt_app().clipboard()
    prev = _system_clipboard(cb)
    cb.setText(text); _pump(0.2)
    t0 = time.time()
    while _system_clipboard(cb) != text:
        if time.time() - t0 > 2.5:
            cb.setText(prev); _pump(0.3)
            raise RuntimeError("nao consegui preparar o texto na area de transferencia; nada foi digitado")
        _pump(0.1)
    S.device().keys("ctrl+v"); _pump(0.7)             # continua vivo para entregar o texto ao aplicativo que colar
    cb.setText(prev); _pump(0.4)                       # devolve o que voce tinha copiado

def text_result(t: str, error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": t}], "isError": error}

def call(name: str, a: dict) -> dict:
    if name == "computer_screenshot":
        png, w, h, pw, ph, sc = grab(); S.scale, S.phys = sc, (pw, ph)
        return {"content": [{"type": "image", "data": b64(png), "mimeType": "image/png"},
                            {"type": "text", "text": f"Imagem {w}x{h}. Use pixels desta imagem como coordenadas (x de 0 a {w - 1}, y de 0 a {h - 1})."}], "isError": False}
    if name == "computer_wait":
        time.sleep(max(0.0, min(5.0, float(a.get("seconds", 1))))); return text_result("ok")
    if not rate_ok():
        return text_result(f"Limite de {MAX_PER_MIN} acoes por minuto atingido. Espere um pouco.", True)
    dev = None
    if name in ("computer_click", "computer_move", "computer_scroll"):
        nx, ny, px, py = point(a["x"], a["y"])
        label = {"computer_click": ("Clicar" if not a.get("double") else "Clicar duas vezes") + {"right": " com o botão direito", "middle": " com o botão do meio"}.get(a.get("button", "left"), ""),
                 "computer_move": "Mover o cursor", "computer_scroll": f"Rolar a tela {'para baixo' if a.get('amount', 0) > 0 else 'para cima'}"}[name]
        ok, why = confirm(f"{label} na tela?", f"x={a['x']:.0f}, y={a['y']:.0f}", px, py)
        if not ok: return text_result("Acao NAO realizada: " + why, True)
        dev = S.device(); dev.move(nx, ny)
        if name == "computer_click": dev.click(a.get("button", "left"), 2 if a.get("double") else 1)
        elif name == "computer_scroll": dev.scroll(int(a["amount"]))
        return text_result("ok")
    if name == "computer_drag":
        x1, y1, px1, py1 = point(a["x1"], a["y1"]); x2, y2, px2, py2 = point(a["x2"], a["y2"])
        ok, why = confirm("Arrastar na tela?", f"de ({a['x1']:.0f}, {a['y1']:.0f}) até ({a['x2']:.0f}, {a['y2']:.0f})", px1, py1)
        if not ok: return text_result("Acao NAO realizada: " + why, True)
        dev = S.device(); dev.move(x1, y1); time.sleep(0.1); dev.button("left", True)
        for i in range(1, 11):
            dev.move(x1 + (x2 - x1) * i / 10, y1 + (y2 - y1) * i / 10); time.sleep(0.03)
        dev.button("left", False); return text_result("ok")
    if name == "computer_key":
        keys = str(a["keys"]); uinput.parse_combo(keys)           # valida antes de perguntar
        danger = keys.lower().replace(" ", "") in DANGEROUS_KEYS
        ok, why = confirm("Pressionar tecla?", keys, danger=danger)
        if not ok: return text_result("Acao NAO realizada: " + why, True)
        S.device().keys(keys); return text_result("ok")
    if name == "computer_type":
        text = str(a["text"])
        ok, why = confirm("Digitar um texto?", (text if len(text) <= 160 else text[:159] + "…").replace("\n", " ⏎ "))
        if not ok: return text_result("Acao NAO realizada: " + why, True)
        paste_text(text); return text_result("ok")
    return text_result(f"ferramenta desconhecida: {name}", True)

def handle(msg: dict):
    m, id_ = msg.get("method"), msg.get("id")
    if m == "initialize":
        return {"protocolVersion": (msg.get("params") or {}).get("protocolVersion") or PROTOCOL, "capabilities": {"tools": {}}, "serverInfo": {"name": "pet-computer", "version": "0.1.0"}}
    if m == "tools/list":
        return {"tools": TOOLS}
    if m == "tools/call":
        p = msg.get("params") or {}
        try:
            return call(p.get("name", ""), p.get("arguments") or {})
        except (KeyError, ValueError, RuntimeError, OSError, subprocess.SubprocessError) as e:
            return text_result(f"Erro: {e}", True)
    if m == "ping":
        return {}
    return None if id_ is None else {"__error": (-32601, f"metodo desconhecido: {m}")}

def main():
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        res = handle(msg)
        if msg.get("id") is None or res is None:
            continue
        out = {"jsonrpc": "2.0", "id": msg["id"]}
        if isinstance(res, dict) and "__error" in res:
            out["error"] = {"code": res["__error"][0], "message": res["__error"][1]}
        else:
            out["result"] = res
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n"); sys.stdout.flush()
    if S.dev: S.dev.close()

if __name__ == "__main__":
    main()
