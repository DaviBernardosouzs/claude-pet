"""Mouse (ponteiro absoluto, como o tablet de uma maquina virtual) e teclado virtuais pelo /dev/uinput. Sem dependencias.

Funciona no Wayland porque cria dispositivos de entrada no kernel. Com CLAUDE_PET_FAKE_INPUT=<arquivo> so registra as acoes (para testes).
"""
import os, struct, time
try:
    import fcntl                 # so existe no Linux; o resto do modulo (tabela de teclas) funciona em qualquer sistema
except ImportError:
    fcntl = None

UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT, UI_SET_ABSBIT = 0x40045564, 0x40045565, 0x40045566, 0x40045567
UI_DEV_CREATE, UI_DEV_DESTROY = 0x5501, 0x5502
EV_SYN, EV_KEY, EV_REL, EV_ABS = 0, 1, 2, 3
ABS_X, ABS_Y, REL_WHEEL, REL_HWHEEL = 0, 1, 8, 6
BTN = {"left": 0x110, "right": 0x111, "middle": 0x112}
MAXV = 32767

# Codigos fisicos do teclado (layout independente do que a pessoa usa: a tecla e a posicao, nao a letra impressa)
KEYS = {"esc": 1, "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10, "0": 11, "minus": 12, "equal": 13, "backspace": 14, "tab": 15,
        "q": 16, "w": 17, "e": 18, "r": 19, "t": 20, "y": 21, "u": 22, "i": 23, "o": 24, "p": 25, "lbracket": 26, "rbracket": 27, "enter": 28, "ctrl": 29,
        "a": 30, "s": 31, "d": 32, "f": 33, "g": 34, "h": 35, "j": 36, "k": 37, "l": 38, "semicolon": 39, "apostrophe": 40, "grave": 41, "shift": 42,
        "backslash": 43, "z": 44, "x": 45, "c": 46, "v": 47, "b": 48, "n": 49, "m": 50, "comma": 51, "period": 52, "slash": 53, "alt": 56, "space": 57,
        "capslock": 58, "f1": 59, "f2": 60, "f3": 61, "f4": 62, "f5": 63, "f6": 64, "f7": 65, "f8": 66, "f9": 67, "f10": 68, "f11": 87, "f12": 88,
        "home": 102, "up": 103, "pageup": 104, "left": 105, "right": 106, "end": 107, "down": 108, "pagedown": 109, "insert": 110, "delete": 111, "super": 125}
ALIASES = {"control": "ctrl", "ctl": "ctrl", "return": "enter", "escape": "esc", "del": "delete", "pgup": "pageup", "pgdn": "pagedown", "pgdown": "pagedown",
           "windows": "super", "win": "super", "meta": "super", "cmd": "super", "option": "alt", "spacebar": "space", "bksp": "backspace", "ins": "insert",
           "-": "minus", "=": "equal", "[": "lbracket", "]": "rbracket", ";": "semicolon", "'": "apostrophe", "`": "grave", "\\": "backslash", ",": "comma", ".": "period", "/": "slash"}

def parse_combo(combo: str) -> list:
    """'ctrl+shift+t' -> [29, 42, 20] (modificadoras primeiro). Levanta ValueError se alguma tecla for desconhecida."""
    codes = []
    for part in [p.strip().lower() for p in combo.replace(" ", "").split("+") if p.strip()]:
        name = ALIASES.get(part, part)
        if name not in KEYS:
            raise ValueError(f"tecla desconhecida: {part!r}")
        codes.append(KEYS[name])
    if not codes:
        raise ValueError("combinacao vazia")
    mods = {29, 42, 56, 125}
    return [c for c in codes if c in mods] + [c for c in codes if c not in mods]

class Virtual:
    """Um ponteiro absoluto e um teclado virtuais (ou um registro de acoes, no modo de teste)."""
    def __init__(self):
        self.fake = os.environ.get("CLAUDE_PET_FAKE_INPUT", "")
        self.mouse = self.kbd = None
        if not self.fake:
            self.mouse = self._make_mouse(); self.kbd = self._make_keyboard(); time.sleep(0.7)      # o KWin precisa de um instante para notar os dispositivos novos

    def _make(self, name: bytes, setup, absmax=None):
        fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        setup(fd)
        am = [0] * 64
        for a, v in (absmax or {}).items():
            am[a] = v
        dev = name.ljust(80, b"\0") + struct.pack("HHHH", 0x03, 0x1234, 0x5679, 1) + struct.pack("I", 0) + struct.pack("64i", *am) + b"\0" * (4 * 64 * 3)
        os.write(fd, dev); fcntl.ioctl(fd, UI_DEV_CREATE)
        return fd

    def _make_mouse(self):
        def setup(fd):
            for t in (EV_KEY, EV_ABS, EV_REL): fcntl.ioctl(fd, UI_SET_EVBIT, t)
            for b in BTN.values(): fcntl.ioctl(fd, UI_SET_KEYBIT, b)
            for a in (ABS_X, ABS_Y): fcntl.ioctl(fd, UI_SET_ABSBIT, a)
            for r in (REL_WHEEL, REL_HWHEEL): fcntl.ioctl(fd, UI_SET_RELBIT, r)
        return self._make(b"claude-pet-pointer", setup, {ABS_X: MAXV, ABS_Y: MAXV})

    def _make_keyboard(self):
        def setup(fd):
            fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
            for code in set(KEYS.values()): fcntl.ioctl(fd, UI_SET_KEYBIT, code)
        return self._make(b"claude-pet-keyboard", setup)

    def _ev(self, fd, t, c, v):
        os.write(fd, struct.pack("llHHi", 0, 0, t, c, v))

    def _log(self, line: str):
        with open(self.fake, "a") as f:
            f.write(line + "\n")

    # ---- acoes (coordenadas normalizadas 0..1 do monitor)
    def move(self, nx: float, ny: float):
        if self.fake: return self._log(f"move {nx:.4f} {ny:.4f}")
        self._ev(self.mouse, EV_ABS, ABS_X, int(max(0, min(1, nx)) * MAXV)); self._ev(self.mouse, EV_ABS, ABS_Y, int(max(0, min(1, ny)) * MAXV)); self._ev(self.mouse, EV_SYN, 0, 0)
        time.sleep(0.05)

    def button(self, name: str, down: bool):
        if self.fake: return self._log(f"button {name} {'down' if down else 'up'}")
        self._ev(self.mouse, EV_KEY, BTN[name], 1 if down else 0); self._ev(self.mouse, EV_SYN, 0, 0)

    def click(self, name: str = "left", count: int = 1):
        for _ in range(count):
            self.button(name, True); time.sleep(0.05); self.button(name, False); time.sleep(0.07)

    def scroll(self, notches: int, horizontal: bool = False):
        if self.fake: return self._log(f"scroll {'h' if horizontal else 'v'} {notches}")
        for _ in range(abs(notches)):
            self._ev(self.mouse, EV_REL, REL_HWHEEL if horizontal else REL_WHEEL, (1 if notches > 0 else -1) * (1 if horizontal else -1)); self._ev(self.mouse, EV_SYN, 0, 0); time.sleep(0.03)

    def keys(self, combo: str):
        codes = parse_combo(combo)
        if self.fake: return self._log("keys " + "+".join(map(str, codes)))
        for c in codes: self._ev(self.kbd, EV_KEY, c, 1); self._ev(self.kbd, EV_SYN, 0, 0); time.sleep(0.02)
        time.sleep(0.04)
        for c in reversed(codes): self._ev(self.kbd, EV_KEY, c, 0); self._ev(self.kbd, EV_SYN, 0, 0); time.sleep(0.02)

    def close(self):
        for fd in (self.mouse, self.kbd):
            if fd:
                try: fcntl.ioctl(fd, UI_DEV_DESTROY); os.close(fd)
                except OSError: pass
