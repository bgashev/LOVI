"""Линейные значки ленты в сетке 24×24: путь SVG, цвет и размер задаются при рисовании."""
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "back": '<path d="M15 5l-7 7 7 7"/>',
    "b": '<path d="M7 5h6a3.5 3.5 0 010 7H7zM7 12h7a3.5 3.5 0 010 7H7z"/>',
    "i": '<path d="M10 5h8M6 19h8M14 5l-4 14"/>',
    "u": '<path d="M7 4v7a5 5 0 0010 0V4M5 20h14"/>',
    "s": '<path d="M5 12h14M16 6.5C15 5 13.6 4.5 12 4.5 9.5 4.5 8 6 8 7.7c0 4 8 2.6 8 7 0 1.8-1.7 3.3-4.2 3.3-2 0-3.5-.8-4.3-2.3"/>',
    "sup": '<path d="M4 7l8 10M12 7l-8 10"/><path d="M16 4h4l-4 5h4"/>',
    "sub": '<path d="M4 7l8 10M12 7l-8 10"/><path d="M16 15h4l-4 5h4"/>',
    "al": '<path d="M4 6h16M4 10h10M4 14h16M4 18h10"/>',
    "ac": '<path d="M4 6h16M7 10h10M4 14h16M7 18h10"/>',
    "ar": '<path d="M4 6h16M10 10h10M4 14h16M10 18h10"/>',
    "aj": '<path d="M4 6h16M4 10h16M4 14h16M4 18h16"/>',
    "ul": '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>',
    "ol": '<path d="M10 6h10M10 12h10M10 18h10M4 5h1v4M4 9h2M4 15h2l-2 3h2"/>',
    "ind": '<path d="M4 6h16M10 10h10M10 14h10M4 18h16M4 10l3 2-3 2"/>',
    "out": '<path d="M4 6h16M10 10h10M10 14h10M4 18h16M7 10l-3 2 3 2"/>',
    "undo": '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 010 12h-3"/>',
    "redo": '<path d="M15 14l5-5-5-5"/><path d="M20 9H10a6 6 0 000 12h3"/>',
    "cut": '<circle cx="6" cy="7" r="3"/><circle cx="6" cy="17" r="3"/><path d="M8.5 8.5L20 19M8.5 15.5L20 5"/>',
    "copy": '<rect x="8" y="8" width="12" height="12" rx="3"/><path d="M16 8V6a2 2 0 00-2-2H6a2 2 0 00-2 2v8a2 2 0 002 2h2"/>',
    "paste": '<rect x="5" y="4" width="14" height="17" rx="3"/><path d="M9 4V3h6v1M9 10h6M9 14h4"/>',
    "brush": '<path d="M18 3l3 3-9 9-3-3z"/><path d="M9 12c-3 0-4 2-4 4s-2 3-2 3 4 1 6-1c1.5-1.5 1-3 1-3"/>',
    "tbl": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M3 15h18M9 5v14M15 5v14"/>',
    "img": '<rect x="3" y="5" width="18" height="14" rx="3"/><circle cx="9" cy="10" r="1.6"/><path d="M21 16l-5-5-9 8"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3"/>',
    "spark": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 16l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z"/>',
    "find": '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4-4"/>',
    "rep": '<path d="M4 8h12l-3-3M20 16H8l3 3"/>',
    "tpl": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
    "save": '<path d="M5 12l4 4 10-10"/>',
    "share": '<path d="M12 3v12"/><path d="M7 8l5-5 5 5"/><path d="M5 14v5h14v-5"/>',
    "pdf": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M9 14h6M9 17h4"/>',
    "color": '<path d="M8 16l4-12 4 12M9.5 12h5"/>',
    "hl": '<path d="M15 4l5 5-8 8H7v-5z"/>',
    "clear": '<path d="M6 4h12M12 4L9 20M4 20l16-16"/>',
    "case": '<path d="M3 17l4-10 4 10M4.5 14h5"/><path d="M14 13a3 3 0 106 0v4M20 10v7"/>',
    "spc": '<path d="M9 6h11M9 12h11M9 18h11M4 4v16M2 6l2-2 2 2M2 18l2 2 2-2"/>',
    "quote": '<path d="M7 7h4v5c0 3-2 5-4 5M14 7h4v5c0 3-2 5-4 5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "open": '<path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>',
    "print": '<path d="M7 9V3h10v6"/><rect x="3" y="9" width="18" height="8" rx="2"/><path d="M7 14h10v7H7z"/>',
    "rows": '<path d="M3 6h18M3 12h18M3 18h18"/>',
    "pb": '<path d="M4 4v5h16V4M4 20v-5h16v5"/><path d="M2 12h3M8 12h3M13 12h3M19 12h3"/>',
    "hr": '<path d="M3 12h18"/>',
    "link": '<path d="M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1"/>',
    "omega": '<path d="M5 19h4v-2a6 6 0 116 0v2h4"/>',
    "dt": '<rect x="4" y="5" width="16" height="15" rx="3"/><path d="M4 10h16M9 3v4M15 3v4"/>',
    "emoji": '<circle cx="12" cy="12" r="9"/><path d="M8.5 14.5c1.5 2 5.5 2 7 0M9 9.5h.01M15 9.5h.01"/>',
    "qr": '<rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><path d="M14 14h2v2M20 14v6h-6M17 17v3"/>',
    "cover": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 10h8M9 13h6"/>',
    "x": '<path d="M6 6l12 12M18 6L6 18"/>',
    "down": '<path d="M6 9l6 6 6-6"/>',
    "zoom": '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4-4M11 8v6M8 11h6"/>',
    "count": '<path d="M5 7h4M7 5v14M13 9l3-3v13M20 19h-5"/>',
    "lang": '<path d="M4 5h9M8.5 3v2M6 5c1 4 4 7 7 8M11 5c-1 4-4 7-7 8"/><path d="M13 21l4-9 4 9M14.5 18h5"/>',
    "focus": '<path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "dn": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "margin": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 3v18M16 3v18M4 7h16M4 17h16" stroke-dasharray="1.5 2"/>',
    "orient": '<rect x="3" y="7" width="13" height="10" rx="2"/><path d="M18 4a4 4 0 013 4M21 8l-1.5-1M21 8l1-1.6"/>',
    "paper": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M9 12h6M9 16h4"/>',
    "nav": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M5.5 8h1.5M5.5 11h1.5M5.5 14h1.5"/>',
    "head": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M7 7h10" stroke-width="2.6"/><path d="M7 12h10M7 15h7" opacity=".5"/>',
    "foot": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M7 17h10" stroke-width="2.6"/><path d="M7 8h10M7 11h7" opacity=".5"/>',
    "num": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M11 14.5l1.5-1.5V18"/>',
    "rowup": '<rect x="3" y="11" width="18" height="9" rx="2"/><path d="M3 15.5h18M12 3v5M9.5 5.5h5"/>',
    "rowdn": '<rect x="3" y="4" width="18" height="9" rx="2"/><path d="M3 8.5h18M12 16v5M9.5 18.5h5"/>',
    "colle": '<rect x="11" y="3" width="9" height="18" rx="2"/><path d="M15.5 3v18M3 12h5M5.5 9.5v5"/>',
    "colri": '<rect x="4" y="3" width="9" height="18" rx="2"/><path d="M8.5 3v18M16 12h5M18.5 9.5v5"/>',
    "merge": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 12h10M9 9.5L6.5 12 9 14.5M15 9.5l2.5 2.5-2.5 2.5"/>',
    "split": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M12 5v14M5 12h4M19 12h-4"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    "fillc": '<path d="M5 11l7-7 7 7-7 7z"/><path d="M19 15c1 1.5 1.5 2.4 1.5 3a1.5 1.5 0 01-3 0c0-.6.5-1.5 1.5-3z"/>',
    "fn": '<path d="M14 4h-2a3 3 0 00-3 3v13M6 11h7"/><path d="M15 13l5 6M20 13l-5 6"/>',
    "sum": '<path d="M18 5H6l6 7-6 7h12"/>',
    "sortup": '<path d="M7 4v16M4 7l3-3 3 3"/><path d="M13 6h7M13 11h5M13 16h3"/>',
    "sortdn": '<path d="M7 4v16M4 17l3 3 3-3"/><path d="M13 6h3M13 11h5M13 16h7"/>',
    "filter": '<path d="M4 5h16l-6 7.5V19l-4 2v-8.5z"/>',
    "chart": '<path d="M4 20V4M4 20h16"/><rect x="7" y="12" width="3" height="5" rx="1"/><rect x="12" y="8" width="3" height="9" rx="1"/><rect x="17" y="10" width="3" height="7" rx="1"/>',
    "freeze": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 3v18" stroke-width="2.6"/>',
    "wrap": '<path d="M4 6h16M4 12h13a3 3 0 010 6h-4M4 18h5M14 16l-2 2 2 2"/>',
    "pct": '<path d="M19 5L5 19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>',
    "money": '<path d="M6 5h12M6 9.5h12M12 9.5V20"/>',
    "dec": '<path d="M4 17h.01M8 9a3 3 0 016 0v6a3 3 0 01-6 0zM17 9v9"/>',
    "border": '<rect x="4" y="4" width="16" height="16" rx="1" stroke-width="2.4"/><path d="M12 4v16M4 12h16" opacity=".45"/>',
    "sheet": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14h18M9 4v16M15 4v16"/>',
    "csv": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 13h6M9 17h6"/>',
    "page": '<rect x="5" y="3" width="14" height="18" rx="2"/>',
    "rotate": '<path d="M20 12a8 8 0 11-2.3-5.6M20 4v4h-4"/>',
    "sign": '<path d="M3 17c3-1 4-7 6-7s1 6 3 6 3-4 5-4 2 2 4 2"/><path d="M3 21h18"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 018 0v4"/>',
    "shrink": '<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M10 14l-7 7"/>',
    "mark": '<path d="M5 19h14"/><path d="M14 4l5 5-8 8H6v-5z"/>',
    "pen": '<path d="M4 20l4-1 11-11-3-3L5 16z"/>',
    "textbox": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M8 9h8M12 9v7"/>',
    "note": '<path d="M5 4h14v12l-4 4H5z"/><path d="M15 20v-4h4"/>',
    "shape": '<rect x="3" y="3" width="9" height="9" rx="1.5"/><circle cx="16" cy="16" r="5"/>',
    "merge2": '<rect x="3" y="4" width="8" height="10" rx="1.5"/><rect x="13" y="10" width="8" height="10" rx="1.5"/><path d="M9 18h3M12 18l-1.5-1.5M12 18l-1.5 1.5"/>',
    "cut2": '<path d="M12 3v18" stroke-dasharray="2 2"/><rect x="3" y="5" width="6" height="14" rx="1.5"/><rect x="15" y="5" width="6" height="14" rx="1.5"/>',
    "wm": '<path d="M6 3h8l4 4v14H6z"/><path d="M9 16l6-6" opacity=".55" stroke-width="2.6"/>',
    "play": '<path d="M7 4.5v15l12.5-7.5z"/>',
    "pause": '<path d="M8 5v14M16 5v14" stroke-width="2.6"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    "rec": '<circle cx="12" cy="12" r="6"/>',
    "loop": '<path d="M17 2l3 3-3 3"/><path d="M4 11V9a4 4 0 014-4h12M7 22l-3-3 3-3"/><path d="M20 13v2a4 4 0 01-4 4H4"/>',
    "wave": '<path d="M3 12h2M7 8v8M11 5v14M15 9v6M19 7v10M21 12h0"/>',
    "fx": '<path d="M13 4h-2a3 3 0 00-3 3v13M5 11h7"/><path d="M15 12l5 7M20 12l-5 7"/>',
    "knob": '<circle cx="12" cy="13" r="7"/><path d="M12 13l3-4M5 6l1.5 1.5M19 6l-1.5 1.5M12 3v2"/>',
    "mixer": '<path d="M6 4v16M12 4v16M18 4v16"/><rect x="4" y="13" width="4" height="3" rx="1"/><rect x="10" y="7" width="4" height="3" rx="1"/><rect x="16" y="15" width="4" height="3" rx="1"/>',
    "metro": '<path d="M9 3h6l3 18H6z"/><path d="M12 14l5-8"/>',
    "magnet": '<path d="M6 4v8a6 6 0 0012 0V4h-4v8a2 2 0 01-4 0V4z"/>',
    "mute": '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M17 9l4 6M21 9l-4 6"/>',
    "solo": '<path d="M15 8a3.5 3.5 0 00-3-1.5c-2 0-3 1-3 2.5 0 3.5 6 2 6 5.5 0 1.5-1.4 2.5-3 2.5a3.6 3.6 0 01-3.2-1.8"/>',
    "headph": '<path d="M4 15v-3a8 8 0 0116 0v3"/><rect x="3" y="14" width="4" height="6" rx="1.5"/><rect x="17" y="14" width="4" height="6" rx="1.5"/>',
    "split3": '<path d="M12 3v18M3 12h4M17 12h4"/><path d="M9 9l3 3-3 3M15 9l-3 3 3 3"/>',
    "fadein": '<path d="M3 20L21 4v16z"/>',
    "fadeout": '<path d="M3 4l18 16H3z"/>',
    "gain": '<path d="M4 20h16M4 20L20 6v14"/>',
    "tune": '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
    "noise": '<path d="M3 12h2l2-5 3 10 3-12 3 12 2-5h3"/>',
    "export": '<path d="M12 15V3M7 8l5-5 5 5"/><path d="M5 13v6a2 2 0 002 2h10a2 2 0 002-2v-6"/>',
}

_cache = {}


def svg(name, colour, stroke=1.9):
    body = PATHS.get(name, "")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            f'stroke="{colour}" stroke-width="{stroke}" stroke-linecap="round" '
            f'stroke-linejoin="round">{body}</svg>')


def pixmap(name, colour, size, ratio=2.0):
    """Значок нужного цвета; готовые картинки кешируются."""
    colour = QColor(colour).name()
    key = (name, colour, size, ratio)
    if key not in _cache:
        pix = QPixmap(int(size * ratio), int(size * ratio))
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        QSvgRenderer(QByteArray(svg(name, colour).encode())).render(p, QRectF(0, 0, size * ratio, size * ratio))
        p.end()
        pix.setDevicePixelRatio(ratio)
        _cache[key] = pix
    return _cache[key]


def draw(p, name, rect, colour):
    """Значок прямо в rect: так он чёткий при любом масштабе экрана."""
    QSvgRenderer(QByteArray(svg(name, QColor(colour).name()).encode())).render(p, QRectF(rect))
