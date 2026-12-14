"""Gera docs/mascote.gif: o mascote em cada estado (as animacoes reais do app), com legenda. Usa o Qt fora da tela e o ffmpeg para montar o GIF.

uso: python tools/make_gif.py [saida.gif]
"""
import os, pathlib, shutil, subprocess, sys, tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

from claude_pet import sprites

STATES = [("idle", "Parado, esperando você"), ("walking", "Andando pela tela"), ("thinking", "Claude pensando"), ("typing", "Claude escrevendo código"),
          ("computing", "Claude mexendo no PC"), ("reading", "Lendo arquivos"), ("done", "Tarefa pronta"), ("alert", "Precisa da sua aprovação"), ("asleep", "Dormindo")]
W, H, SCALE, FPS, SECONDS = 420, 340, 6, 12, 2.6
BG = QColor("#262624")

def render(name: str, caption: str, t_ms: float, index: int) -> QImage:
    img = QImage(W, H, QImage.Format.Format_RGB32); img.fill(BG)
    p = QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    anim = sprites.get(name)
    p.save(); p.translate((W - anim.w * SCALE) / 2, 16); anim.paint(p, t_ms, SCALE); p.restore()
    f = QFont("Inter", 15); f.setWeight(QFont.Weight.DemiBold); p.setFont(f); p.setPen(QColor("#faf9f5"))
    p.drawText(QRectF(0, H - 62, W, 28), Qt.AlignmentFlag.AlignCenter, caption)
    for i in range(len(STATES)):                                              # pontinhos de progresso
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#d97757" if i == index else "#4a4945")); p.drawEllipse(W / 2 - len(STATES) * 8 + i * 16 + 2, H - 24, 8, 8)
    p.end(); return img

def main(out: pathlib.Path):
    QGuiApplication([]); sprites.configure(accessory="none", shadow=True)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="gif-")); n = 0
    for i, (name, cap) in enumerate(STATES):
        for k in range(int(SECONDS * FPS)):
            render(name, cap, k * 1000 / FPS, i).save(str(tmp / f"f{n:04d}.png")); n += 1
    pal = tmp / "pal.png"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(tmp / "f%04d.png"), "-vf", "palettegen=max_colors=64", str(pal)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(tmp / "f%04d.png"), "-i", str(pal), "-lavfi", "paletteuse=dither=none", "-loop", "0", str(out)], check=True)
    shutil.rmtree(tmp, ignore_errors=True); print(out, f"{out.stat().st_size / 1024:.0f} KB", f"{n} quadros")

if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "mascote.gif")
