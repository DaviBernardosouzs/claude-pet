"""Chat no estilo do Claude: roda `claude -p` em streaming e renderiza markdown."""
import json, shutil
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QTextBrowser, QVBoxLayout, QWidget)

from . import render
from .hook import describe

class ClaudeRunner(QObject):
    delta = Signal(str)
    tool = Signal(str)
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

    def reset(self):
        self.cancel(); self.session_id = None

    def ask(self, prompt: str):
        if self.busy:
            return
        if not shutil.which("claude"):
            self.delta.emit("`claude` não foi encontrado no PATH."); self.finished.emit(False); return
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
            t = ev.get("type")
            if t == "system" and ev.get("session_id"):
                self.session_id = ev["session_id"]
            elif t == "stream_event":
                d = ev.get("event", {}).get("delta", {})
                if d.get("type") == "text_delta":
                    self._got_text = True; self.delta.emit(d["text"])
            elif t == "assistant":
                for blk in ev.get("message", {}).get("content", []):
                    if blk.get("type") == "tool_use":
                        self.tool.emit(describe(blk.get("name", ""), blk.get("input") or {}))
            elif t == "result":
                self.session_id = ev.get("session_id", self.session_id)
                if not self._got_text and ev.get("result"):
                    self.delta.emit(ev["result"])

    def _done(self, code, _status):
        self._proc = None
        self.finished.emit(code == 0)

class Composer(QPlainTextEdit):
    submit = Signal()

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submit.emit(); return
        super().keyPressEvent(e)

QSS = f"""
QWidget#root {{ background:{render.BG}; }}
QLabel#title {{ color:{render.TEXT}; font-family:Inter; font-size:13px; font-weight:600; }}
QLabel#sub {{ color:{render.MUTED}; font-family:Inter; font-size:11px; }}
QPushButton.flat {{ background:transparent; color:{render.MUTED}; border:none; border-radius:8px; padding:4px 8px; font-size:13px; }}
QPushButton.flat:hover {{ background:{render.PANEL}; color:{render.TEXT}; }}
QTextBrowser {{ background:{render.BG}; border:none; color:{render.SOFT}; selection-background-color:{render.ACCENT}; }}
QScrollBar:vertical {{ background:transparent; width:8px; margin:2px; }}
QScrollBar::handle:vertical {{ background:#4a4945; border-radius:3px; min-height:28px; }}
QScrollBar::handle:vertical:hover {{ background:#5c5b56; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
QFrame#composer {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:16px; }}
QPlainTextEdit {{ background:transparent; border:none; color:{render.TEXT}; font-family:Inter; font-size:13px; }}
QPushButton#send {{ background:{render.ACCENT}; color:#fff; border:none; border-radius:15px; font-size:15px; font-weight:700; }}
QPushButton#send:disabled {{ background:#4a4945; color:#8a8880; }}
QPushButton#send:hover:!disabled {{ background:#e8896a; }}
"""

class ChatWindow(QWidget):
    expand_terminal = Signal()
    typing_changed = Signal(str)  # "thinking" | "typing" | "idle" | "error"

    def __init__(self, runner: ClaudeRunner):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("root")
        self.runner = runner
        self.messages: list[dict] = []
        self.status = ""
        self._stick = True
        self.setFixedSize(440, 600)
        self.setStyleSheet(QSS)

        # cabecalho
        title = QLabel("Claude"); title.setObjectName("title")
        self.sub = QLabel(""); self.sub.setObjectName("sub")
        tcol = QVBoxLayout(); tcol.setSpacing(0); tcol.addWidget(title); tcol.addWidget(self.sub)
        def flat(txt, tip):
            b = QPushButton(txt); b.setProperty("class", "flat"); b.setToolTip(tip); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("")  # usa a regra de classe
            return b
        new_b, term_b = flat("＋", "Novo chat"), flat(">_", "Abrir no terminal")
        self.min_b, self.max_b, close_b = flat("—", "Minimizar"), flat("▢", "Maximizar"), flat("✕", "Fechar")
        head = QHBoxLayout(); head.setContentsMargins(16, 12, 10, 4)
        head.addLayout(tcol); head.addStretch()
        for b in (new_b, term_b, self.min_b, self.max_b, close_b):
            head.addWidget(b)

        # conversa
        self.view = QTextBrowser(); self.view.setOpenExternalLinks(True)
        self.view.document().setDocumentMargin(16)
        self.view.verticalScrollBar().valueChanged.connect(self._on_scroll)

        # caixa de texto
        from PySide6.QtWidgets import QFrame
        box = QFrame(); box.setObjectName("composer")
        self.input = Composer(); self.input.setPlaceholderText("Responder ao Claude…")
        self.input.setFixedHeight(40); self.input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.send_b = QPushButton("↑"); self.send_b.setObjectName("send"); self.send_b.setFixedSize(30, 30)
        self.send_b.setCursor(Qt.CursorShape.PointingHandCursor); self.send_b.setEnabled(False)
        row = QHBoxLayout(box); row.setContentsMargins(14, 6, 8, 6); row.addWidget(self.input, 1); row.addWidget(self.send_b, 0, Qt.AlignmentFlag.AlignBottom)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        lay.addLayout(head); lay.addWidget(self.view, 1)
        self.composer_wrap = QWidget(); wrap = QHBoxLayout(self.composer_wrap); wrap.setContentsMargins(14, 8, 14, 14); wrap.addWidget(box)
        lay.addWidget(self.composer_wrap)
        self._collapsed = False; self._big = False
        self._size_n = (440, 600); self._size_big = (720, 840); self._size_min = (440, 56)

        new_b.clicked.connect(self.new_chat); term_b.clicked.connect(self.expand_terminal); close_b.clicked.connect(self.hide)
        self.min_b.clicked.connect(self.toggle_minimize); self.max_b.clicked.connect(self.toggle_maximize)
        self.input.submit.connect(self._send); self.send_b.clicked.connect(self._send_or_stop)
        self.input.textChanged.connect(self._on_text)
        runner.delta.connect(self._on_delta); runner.tool.connect(self._on_tool)
        runner.started.connect(self._on_started); runner.finished.connect(self._on_finished)

        self._render_timer = QTimer(self, singleShot=True, interval=50); self._render_timer.timeout.connect(self._render)
        self._first = True
        self._render()

    # ---- janela: minimizar / maximizar (a base fica no lugar, perto do bichinho)
    def _resize_anchored(self, w: int, h: int):
        bottom = self.y() + self.height()
        scr = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        w, h = min(w, g.width() - 20), min(h, g.height() - 20)
        self.setFixedSize(w, h)
        x = min(max(g.left(), self.x()), g.right() - w)
        self.move(x, min(max(g.top(), bottom - h), g.bottom() - h))

    def toggle_minimize(self):
        self._collapsed = not self._collapsed
        self.view.setVisible(not self._collapsed); self.composer_wrap.setVisible(not self._collapsed)
        self.min_b.setText("▭" if self._collapsed else "—"); self.min_b.setToolTip("Restaurar" if self._collapsed else "Minimizar")
        self._resize_anchored(*(self._size_min if self._collapsed else (self._size_big if self._big else self._size_n)))
        if not self._collapsed:
            self._render(); self.input.setFocus()

    def toggle_maximize(self):
        if self._collapsed:
            self.toggle_minimize()
        self._big = not self._big
        self.max_b.setText("❐" if self._big else "▢"); self.max_b.setToolTip("Restaurar tamanho" if self._big else "Maximizar")
        self._resize_anchored(*(self._size_big if self._big else self._size_n))
        self._render()

    # ---- entrada
    def _on_text(self):
        doc_h = int(self.input.document().size().height()) + 14
        self.input.setFixedHeight(max(40, min(doc_h, 120)))
        self.send_b.setEnabled(self.runner.busy or bool(self.input.toPlainText().strip()))

    def _send_or_stop(self):
        self.runner.cancel() if self.runner.busy else self._send()

    def _send(self):
        text = self.input.toPlainText().strip()
        if not text or self.runner.busy:
            return
        self.input.clear()
        self.messages.append({"role": "user", "text": text})
        self.messages.append({"role": "assistant", "parts": []})
        self._first = True; self._stick = True
        self.runner.ask(text)
        self._render()

    def new_chat(self):
        self.runner.reset(); self.messages.clear(); self.status = ""; self.sub.setText(""); self._render()

    # ---- eventos do claude
    def _cur(self):
        return self.messages[-1]["parts"] if self.messages and self.messages[-1]["role"] == "assistant" else None

    def _on_started(self):
        self.status = "Pensando…"
        self.send_b.setText("■"); self.send_b.setEnabled(True)
        self.typing_changed.emit("thinking")

    def _on_tool(self, text: str):
        parts = self._cur()
        if parts is not None:
            parts.append(("tool", text)); self.status = ""; self._schedule()

    def _on_delta(self, s: str):
        parts = self._cur()
        if parts is None:
            return
        if self._first:
            self._first = False; self.typing_changed.emit("typing")
        self.status = ""
        if parts and parts[-1][0] == "text":
            parts[-1] = ("text", parts[-1][1] + s)
        else:
            parts.append(("text", s))
        self._schedule()

    def _on_finished(self, ok: bool):
        self.status = "" if ok else "Interrompido"
        self.send_b.setText("↑"); self._on_text()
        if self.runner.session_id:
            self.sub.setText("sessão " + self.runner.session_id[:8])
        self._render()
        self.typing_changed.emit("idle" if ok else "error")

    # ---- desenho
    def _schedule(self):
        if not self._render_timer.isActive():
            self._render_timer.start()

    def _on_scroll(self, v):
        sb = self.view.verticalScrollBar()
        self._stick = v >= sb.maximum() - 24

    def _render(self):
        sb = self.view.verticalScrollBar(); pos = sb.value()
        self.view.setHtml(render.conversation_html(self.messages, self.status) if self.messages else render.welcome_html())
        sb.setValue(sb.maximum() if self._stick else pos)

    def show_near(self, x: int, y: int):
        scr = QApplication.screenAt(self.mapToGlobal(self.rect().center())) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        px = min(max(g.left(), x), g.right() - self.width())
        py = max(g.top(), y - self.height() - 8)
        self.move(px, py)
        self.show(); self.raise_(); self.activateWindow()
        if not self._collapsed:
            self.input.setFocus()
