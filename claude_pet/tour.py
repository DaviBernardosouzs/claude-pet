"""Tour de primeira vez: um cartao ao lado do que esta sendo explicado, com um anel em volta e os botoes Voltar, Proximo e Pular."""
from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QStyle, QStyleOption, QVBoxLayout, QWidget

from . import render

STEPS = [
    # (alvo, titulo, texto)
    ("pet", "Oi! Eu sou o claude-pet", "Moro na borda da sua tela e acompanho o seu Claude Code. Vou te mostrar o essencial em 1 minuto."),
    ("pet", "Arraste, clique, aperte", "Arraste-me para onde quiser (solte no alto e eu desço de paraquedas). Clique em mim para abrir o chat. Botão direito abre o meu menu."),
    ("chat", "Um Claude Code de verdade", "Este chat é o seu Claude Code, com a sua conta e o seu plano. As conversas aparecem no histórico normal dele (claude --resume)."),
    ("chips", "Modelo, Chrome, aprovação e PC", "Troque o modelo, ligue o Claude in Chrome, escolha o modo de aprovação, deixe o Claude usar o PC (sempre com o seu Sim) ou capture uma região da tela."),
    ("input", "A caixa de texto", "Enter envia. Ctrl+Enter roda em segundo plano. Ctrl+V cola imagem ou arquivo. Digite ! para rodar um comando e / para os seus prompts. A ✨ melhora o prompt gastando pouquíssimos tokens."),
    ("menu", "Tudo o mais fica no ☰", "Conversas recentes, agentes e agendamentos, projetos, plugins, conexões (MCPs), economia de tokens e o painel de produtividade."),
    ("pet", "Eu aviso quando importa", "Quando o Claude pedir permissão, acendo uma caixa com Sim ou Não. Comandos perigosos nunca têm o botão Sim: esses só no terminal."),
    ("pet", "Solte coisas em cima de mim", "Arraste um arquivo, uma pasta, um print, um texto ou um link para cima de mim e eu abro o chat com o anexo e botões como Explicar e Resumir."),
    ("pet", "Deixe com a sua cara", "Botão direito > Tema da interface: Escuro, Claro, Meia-noite, Floresta, Rosa ou Grafite. Também dá para escolher quando eu abro e se eu sigo o mouse."),
    ("pet", "Pronto!", "É isso. Para rever, é só clicar com o botão direito em mim e escolher Rever o tour."),
]

class Ring(QWidget):
    """Anel em volta do alvo: deixa o mouse passar e pulsa de leve."""
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.t = 0; self.timer = QTimer(self); self.timer.timeout.connect(self._pulse); self.timer.start(40)

    def target(self, r: QRect):
        self.setGeometry(r.adjusted(-12, -12, 12, 12)); self.show(); self.raise_()

    def _pulse(self):
        self.t = (self.t + 1) % 50; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = abs(self.t - 25) / 25.0
        col = QColor(render.ACCENT); col.setAlpha(int(120 + 120 * k))
        p.setPen(QPen(col, 2.5)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(5 - 3 * k, 5 - 3 * k, -5 + 3 * k, -5 + 3 * k), 16, 16)

class Tour(QFrame):
    def __init__(self, pet):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.pet = pet; self.i = 0; self.setObjectName("tour"); self.setFixedWidth(360)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.ring = Ring()
        self.setStyleSheet(f"""
            QFrame#tour {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:18px; }}
            QLabel#tt {{ color:{render.TEXT}; font-family:Inter; font-size:15px; font-weight:700; background:transparent; }}
            QLabel#tx {{ color:{render.SOFT}; font-family:Inter; font-size:12.5px; background:transparent; }}
            QLabel#dots {{ color:{render.ACCENT}; font-size:11px; letter-spacing:2px; background:transparent; }}
            QPushButton#next {{ background:{render.ACCENT}; color:#fff; border:none; border-radius:10px; padding:8px 16px; font-family:Inter; font-size:12px; font-weight:700; }}
            QPushButton#next:hover {{ background:{render.C('#e8896a')}; }}
            QPushButton#back {{ background:transparent; color:{render.SOFT}; border:1px solid {render.BORDER}; border-radius:10px; padding:7px 14px; font-family:Inter; font-size:12px; }}
            QPushButton#back:hover {{ border-color:{render.ACCENT}; color:{render.TEXT}; }}
            QPushButton#skip {{ background:transparent; color:{render.MUTED}; border:none; font-family:Inter; font-size:11px; }}
            QPushButton#skip:hover {{ color:{render.TEXT}; }}
        """)
        lay = QVBoxLayout(self); lay.setContentsMargins(20, 18, 20, 16); lay.setSpacing(8)
        self.dots = QLabel(); self.dots.setObjectName("dots")
        self.title = QLabel(); self.title.setObjectName("tt"); self.title.setWordWrap(True)
        self.text = QLabel(); self.text.setObjectName("tx"); self.text.setWordWrap(True)
        row = QHBoxLayout(); row.setSpacing(8)
        self.skip_b = QPushButton("Pular o tour"); self.skip_b.setObjectName("skip")
        self.back_b = QPushButton("Voltar"); self.back_b.setObjectName("back")
        self.next_b = QPushButton("Próximo"); self.next_b.setObjectName("next")
        for b in (self.skip_b, self.back_b, self.next_b):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.skip_b); row.addStretch(); row.addWidget(self.back_b); row.addWidget(self.next_b)
        lay.addWidget(self.dots); lay.addWidget(self.title); lay.addWidget(self.text); lay.addSpacing(6); lay.addLayout(row)
        self.skip_b.clicked.connect(self.finish); self.back_b.clicked.connect(lambda: self.go(self.i - 1)); self.next_b.clicked.connect(self.advance)

    def paintEvent(self, e):
        opt = QStyleOption(); opt.initFrom(self); p = QPainter(self)           # janela translucida: desenha o fundo arredondado do QSS
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    # ---- fluxo ----
    def start(self):
        self.pet.tour = True                                  # o bichinho para de andar enquanto o tour roda
        self._pinned = getattr(self.pet.chat, "_pinned", False); self.pet.chat._pinned = True      # clicar no cartao nao minimiza o chat
        self.go(0)

    def advance(self):
        self.finish() if self.i >= len(STEPS) - 1 else self.go(self.i + 1)

    def go(self, i: int):
        self.i = max(0, min(i, len(STEPS) - 1))
        target, title, text = STEPS[self.i]
        if target in ("chat", "chips", "input", "menu") and not self.pet.chat.isVisible():
            self.pet.chat.show_near(self.pet.x_center() - 220, self.pet.y())
        elif target == "pet" and self.pet.chat.isVisible() and self.i > 0 and STEPS[max(0, self.i - 1)][0] in ("chat", "chips", "input", "menu") and self.i >= 6:
            self.pet.chat.hide()
        if self.i == 0:
            self.pet.set_mode("chat", "greeting", 4000)
        self.dots.setText("  ".join("●" if k == self.i else "○" for k in range(len(STEPS))))
        self.title.setText(title); self.text.setText(text)
        self.back_b.setVisible(self.i > 0); self.next_b.setText("Começar a usar" if self.i == len(STEPS) - 1 else "Próximo")
        self.skip_b.setVisible(self.i < len(STEPS) - 1)
        self.adjustSize(); QTimer.singleShot(60, lambda: self._place(target))

    def rect_of(self, target: str) -> QRect:
        if target == "pet":
            return self.pet.frameGeometry()
        return self.pet.chat.tour_rects().get(target, self.pet.chat.frameGeometry())

    def _place(self, target: str):
        r = self.rect_of(target); self.ring.target(r)
        scr = QApplication.screenAt(r.center()) or QApplication.primaryScreen(); g = scr.availableGeometry()
        w, h = self.width(), self.sizeHint().height(); self.setFixedHeight(h)
        if target in ("chat", "chips", "input", "menu"):                    # ao lado do chat, para nao cobrir o que esta sendo explicado
            x = r.right() + 18 if r.right() + 18 + w <= g.right() else (r.left() - w - 18 if r.left() - w - 18 >= g.left() else g.right() - w - 8)
            cr = self.pet.chat.frameGeometry()
            if target == "chat":
                x = cr.right() + 18 if cr.right() + 18 + w <= g.right() else max(g.left() + 8, cr.left() - w - 18)
            y = min(max(g.top() + 8, r.center().y() - h // 2), g.bottom() - h - 8)
            if r.left() < x < r.right():                                  # sem espaco ao lado: vai por baixo ou por cima
                y = r.bottom() + 16 if r.bottom() + 16 + h <= g.bottom() else r.top() - h - 16
        else:
            x = r.center().x() - w // 2
            y = r.top() - h - 22 if r.top() - h - 22 >= g.top() else r.bottom() + 22
        self.move(int(min(max(g.left() + 8, x), g.right() - w - 8)), int(min(max(g.top() + 8, y), g.bottom() - h - 8)))
        self.show(); self.raise_(); self.ring.raise_(); self.next_b.setFocus()

    def finish(self):
        self.pet.tour = False; self.pet.chat._pinned = getattr(self, "_pinned", False)
        self.pet.settings.tour_done = True; self.pet.settings.save()
        self.ring.timer.stop(); self.ring.close(); self.close()
        self.pet.chat.hide(); self.pet.set_mode("idle", "happy", 2500)
        self.pet.bubble.say("Bom uso! Estou por aqui.", 3500)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Right):
            self.advance()
        elif k == Qt.Key.Key_Left:
            self.go(self.i - 1)
        elif k == Qt.Key.Key_Escape:
            self.finish()
        else:
            super().keyPressEvent(e)
