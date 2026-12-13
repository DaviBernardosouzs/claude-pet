"""Mouse e teclado no macOS (CoreGraphics, via ctypes: sem dependencias). Precisa da permissao de Acessibilidade."""
import ctypes, ctypes.util, time

from .keys import normalize

KC = {"a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
      "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "equal": 24, "9": 25, "7": 26, "minus": 27, "8": 28, "0": 29, "rbracket": 30, "o": 31, "u": 32,
      "lbracket": 33, "i": 34, "p": 35, "enter": 36, "l": 37, "j": 38, "apostrophe": 39, "k": 40, "semicolon": 41, "backslash": 42, "comma": 43, "slash": 44,
      "n": 45, "m": 46, "period": 47, "tab": 48, "space": 49, "grave": 50, "backspace": 51, "esc": 53, "super": 55, "shift": 56, "capslock": 57, "alt": 58,
      "ctrl": 59, "f5": 96, "f6": 97, "f7": 98, "f3": 99, "f8": 100, "f9": 101, "f11": 103, "f10": 109, "f12": 111, "home": 115, "pageup": 116,
      "delete": 117, "f4": 118, "end": 119, "f2": 120, "pagedown": 121, "f1": 122, "left": 123, "right": 124, "down": 125, "up": 126}
FLAGS = {"super": 0x100000, "shift": 0x20000, "alt": 0x80000, "ctrl": 0x40000}

class Virtual:
    """Mac: o mouse se move em pontos (nao em pixels do print), entao o servidor passa coordenadas normalizadas 0..1."""
    def __init__(self):
        self.fake = ""
        cg = ctypes.CDLL(ctypes.util.find_library("CoreGraphics"))
        class CGPoint(ctypes.Structure): _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]
        class CGRect(ctypes.Structure): _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double), ("w", ctypes.c_double), ("h", ctypes.c_double)]
        self.CGPoint, self.cg = CGPoint, cg
        cg.CGMainDisplayID.restype = ctypes.c_uint32
        cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]; cg.CGDisplayBounds.restype = CGRect
        cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, CGPoint, ctypes.c_uint32]; cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
        cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]; cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
        cg.CGEventCreateScrollWheelEvent.restype = ctypes.c_void_p
        cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        cg.CGEventSetIntegerValueField.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int64]
        cg.CGEventCreate.argtypes = [ctypes.c_void_p]; cg.CGEventCreate.restype = ctypes.c_void_p
        cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]; cg.CGEventGetLocation.restype = CGPoint
        cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation")); self.cf = cf; cf.CFRelease.argtypes = [ctypes.c_void_p]
        b = cg.CGDisplayBounds(cg.CGMainDisplayID()); self.w, self.h = b.w, b.h
        self.pos = (0.0, 0.0); self._down = None

    def _post(self, ev):
        self.cg.CGEventPost(0, ev); self.cf.CFRelease(ev)

    def _mouse(self, kind: int, nx: float, ny: float, button: int = 0):
        self._post(self.cg.CGEventCreateMouseEvent(None, kind, self.CGPoint(nx * self.w, ny * self.h), button))

    def move(self, nx: float, ny: float):
        self.pos = (max(0.0, min(1.0, nx)), max(0.0, min(1.0, ny)))
        self._mouse(5 if getattr(self, "_down", None) is None else {"left": 6, "right": 7, "middle": 27}[self._down], *self.pos, 0)     # 5 = mouse moved, 6/7/27 = arrastando
        time.sleep(0.05)

    def button(self, name: str, down: bool):
        kinds = {"left": (1, 2, 0), "right": (3, 4, 1), "middle": (25, 26, 2)}[name]
        self._mouse(kinds[0] if down else kinds[1], *self.pos, kinds[2]); self._down = name if down else None

    def click(self, name: str = "left", count: int = 1):
        for i in range(count):
            self.button(name, True)
            time.sleep(0.05); self.button(name, False); time.sleep(0.07)

    def scroll(self, notches: int, horizontal: bool = False):
        for _ in range(abs(notches)):
            fn = self.cg.CGEventCreateScrollWheelEvent; fn.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int32, ctypes.c_int32]
            amount = -1 if notches > 0 else 1
            self._post(fn(None, 1, 2, 0 if horizontal else amount, amount if horizontal else 0)); time.sleep(0.03)

    def _key(self, name: str, down: bool, flags: int = 0):
        ev = self.cg.CGEventCreateKeyboardEvent(None, KC[name], down)
        if flags: self.cg.CGEventSetFlags(ev, flags)
        self._post(ev)

    def keys(self, combo: str):
        names = normalize(combo); flags = 0
        for n in names:
            flags |= FLAGS.get(n, 0); self._key(n, True, flags); time.sleep(0.02)
        time.sleep(0.04)
        for n in reversed(names):
            self._key(n, False, flags); flags &= ~FLAGS.get(n, 0); time.sleep(0.02)

    def cursor(self) -> tuple:
        ev = self.cg.CGEventCreate(None); p = self.cg.CGEventGetLocation(ev); self.cf.CFRelease(ev); return p.x, p.y

    def close(self): pass
