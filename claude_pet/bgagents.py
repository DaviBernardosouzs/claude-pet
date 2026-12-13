"""Agentes em segundo plano do Claude Code (`claude --bg`, `claude agents`, `logs`, `stop`, `rm`, `attach`)."""
import json, os, pathlib, re, shutil, subprocess, time
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from .term import open_in_terminal

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][A-Z0-9]|\x1b[=>]")

CURSOR_NL = re.compile(r"\x1b\[\d*;?\d*[HfBEJ]")          # posicionar, descer, limpar tela: viram quebra de linha
CURSOR_SP = re.compile(r"\x1b\[\d*[GC]")                   # mover na horizontal: vira espaco
RULE = re.compile(r"[─━═]{4,}")

def clean_log(raw: str) -> str:
    """O `claude logs` devolve a tela do terminal (codigos de cor e de cursor). Converte o movimento do cursor em quebras de
    linha, tira os codigos, as linhas horizontais e as linhas vazias repetidas."""
    t = CURSOR_NL.sub("\n", raw)
    t = CURSOR_SP.sub(" ", t)
    t = ANSI.sub("", t).replace("\r", "")
    t = RULE.sub("", t)
    t = "".join(ch for ch in t if ch == "\n" or ch == "\t" or ch >= " ")
    out = []
    for l in (x.strip() for x in t.splitlines()):
        l = re.sub(r" {3,}", "  ", l)
        if l or (out and out[-1]):
            out.append(l)
    return "\n".join(out).strip()

def trusted_dirs() -> set:
    try:
        d = json.loads((pathlib.Path.home() / ".claude.json").read_text(encoding="utf-8"))
        return {p for p, v in d.get("projects", {}).items() if v.get("hasTrustDialogAccepted")}
    except (OSError, ValueError):
        return set()

def git_root(cwd: str) -> str:
    try:
        r = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""

def is_trusted(cwd: str) -> bool:
    """O --bg so roda em pasta que voce ja aceitou como confiavel: a pasta exata ou a raiz do repositorio git.
    A confianca NAO e herdada da pasta-pai (confiar em ~/Documentos nao libera ~/Documentos/projeto)."""
    cwd = os.path.abspath(cwd)
    if cwd == str(pathlib.Path.home()):
        return False
    t = trusted_dirs()
    return cwd in t or (git_root(cwd) in t if git_root(cwd) else False)

def blocked_now(sessions: list) -> dict:
    """Agentes de fundo parados esperando voce: {id: sessao}. `claude agents --json` marca status=waiting e state=blocked."""
    return {s["id"]: s for s in sessions if s.get("kind") != "interactive" and s.get("id") and (s.get("state") == "blocked" or s.get("status") == "waiting")}

def waiting_label(s: dict) -> str:
    w = str(s.get("waitingFor") or "")
    return {"permission prompt": "pedindo permissão"}.get(w, w or "esperando você")

class BgService(QObject):
    changed = Signal()
    needs_you = Signal(dict)         # um agente de fundo passou a esperar por voce (emitido uma vez por espera)

    def __init__(self):
        super().__init__()
        self.sessions: list = []
        self.error = ""
        self._busy = False
        self.timer = QTimer(self, interval=4000); self.timer.timeout.connect(self.poll)
        self.watcher = QTimer(self, interval=20000); self.watcher.timeout.connect(self.poll)      # vigia leve, mesmo com o painel fechado
        self._blocked: set = set()

    def start_polling(self):
        if not self.timer.isActive():
            self.timer.start(); self.poll()

    def stop_polling(self):
        self.timer.stop()

    def watch(self):
        """Liga o vigia: confere de tempos em tempos (sem gastar tokens) se algum agente de fundo travou esperando permissao."""
        if not self.watcher.isActive():
            self.watcher.start()

    def _run(self, args, done, cwd=None):
        p = QProcess(self)
        env = QProcessEnvironment.systemEnvironment(); env.insert("CLAUDE_PET_CHILD", "1"); env.insert("NO_COLOR", "1"); p.setProcessEnvironment(env)
        if cwd:
            p.setWorkingDirectory(cwd)
        def fin(code, _s, p=p):
            try:
                out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace"); err = bytes(p.readAllStandardError()).decode("utf-8", "replace")
                done(code == 0, out, err)
                p.deleteLater()
            except RuntimeError:
                pass
        p.finished.connect(fin); p.start("claude", args); p.closeWriteChannel()

    def poll(self):
        if self._busy:
            return
        self._busy = True
        def got(ok, out, err):
            self._busy = False
            if ok:
                try:
                    self.sessions = json.loads(out); self.error = ""
                except ValueError:
                    self.error = "resposta inválida de `claude agents`"
            else:
                self.error = (err or out).strip()[:160]
            now = blocked_now(self.sessions)
            for sid, s in now.items():
                if sid not in self._blocked:
                    self.needs_you.emit(s)
            self._blocked = set(now)
            self.changed.emit()
        self._run(["agents", "--json", "--all"], got)

    def start_bg(self, prompt: str, cwd: str, name: str, model: str, done):
        args = ["--bg", "--name", name] + (["--model", model] if model else []) + [prompt]
        def got(ok, out, err):
            m = re.search(r"backgrounded\s*·\s*(\w+)", out)
            done(bool(m), m.group(1) if m else (err or out).strip().splitlines()[-1][:200] if (err or out).strip() else "falhou")
            self.poll()
        self._run(args, got, cwd=cwd)

    def logs(self, sid: str, done):
        self._run(["logs", sid], lambda ok, out, err: done(clean_log(out) if ok else (err or out).strip()[:300]))

    def stop(self, sid: str):
        self._run(["stop", sid], lambda *_: self.poll())

    def remove(self, sid: str):
        self._run(["rm", sid], lambda *_: self.poll())

    def attach_in_terminal(self, sid: str):
        open_in_terminal(["claude", "attach", sid])
