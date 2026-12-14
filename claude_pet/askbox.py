"""Caixa que o bichinho acende quando o Claude pede permissao: pergunta resumida + Sim / Nao."""
from PySide6.QtCore import QRect, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import render

TOTAL_MS = 55_000   # igual ao ASK_TIMEOUT do hook

class AskBox(QWidget):
    answered = Signal(str)     # 'allow' | 'deny' | '' (decidir no terminal)

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.ToolTip | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedWidth(320)
        self.danger = False
        self.left = TOTAL_MS
        self.setStyleSheet(f"""
            QLabel#who {{ color:{render.MUTED}; font-family:Inter; font-size:10px; font-weight:600; }}
            QLabel#q {{ color:{render.TEXT}; font-family:Inter; font-size:14px; font-weight:600; }}
            QLabel#d {{ color:{render.MUTED}; font-family:'JetBrains Mono','Noto Sans Mono',monospace; font-size:10px; }}
            QLabel#warn {{ color:#ff8a80; font-family:Inter; font-size:11px; font-weight:600; }}
            QPushButton {{ border-radius:11px; padding:7px 0; font-family:Inter; font-size:12px; font-weight:600; border:none; }}
            QPushButton#yes {{ background:{render.ACCENT}; color:#fff; }}
            QPushButton#yes:hover {{ background:#e8896a; }}
            QPushButton#no {{ background:#3a3936; color:{render.TEXT}; }}
            QPushButton#no:hover {{ background:#4a4945; }}
            QPushButton#always {{ background:transparent; color:{render.SOFT}; border:1px solid #4a4945; }}
            QPushButton#always:hover {{ color:{render.TEXT}; border-color:{render.ACCENT}; }}
            QPushButton#term {{ background:transparent; color:{render.MUTED}; border:1px solid #4a4945; }}
            QPushButton#term:hover {{ color:{render.TEXT}; border-color:{render.MUTED}; }}
            QPushButton#x {{ background:transparent; color:{render.MUTED}; font-size:12px; padding:0; }}
            QPushButton#x:hover {{ color:{render.TEXT}; }}""")
        self.who = QLabel(); self.who.setObjectName("who")
        self.x = QPushButton("✕"); self.x.setObjectName("x"); self.x.setFixedSize(22, 18); self.x.setToolTip("Decidir no terminal")
        self.q = QLabel(); self.q.setObjectName("q"); self.q.setWordWrap(True)
        self.d = QLabel(); self.d.setObjectName("d"); self.d.setWordWrap(True)
        self.warn = QLabel("⚠ Comando perigoso: decida no terminal"); self.warn.setObjectName("warn")
        self.yes = QPushButton("Sim"); self.yes.setObjectName("yes")
        self.no = QPushButton("Não"); self.no.setObjectName("no")
        self.term = QPushButton("Abrir o terminal"); self.term.setObjectName("term")
        self.always = QPushButton(); self.always.setObjectName("always")
        for b in (self.yes, self.no, self.term, self.x, self.always):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        top = QHBoxLayout(); top.addWidget(self.who, 1); top.addWidget(self.x)
        self.btns = QHBoxLayout(); self.btns.setSpacing(8)
        self.btns.addWidget(self.no, 1); self.btns.addWidget(self.yes, 1); self.btns.addWidget(self.term, 2)
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 12, 14, 16); lay.setSpacing(6)
        lay.addLayout(top); lay.addWidget(self.q); lay.addWidget(self.d); lay.addWidget(self.warn); lay.addSpacing(4); lay.addLayout(self.btns); lay.addWidget(self.always)
        self.yes.clicked.connect(lambda: self._done("allow"))
        self.no.clicked.connect(lambda: self._done("deny"))
        self.term.clicked.connect(lambda: self._done(""))
        self.always.clicked.connect(lambda: self._done("session"))
        self.x.clicked.connect(lambda: self._done(""))
        self.tick = QTimer(self, interval=100); self.tick.timeout.connect(self._tick)

    def ask(self, question: str, detail: str, danger: bool, project: str = "", always: str = ""):
        self.danger = danger; self.left = TOTAL_MS
        self.who.setText(f"CLAUDE PERGUNTA" + (f"  ·  {project.upper()}" if project else ""))
        self.q.setText(question); self.d.setText(detail); self.d.setVisible(bool(detail))
        self.warn.setVisible(danger); self.yes.setVisible(not danger); self.term.setVisible(danger)
        self.always.setVisible(bool(always) and not danger); self.always.setText(always); self.always.setToolTip("Vale só até fechar esta conversa; nada é gravado nos seus arquivos de configuração.")
        self.adjustSize(); self.show(); self.tick.start()
        self.update()

    def _tick(self):
        self.left -= 100
        if self.left <= 0:
            self._done("")           # sem resposta: volta para o terminal
        else:
            self.update()

    def _done(self, decision: str):
        self.tick.stop(); self.hide(); self.answered.emit(decision)

    def follow(self, pet_geo: QRect):
        scr = QApplication.screenAt(pet_geo.center()) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        x = pet_geo.center().x() - self.width() // 2
        y = pet_geo.top() + 24 - self.height()
        self.move(min(max(g.left(), x), g.right() - self.width()), max(g.top(), y))

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        edge = QColor("#d9534f") if self.danger else QColor(render.C("#3d3d3a"))
        p.setPen(QPen(edge, 1.5 if self.danger else 1)); p.setBrush(QColor(*render._rgb(render.BG), 250))
        p.drawRoundedRect(r, 18, 18)
        # barrinha de tempo (some em 55 s e a pergunta volta ao terminal)
        w = (r.width() - 36) * max(self.left, 0) / TOTAL_MS
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(render.C("#4a4945"))); p.drawRoundedRect(QRectF(18, r.bottom() - 7, r.width() - 36, 3), 1.5, 1.5)
        p.setBrush(QColor(render.ACCENT)); p.drawRoundedRect(QRectF(18, r.bottom() - 7, w, 3), 1.5, 1.5)
