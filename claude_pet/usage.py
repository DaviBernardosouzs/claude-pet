"""Uso do plano (sessao e semana), exatamente como o proprio Claude mostra: le a saida do `/usage` do Claude Code. Nao gasta tokens."""
import json, os, pathlib, re, time
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

LINE = re.compile(r"^(Current [^:\n]+):\s*(\d+)% used(?:\s*·\s*resets\s*(.+?))?\s*$", re.M)

@dataclass
class Limit:
    label: str            # texto do Claude, ex.: "Current session" / "Current week (all models)"
    pct: int
    resets: str = ""      # ex.: "Dec 14, 12:29am (America/Sao_Paulo)"

    @property
    def line(self) -> str:
        return f"{self.label}: {self.pct}% used" + (f" · resets {self.resets}" if self.resets else "")

@dataclass
class Usage:
    limits: list = field(default_factory=list)
    header: str = ""              # "You are currently using your subscription…"
    tips: list = field(default_factory=list)      # o que mais pesa, como o Claude lista
    fetched: float = 0.0

    @property
    def session(self):
        return next((l for l in self.limits if "session" in l.label.lower()), None)

def parse(text: str) -> Usage:
    """Le o texto do /usage. Sem limites no texto (ex.: conta de API), devolve Usage sem limits."""
    text = text or ""
    u = Usage(limits=[Limit(m.group(1).strip(), int(m.group(2)), (m.group(3) or "").strip()) for m in LINE.finditer(text)])
    first = next((l.strip() for l in text.splitlines() if l.strip()), "")
    u.header = first if "Current" not in first else ""
    block = text.split("Last 24h", 1)[-1] if "Last 24h" in text else ""
    u.tips = [re.sub(r"\s+", " ", l.strip()) for l in block.splitlines()[1:8] if re.match(r"\s*\d+%\s", l)][:3]
    u.fetched = time.time()
    return u

def level(pct: int) -> str:
    return "#6fbf73" if pct < 60 else "#e5b94e" if pct < 85 else "#e5645c"

def _cache() -> pathlib.Path:
    return pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "claude-pet" / "usage.json"

class UsageService(QObject):
    changed = Signal()
    crossed = Signal(object, int)         # limite, patamar (80 ou 95) que acabou de passar

    def __init__(self, auto: bool = True):
        super().__init__()
        self.data = Usage(); self.error = ""; self.loading = False; self._seen: dict = {}
        try:
            d = json.loads(_cache().read_text(encoding="utf-8")); self.data = Usage(limits=[Limit(**x) for x in d["limits"]], header=d.get("header", ""), tips=d.get("tips", []), fetched=d.get("fetched", 0.0))
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self.timer = QTimer(self, interval=5 * 60 * 1000); self.timer.timeout.connect(self.refresh)
        if auto:
            self.timer.start(); QTimer.singleShot(4000, self.refresh)

    def refresh(self):
        if self.loading:
            return
        self.loading = True; self.changed.emit()
        p = QProcess(self); env = QProcessEnvironment.systemEnvironment(); env.insert("CLAUDE_PET_CHILD", "1"); env.insert("NO_COLOR", "1"); p.setProcessEnvironment(env)
        def fin(code, _s, p=p):
            try:
                out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace"); err = bytes(p.readAllStandardError()).decode("utf-8", "replace")
                self.apply(out if code == 0 else "", err); p.deleteLater()
            except RuntimeError:
                pass
        p.finished.connect(fin)
        p.start("claude", ["-p", "/usage", "--model", "haiku", "--output-format", "json", "--no-session-persistence"]); p.closeWriteChannel()

    def apply(self, raw: str, err: str = ""):
        """Recebe o JSON do `claude -p /usage` (ou '' se falhou)."""
        self.loading = False
        try:
            text = json.loads(raw).get("result", "") if raw.strip() else ""
        except ValueError:
            text = ""
        if not text:
            self.error = (err or "o Claude não respondeu").strip()[:140]; self.changed.emit(); return
        self.error = ""; self.data = parse(text)
        try:
            c = _cache(); c.parent.mkdir(parents=True, exist_ok=True)
            c.write_text(json.dumps({"limits": [l.__dict__ for l in self.data.limits], "header": self.data.header, "tips": self.data.tips, "fetched": self.data.fetched}), encoding="utf-8")
        except OSError:
            pass
        for l in self.data.limits:                                          # avisa uma vez por patamar e por janela de reset
            key = (l.label, l.resets)
            for mark in (95, 80):
                if l.pct >= mark:
                    if self._seen.get(key, 0) < mark:
                        self._seen[key] = mark; self.crossed.emit(l, mark)
                    break
        self.changed.emit()
