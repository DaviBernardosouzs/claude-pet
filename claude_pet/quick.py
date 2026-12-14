"""Transforma o que foi solto no bichinho (ou copiado) em um anexo para o chat."""
import os, pathlib, re, time
from PySide6.QtCore import QMimeData
from PySide6.QtGui import QImage

IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
MAX_TEXT = 12_000
CACHE = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "claude-pet"

def _size(n: int) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024

def _path(p: pathlib.Path):
    home = str(pathlib.Path.home())
    shown = str(p).replace(home, "~")
    if p.is_dir():
        n = sum(1 for _ in p.iterdir())
        return ("pasta", f"a pasta `{p}` (liste e leia o que for preciso)", p.name + "/", f"{n} itens · {shown}")
    if p.suffix.lower() in IMG_EXT:
        return ("imagem", f"a imagem `{p}` (abra com a ferramenta Read para ver)", p.name, f"imagem · {_size(p.stat().st_size)} · {shown}")
    return ("arquivo", f"o arquivo `{p}` (leia com a ferramenta Read)", p.name, f"{_size(p.stat().st_size)} · {shown}")

def from_mime(mime: QMimeData):
    """-> (kind, ref, label, sub) ou None"""
    if mime.hasUrls():
        for u in mime.urls():
            if u.isLocalFile() and pathlib.Path(u.toLocalFile()).exists():
                return _path(pathlib.Path(u.toLocalFile()))
            if u.scheme() in ("http", "https"):
                return ("link", f"a página {u.toString()} (abra e leia; use o Claude in Chrome se precisar)", u.host() or u.toString(), u.toString()[:80])
    if mime.hasImage():
        img = mime.imageData()
        if isinstance(img, QImage) and not img.isNull():
            CACHE.mkdir(parents=True, exist_ok=True)
            f = CACHE / f"clip-{time.strftime('%Y%m%d-%H%M%S')}.png"
            img.save(str(f))
            return ("imagem", f"a imagem `{f}` (abra com a ferramenta Read para ver)", "Imagem copiada", f"{img.width()}×{img.height()} px")
    if mime.hasText():
        t = mime.text().strip()
        if not t:
            return None
        from . import github
        gh = github.parse_ref(t) if len(t) < 400 and "\n" not in t else None
        if gh:
            return github.attachment(gh)
        if re.fullmatch(r"https?://\S+", t):
            return ("link", f"a página {t} (abra e leia; use o Claude in Chrome se precisar)", re.sub(r"^https?://", "", t)[:40], t[:80])
        p = pathlib.Path(os.path.expanduser(t))
        if "\n" not in t and len(t) < 300 and p.exists():
            return _path(p)
        cut = t[:MAX_TEXT] + ("\n[…cortado]" if len(t) > MAX_TEXT else "")
        first = " ".join(t.split())[:44]
        return ("texto", f"o texto abaixo:\n\n```\n{cut}\n```", first + ("…" if len(t) > 44 else ""), f"texto · {len(t)} caracteres")
    return None
