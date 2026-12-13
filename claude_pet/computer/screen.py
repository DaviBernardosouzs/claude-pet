"""Captura de tela (Spectacle) reduzida para o modelo: menos pixels = menos tokens."""
import base64, os, shutil, subprocess, sys, tempfile

MAX_EDGE = int(os.environ.get("CLAUDE_PET_SHOT_MAX", "1280"))

def scale_for(w: int, h: int, max_edge: int = MAX_EDGE) -> float:
    """Fator para reduzir (<= 1). A imagem que o modelo ve tem o lado maior em ate max_edge pixels."""
    return min(1.0, max_edge / max(w, h))

def to_physical(x: float, y: float, scale: float) -> tuple:
    """Coordenada na imagem que o modelo viu -> pixel real da tela."""
    return x / scale, y / scale

def _capture():
    """Print da tela inteira: Spectacle (Linux/KDE), screencapture (macOS) ou o proprio Qt (Windows)."""
    from PySide6.QtGui import QGuiApplication, QImage
    if sys.platform.startswith("win"):
        app = QGuiApplication.instance() or QGuiApplication([])
        scr = QGuiApplication.primaryScreen()
        return scr.grabWindow(0).toImage()
    tool = ["screencapture", "-x", "-t", "png"] if sys.platform == "darwin" else ["spectacle", "-b", "-n", "-f", "-o"]
    if not shutil.which(tool[0]):
        raise RuntimeError(f"{tool[0]} nao encontrado")
    fd, path = tempfile.mkstemp(suffix=".png", prefix="claude-pet-shot-"); os.close(fd)
    try:
        subprocess.run(tool + [path], capture_output=True, timeout=20)
        return QImage(path)
    finally:
        try: os.unlink(path)
        except OSError: pass

def grab() -> tuple:
    """-> (png_reduzido_bytes, largura_vista, altura_vista, largura_real, altura_real, escala)"""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QImage
    fake = os.environ.get("CLAUDE_PET_FAKE_SCREEN")
    if fake:
        img = QImage(fake)
    else:
        img = _capture()
    if img.isNull():
        raise RuntimeError("nao consegui capturar a tela")
    pw, ph = img.width(), img.height()
    sc = scale_for(pw, ph)
    small = img if sc >= 1 else img.scaled(int(pw * sc), int(ph * sc), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.OpenModeFlag.WriteOnly); small.save(buf, "PNG")
    return bytes(ba), small.width(), small.height(), pw, ph, sc

def b64(png: bytes) -> str:
    return base64.b64encode(png).decode()
