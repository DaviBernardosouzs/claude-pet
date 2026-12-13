"""Mini chat: roda `claude -p` em streaming e mostra a resposta."""
import json, shutil
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal, Qt
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLineEdit, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

class ClaudeRunner(QObject):
    delta = Signal(str)
    started = Signal()
    finished = Signal(bool)

    def __init__(self, cwd: str):
        super().__init__()
        self.cwd = cwd
        self.session_id: str | None = None
        self._proc: QProcess | None = None
        self._buf = ""
        self._got_text = False

    @property
    def busy(self) -> bool:
        return self._proc is not None

    def ask(self, prompt: str):
        if self.busy or not shutil.which("claude"):
            if not shutil.which("claude"):
                self.delta.emit("[claude nao encontrado no PATH]")
                self.finished.emit(False)
            return
        args = ["-p", prompt, "--output-format", "stream-json", "--verbose", "--include-partial-messages"]
        if self.session_id:
            args += ["--resume", self.session_id]
        self._buf, self._got_text = "", False
        p = self._proc = QProcess(self)
        p.setWorkingDirectory(self.cwd)
        env = QProcessEnvironment.systemEnvironment(); env.insert("CLAUDE_PET_CHILD", "1"); p.setProcessEnvironment(env)
        p.readyReadStandardOutput.connect(self._read)
        p.finished.connect(self._done)
        p.start("claude", args)
        p.closeWriteChannel()
        self.started.emit()

    def cancel(self):
        if self._proc:
            self._proc.kill()

    def _read(self):
        self._buf += bytes(self._proc.readAllStandardOutput()).decode("utf-8", "replace")
        *lines, self._buf = self._buf.split("\n")
        for line in lines:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "system" and ev.get("session_id"):
                self.session_id = ev["session_id"]
            elif ev.get("type") == "stream_event":
                d = ev.get("event", {}).get("delta", {})
                if d.get("type") == "text_delta":
                    self._got_text = True
                    self.delta.emit(d["text"])
            elif ev.get("type") == "result":
                self.session_id = ev.get("session_id", self.session_id)
                if not self._got_text and ev.get("result"):
                    self.delta.emit(ev["result"])

    def _done(self, code, _status):
        ok = code == 0
        self._proc = None
        self.finished.emit(ok)

class ChatWindow(QWidget):
    expand_terminal = Signal()
    typing_changed = Signal(str)  # "thinking" | "typing" | "idle"

    def __init__(self, runner: ClaudeRunner):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.runner = runner
        self.setFixedSize(360, 300)
        self.setStyleSheet("""
            QWidget{background:#1f1d1b;color:#f2ede4;font-size:13px}
            QPlainTextEdit{border:1px solid #3a3733;border-radius:8px;padding:6px}
            QLineEdit{border:1px solid #DD775B;border-radius:8px;padding:6px}
            QPushButton{background:#2b2825;border:1px solid #3a3733;border-radius:8px;padding:5px 9px}
            QPushButton:hover{border-color:#DD775B}""")
        self.log = QPlainTextEdit(readOnly=True)
        self.input = QLineEdit(placeholderText="Fale com o Claude...")
        term = QPushButton("Terminal")
        hide = QPushButton("×")
        hide.setFixedWidth(32)
        top = QHBoxLayout(); top.addStretch(); top.addWidget(term); top.addWidget(hide)
        lay = QVBoxLayout(self); lay.setContentsMargins(10, 10, 10, 10)
        lay.addLayout(top); lay.addWidget(self.log, 1); lay.addWidget(self.input)
        self.input.returnPressed.connect(self._send)
        term.clicked.connect(self.expand_terminal)
        hide.clicked.connect(self.hide)
        runner.delta.connect(self._append)
        runner.started.connect(lambda: self.typing_changed.emit("thinking"))
        runner.finished.connect(lambda ok: (self.log.appendPlainText(""), self.typing_changed.emit("idle" if ok else "error")))
        self._first = True

    def _send(self):
        text = self.input.text().strip()
        if not text or self.runner.busy:
            return
        self.input.clear()
        self.log.appendPlainText(f"> {text}\n")
        self._first = True
        self.runner.ask(text)

    def _append(self, s: str):
        if self._first:
            self._first = False
            self.typing_changed.emit("typing")
        self.log.moveCursor(self.log.textCursor().MoveOperation.End)
        self.log.insertPlainText(s)
        self.log.ensureCursorVisible()

    def show_near(self, x: int, y: int):
        scr = QApplication.screenAt(self.mapToGlobal(self.rect().center())) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        px = min(max(g.left(), x), g.right() - self.width())
        py = y - self.height() - 8
        if py < g.top():
            py = y + 140
        self.move(px, py)
        self.show(); self.raise_(); self.activateWindow()
        self.input.setFocus()
