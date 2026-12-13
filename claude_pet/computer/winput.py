"""Mouse e teclado no Windows (SendInput, via ctypes: sem dependencias)."""
import ctypes, time
from ctypes import wintypes

from .keys import normalize

VK = {"backspace": 0x08, "tab": 0x09, "enter": 0x0D, "shift": 0x10, "ctrl": 0x11, "alt": 0x12, "capslock": 0x14, "esc": 0x1B, "space": 0x20,
      "pageup": 0x21, "pagedown": 0x22, "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "insert": 0x2D, "delete": 0x2E,
      "super": 0x5B, "semicolon": 0xBA, "equal": 0xBB, "comma": 0xBC, "minus": 0xBD, "period": 0xBE, "slash": 0xBF, "grave": 0xC0,
      "lbracket": 0xDB, "backslash": 0xDC, "rbracket": 0xDD, "apostrophe": 0xDE}
VK.update({str(i): 0x30 + i for i in range(10)}); VK.update({chr(97 + i): 0x41 + i for i in range(26)}); VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})
EXTENDED = {"insert", "delete", "home", "end", "pageup", "pagedown", "left", "right", "up", "down", "super"}

MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE, MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0001, 0x8000, 0x0800, 0x1000
BTN_FLAGS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x0001, 0x0002

def vk_for(name: str) -> int:
    return VK[name]

if hasattr(ctypes, "windll"):
    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]
    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]
    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]
    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

class Virtual:
    def __init__(self):
        self.user32 = ctypes.windll.user32
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)          # coordenadas em pixels reais, como no print
        except (AttributeError, OSError):
            self.user32.SetProcessDPIAware()
        self.fake = ""

    def _send(self, inp):
        self.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def _mouse(self, flags, data=0, dx=0, dy=0):
        i = INPUT(type=0); i.u.mi = MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, None); self._send(i)

    def move(self, nx: float, ny: float):
        self._mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, 0, int(max(0, min(1, nx)) * 65535), int(max(0, min(1, ny)) * 65535)); time.sleep(0.05)

    def button(self, name: str, down: bool):
        self._mouse(BTN_FLAGS[name][0 if down else 1])

    def click(self, name: str = "left", count: int = 1):
        for _ in range(count):
            self.button(name, True); time.sleep(0.05); self.button(name, False); time.sleep(0.07)

    def scroll(self, notches: int, horizontal: bool = False):
        for _ in range(abs(notches)):
            self._mouse(MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL, (120 if (notches > 0) == horizontal else -120)); time.sleep(0.03)

    def _key(self, name: str, down: bool):
        i = INPUT(type=1); fl = (KEYEVENTF_EXTENDEDKEY if name in EXTENDED else 0) | (0 if down else KEYEVENTF_KEYUP)
        i.u.ki = KEYBDINPUT(vk_for(name), 0, fl, 0, None); self._send(i)

    def keys(self, combo: str):
        names = normalize(combo)
        for n in names: self._key(n, True); time.sleep(0.02)
        time.sleep(0.04)
        for n in reversed(names): self._key(n, False); time.sleep(0.02)

    def cursor(self) -> tuple:
        p = wintypes.POINT(); self.user32.GetCursorPos(ctypes.byref(p)); return p.x, p.y

    def close(self): pass
