"""Line icons drawn in code (Windows 11 / Fluent style).

Icons are monochrome and take the text color of the current theme, so they
work in light and dark mode. They are designed on a 24 x 24 grid with a 1.6 px
stroke and rendered at several sizes (crisp at any display scaling).
"""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QIcon,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
)

STROKE = 1.6
_SIZES = (16, 20, 24, 32, 40, 48)

Draw = Callable[[QPainter, QColor], None]


def _pen(color: QColor, width: float = STROKE) -> QPen:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _line_path(*points: tuple[float, float]) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for x, y in points[1:]:
        path.lineTo(x, y)
    return path


def _stroke(p: QPainter, c: QColor, path: QPainterPath, width: float = STROKE) -> None:
    p.setPen(_pen(c, width))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)


def _outline(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.setBrush(Qt.BrushStyle.NoBrush)


# --- from the reference set -------------------------------------------------------------


def _check(p: QPainter, c: QColor) -> None:
    _stroke(p, c, _line_path((5, 12.5), (10, 17.5), (19.5, 7)), 2)


def _close(p: QPainter, c: QColor) -> None:
    _stroke(p, c, _line_path((6.5, 6.5), (17.5, 17.5)))
    _stroke(p, c, _line_path((17.5, 6.5), (6.5, 17.5)))


def _delete(p: QPainter, c: QColor) -> None:
    _stroke(p, c, _line_path((4, 6.5), (20, 6.5)))
    _stroke(p, c, _line_path((9, 6.5), (9, 4.5), (15, 4.5), (15, 6.5)))
    _stroke(p, c, _line_path((6, 6.5), (7, 19), (7.3, 20), (16.7, 20), (17, 19), (18, 6.5)))
    _stroke(p, c, _line_path((10, 10.5), (10, 16)))
    _stroke(p, c, _line_path((14, 10.5), (14, 16)))


def _copy(p: QPainter, c: QColor) -> None:
    _outline(p, c)
    p.drawRoundedRect(QRectF(8.5, 8.5, 12, 12), 2.5, 2.5)
    path = QPainterPath(QPointF(15.5, 5.5))
    path.quadTo(QPointF(15.5, 3.5), QPointF(13.5, 3.5))
    path.lineTo(5.5, 3.5)
    path.quadTo(QPointF(3.5, 3.5), QPointF(3.5, 5.5))
    path.lineTo(3.5, 13.5)
    path.quadTo(QPointF(3.5, 15.5), QPointF(5.5, 15.5))
    _stroke(p, c, path)


def _fit(p: QPainter, c: QColor) -> None:
    corners = (
        ((3.5, 8.5), (0, -5)),
        ((15.5, 3.5), (5, 0)),
        ((20.5, 15.5), (0, 5)),
        ((8.5, 20.5), (-5, 0)),
    )
    for (x, y), (dx, dy) in corners:
        if dx:
            _stroke(p, c, _line_path((x, y), (x + dx, y), (x + dx, y + (5 if y < 12 else -5))))
        else:
            _stroke(p, c, _line_path((x, y), (x, y + dy), (x + (5 if x < 12 else -5), y + dy)))


def _actual(p: QPainter, c: QColor) -> None:
    font = QFont()
    font.setPixelSize(10)
    font.setWeight(QFont.Weight.DemiBold)
    p.setFont(font)
    _outline(p, c)
    p.drawRoundedRect(QRectF(2.5, 5, 19, 14), 3, 3)
    p.setPen(c)
    p.drawText(QRectF(0, 0.5, 24, 24), Qt.AlignmentFlag.AlignCenter, "1:1")


def _save(p: QPainter, c: QColor) -> None:
    path = _line_path((16, 3.5), (20.5, 8), (20.5, 18.5))
    path.quadTo(QPointF(20.5, 20.5), QPointF(18.5, 20.5))
    path.lineTo(5.5, 20.5)
    path.quadTo(QPointF(3.5, 20.5), QPointF(3.5, 18.5))
    path.lineTo(3.5, 5.5)
    path.quadTo(QPointF(3.5, 3.5), QPointF(5.5, 3.5))
    path.closeSubpath()
    _stroke(p, c, path)
    _stroke(p, c, _line_path((7.5, 3.5), (7.5, 8), (14.5, 8)))
    _stroke(p, c, _line_path((7.5, 20.5), (7.5, 14), (16.5, 14), (16.5, 20.5)))


def _search(p: QPainter, c: QColor) -> None:
    _outline(p, c)
    p.drawEllipse(QRectF(3.5, 3.5, 12, 12))
    _stroke(p, c, _line_path((14, 14), (20.5, 20.5)))


def _settings(p: QPainter, c: QColor) -> None:
    _outline(p, c)
    p.drawEllipse(QRectF(9, 9, 6, 6))
    path = QPainterPath()
    for i in range(16):
        angle = math.pi * 2 * i / 16
        r = 9 if i % 2 == 0 else 7
        point = QPointF(12 + math.cos(angle) * r, 12 + math.sin(angle) * r)
        if i == 0:
            path.moveTo(point)
        else:
            path.lineTo(point)
    path.closeSubpath()
    _stroke(p, c, path)


def _pin(p: QPainter, c: QColor) -> None:
    _stroke(p, c, _line_path((9, 3.5), (15, 3.5)))
    _stroke(p, c, _line_path((10, 3.5), (10, 9), (6.5, 13.5), (17.5, 13.5), (14, 9), (14, 3.5)))
    _stroke(p, c, _line_path((12, 13.5), (12, 20.5)))


# --- added for this app (same grid and stroke) ------- ---------------------------------


def _unpin(p: QPainter, c: QColor) -> None:
    _pin(p, c)
    _stroke(p, c, _line_path((4, 4), (20, 20)))


def _document(p: QPainter, c: QColor) -> None:
    _stroke(
        p,
        c,
        _line_path(
            (14, 3.5),
            (6, 3.5),
            (5.5, 4),
            (5.5, 20),
            (6, 20.5),
            (18, 20.5),
            (18.5, 20),
            (18.5, 8),
            (14, 3.5),
        ),
    )
    _stroke(p, c, _line_path((14, 3.5), (14, 8), (18.5, 8)))
    _stroke(p, c, _line_path((8.5, 12), (15.5, 12)))
    _stroke(p, c, _line_path((8.5, 15), (15.5, 15)))
    _stroke(p, c, _line_path((8.5, 18), (12.5, 18)))


def _link(p: QPainter, c: QColor) -> None:
    for angle in (0, 180):
        p.save()
        p.translate(12, 12)
        p.rotate(-45 + angle)
        _outline(p, c)
        p.drawRoundedRect(QRectF(0.8, -3.2, 9, 6.4), 3.2, 3.2)
        p.restore()
    p.save()
    p.translate(12, 12)
    p.rotate(-45)
    _stroke(p, c, _line_path((-3.2, 0), (3.2, 0)))
    p.restore()


def _image(p: QPainter, c: QColor) -> None:
    _outline(p, c)
    p.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2.5, 2.5)
    p.drawEllipse(QRectF(7, 7.8, 3.4, 3.4))
    _stroke(p, c, _line_path((3.8, 17.5), (9.5, 12.5), (13, 15.5), (16, 13), (20.2, 16.8)))


def _details(p: QPainter, c: QColor) -> None:
    _outline(p, c)
    p.drawEllipse(QRectF(3.5, 3.5, 17, 17))
    _stroke(p, c, _line_path((12, 11), (12, 16.5)))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawEllipse(QRectF(11.05, 7.05, 1.9, 1.9))


def _paste(p: QPainter, c: QColor) -> None:
    # Clipboard with a document
    path = _line_path((8.5, 5.5), (6, 5.5))
    path.quadTo(QPointF(4.5, 5.5), QPointF(4.5, 7))
    path.lineTo(4.5, 19)
    path.quadTo(QPointF(4.5, 20.5), QPointF(6, 20.5))
    path.lineTo(18, 20.5)
    path.quadTo(QPointF(19.5, 20.5), QPointF(19.5, 19))
    path.lineTo(19.5, 7)
    path.quadTo(QPointF(19.5, 5.5), QPointF(18, 5.5))
    path.lineTo(15.5, 5.5)
    _stroke(p, c, path)
    _outline(p, c)
    p.drawRoundedRect(QRectF(8.5, 3.5, 7, 4), 1.5, 1.5)
    _stroke(p, c, _line_path((8.5, 12), (15.5, 12)))
    _stroke(p, c, _line_path((8.5, 15.5), (13.5, 15.5)))


def _zoom(p: QPainter, c: QColor, zoom_in: bool) -> None:
    _search(p, c)
    _stroke(p, c, _line_path((7, 9.5), (12, 9.5)))
    if zoom_in:
        _stroke(p, c, _line_path((9.5, 7), (9.5, 12)))


def _pause(p: QPainter, c: QColor) -> None:
    _outline(p, c)
    p.drawRoundedRect(QRectF(6.5, 4.5, 3.5, 15), 1.2, 1.2)
    p.drawRoundedRect(QRectF(14, 4.5, 3.5, 15), 1.2, 1.2)


def _play(p: QPainter, c: QColor) -> None:
    path = _line_path((7, 4.5), (19, 12), (7, 19.5))
    path.closeSubpath()
    _stroke(p, c, path)


def _clear(p: QPainter, c: QColor) -> None:
    # Broom
    _stroke(p, c, _line_path((19.5, 3.5), (12.5, 10.5)))
    path = _line_path((10.5, 9), (15, 13.5), (12.5, 20.5), (4.5, 20.5), (4, 17), (10.5, 9))
    _stroke(p, c, path)
    _stroke(p, c, _line_path((8, 20.5), (9.5, 16.5)))


def _format(p: QPainter, c: QColor) -> None:
    # Letter A with an underline: formatted text
    _stroke(p, c, _line_path((6.5, 17), (12, 4), (17.5, 17)))
    _stroke(p, c, _line_path((8.5, 12.5), (15.5, 12.5)))
    _stroke(p, c, _line_path((5, 20.5), (19, 20.5)))


_DRAWERS: dict[str, Draw] = {
    "check": _check,
    "close": _close,
    "delete": _delete,
    "copy": _copy,
    "fit": _fit,
    "actual": _actual,
    "save": _save,
    "search": _search,
    "settings": _settings,
    "pin": _pin,
    "unpin": _unpin,
    "text": _document,
    "link": _link,
    "image": _image,
    "details": _details,
    "paste": _paste,
    "zoom_in": lambda p, c: _zoom(p, c, True),
    "zoom_out": lambda p, c: _zoom(p, c, False),
    "pause": _pause,
    "play": _play,
    "clear": _clear,
    "format": _format,
}

_cache: dict[tuple[str, str], QIcon] = {}


def ink() -> QColor:
    """The icon color of the current theme."""
    app = QGuiApplication.instance()
    if app is None:
        return QColor(32, 32, 32)
    return QGuiApplication.palette().color(QPalette.ColorRole.WindowText)


def icon(name: str, color: QColor | None = None) -> QIcon:
    """Icon `name` in `color` (default: the theme's text color)."""
    color = QColor(color) if color is not None else ink()
    key = (name, color.name(QColor.NameFormat.HexArgb))
    cached = _cache.get(key)
    if cached is not None:
        return cached
    result = QIcon()
    disabled = QColor(color)
    disabled.setAlphaF(color.alphaF() * 0.35)
    for size in _SIZES:
        for mode, tint in ((QIcon.Mode.Normal, color), (QIcon.Mode.Disabled, disabled)):
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            p = QPainter(pixmap)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            p.scale(size / 24, size / 24)
            _DRAWERS[name](p, tint)
            p.end()
            result.addPixmap(pixmap, mode)
    _cache[key] = result
    return result


def names() -> tuple[str, ...]:
    return tuple(_DRAWERS)
