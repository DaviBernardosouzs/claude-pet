"""Icones de linha do painel (SVG, 24x24, tracos arredondados): nitidos em qualquer escala e na cor do tema. Substituem os emojis."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# cada valor: elementos SVG (stroke = cor atual). Os "fill" marcados usam currentColor.
P = {
    "search": '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.5-4.5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "more": '<circle cx="5" cy="12" r="1.5" fill="currentColor"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/><circle cx="19" cy="12" r="1.5" fill="currentColor"/>',
    "chevron-right": '<path d="M9 6l6 6-6 6"/>', "chevron-left": '<path d="M15 6l-6 6 6 6"/>', "chevron-down": '<path d="M6 9l6 6 6-6"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "book": '<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h11"/>',
    "bot": '<rect x="5" y="8" width="14" height="11" rx="3"/><path d="M12 8V5"/><circle cx="12" cy="4" r="1"/><path d="M9.5 13v2M14.5 13v2"/>',
    "blocks": '<rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/><rect x="4" y="4" width="7" height="7" rx="1.5"/><path d="M16.5 3l4 4-4 4-4-4z"/>',
    "plug": '<path d="M9 3v5M15 3v5"/><path d="M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v4"/>',
    "chart": '<path d="M5 20V10M12 20V4M19 20v-7"/>',
    "zap": '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6"/>',
    "pin": '<path d="M9 3h6l-1 6 3 3H7l3-3z"/><path d="M12 12v9"/>',
    "edit": '<path d="M4 20l4-1L19 8l-3-3L5 16z"/><path d="M14 7l3 3"/>',
    "camera": '<rect x="3" y="7" width="18" height="13" rx="3"/><path d="M8 7l1.5-3h5L16 7"/><circle cx="12" cy="13.5" r="3.5"/>',
    "pointer": '<path d="M5 3l14 7-6 2-2 6z"/>',
    "branch": '<circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="9" r="2"/><path d="M6 7v10M18 11v1a4 4 0 0 1-4 4H8"/>',
    "alert": '<path d="M12 3l10 17H2z"/><path d="M12 10v5M12 17.6v.4"/>',
    "review": '<rect x="4" y="4" width="16" height="16" rx="4"/><path d="M8.5 12.5l2.5 2.5 4.5-5"/>',
    "sparkle": '<path d="M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h8"/>',
    "send": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "terminal": '<path d="M4 6l6 6-6 6M12 18h8"/>',
    "refresh": '<path d="M20 11a8 8 0 1 0-2 6M20 5v6h-6"/>',
    "calendar": '<rect x="4" y="5" width="16" height="15" rx="3"/><path d="M4 10h16M9 3v4M15 3v4"/>',
    "play": '<path d="M7 4l13 8-13 8z"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    "pause": '<path d="M8 5v14M16 5v14"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>', "minimize": '<path d="M6 12h12"/>', "maximize": '<rect x="5" y="5" width="14" height="14" rx="3"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    "pet": '<rect x="4" y="6" width="16" height="12" rx="3"/><path d="M9 10v3M15 10v3M7 18v2M11 18v2M13 18v2M17 18v2"/>',
}

_cache: dict = {}

def pixmap(name: str, color: str = "#c2c0b6", size: int = 18, width: float = 1.8, dpr: float = 2.0) -> QPixmap:
    key = (name, color, size, width, dpr)
    if key in _cache:
        return _cache[key]
    body = P.get(name, P["more"])
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{width}" '
           f'stroke-linecap="round" stroke-linejoin="round" color="{color}">{body}</svg>')
    px = int(size * dpr)
    pm = QPixmap(px, px); pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing); QSvgRenderer(QByteArray(svg.encode())).render(p); p.end()
    pm.setDevicePixelRatio(dpr); _cache[key] = pm
    return pm

def icon(name: str, color: str = "#c2c0b6", size: int = 18, width: float = 1.8) -> QIcon:
    ic = QIcon()
    ic.addPixmap(pixmap(name, color, size, width))
    return ic
