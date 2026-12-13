"""Captura de uma regiao da tela: mostra o print congelado em tela cheia e voce arrasta o retangulo."""
import os, pathlib, time

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .quick import CACHE

class RegionPicker(QWidget):
    picked = Signal(object)          # QImage recortada (pixels reais da tela)
    cancelled = Signal()

    def __init__(self, shot: QImage):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.shot = shot; self.pm = QPixmap.fromImage(shot)
        self.screen_geo = None; self.a = self.b = None; self.setCursor(Qt.CursorShape.CrossCursor); self.setMouseTracking(True)

    def start(self):
        scr = QGuiApplication.primaryScreen(); self.screen_geo = scr.geometry(); self.setGeometry(scr.geometry()); self.showFullScreen(); self.raise_(); self.activateWindow(); self.setFocus()

    def rect_sel(self) -> QRect:
        if not (self.a and self.b):
            return QRect()
        return QRect(min(self.a.x(), self.b.x()), min(self.a.y(), self.b.y()), abs(self.a.x() - self.b.x()), abs(self.a.y() - self.b.y()))     # sem o +1 do QRect

    def img_rect(self) -> QRect:
        """Onde o print fica na janela. O gerenciador de janelas pode deslocar a janela (barra do painel), entao ancora na tela, nao na janela."""
        if self.screen_geo is None:
            return self.rect()
        return QRect(self.mapFromGlobal(self.screen_geo.topLeft()), self.screen_geo.size())

    def to_image(self, r: QRect) -> QImage:
        """Retangulo em coordenadas da janela -> recorte do print (que tem mais pixels quando a tela tem escala)."""
        ir = self.img_rect(); fx, fy = self.shot.width() / max(ir.width(), 1), self.shot.height() / max(ir.height(), 1)
        return self.shot.copy(QRect(int((r.x() - ir.x()) * fx), int((r.y() - ir.y()) * fy), max(int(r.width() * fx), 1), max(int(r.height() * fy), 1)))

    def paintEvent(self, _):
        p = QPainter(self); ir = self.img_rect(); p.drawPixmap(ir, self.pm)
        p.fillRect(self.rect(), QColor(0, 0, 0, 120))
        r = self.rect_sel()
        if r.isValid() and r.width() > 1:
            c = self.to_image(r)
            p.drawImage(r, c)
            p.setPen(QPen(QColor("#F0833A"), 2)); p.drawRect(r)
            p.setPen(QColor("white")); p.drawText(r.x() + 4, max(r.y() - 6, 14), f"{c.width()}×{c.height()}")
        else:
            p.setPen(QColor("white")); p.drawText(self.rect().adjusted(0, 24, 0, 0), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "Arraste para escolher a região · Esc cancela")

    def mousePressEvent(self, e):
        self.a = self.b = e.position().toPoint(); self.update()

    def mouseMoveEvent(self, e):
        if self.a is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.b = e.position().toPoint(); self.update()

    def mouseReleaseEvent(self, e):
        r = self.rect_sel(); self.close()
        if r.width() >= 6 and r.height() >= 6:
            self.picked.emit(self.to_image(r))
        else:
            self.cancelled.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close(); self.cancelled.emit()

def save_shot(img: QImage) -> pathlib.Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"tela-{time.strftime('%Y%m%d-%H%M%S')}.png"; img.save(str(f)); return f
