"""App and tray icons drawn in code, plus an ICO file writer for the build.

The icon is a rounded blue square with a white clipboard. While monitoring is paused the
square is gray and carries a pause badge, so the state is visible in the tray.
"""

from __future__ import annotations

import struct

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap

ACTIVE_COLOR = QColor(31, 111, 235)
PAUSED_COLOR = QColor(110, 110, 118)
SYMBOL_COLOR = QColor(255, 255, 255)
PAUSE_BADGE_COLOR = QColor(245, 158, 11)

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def draw_icon_image(size: int, paused: bool = False) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    s = size / 64.0
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Rounded square
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(PAUSED_COLOR if paused else ACTIVE_COLOR)
    p.drawRoundedRect(QRectF(2 * s, 2 * s, 60 * s, 60 * s), 14 * s, 14 * s)

    # White clipboard: outlined board, filled clip, two text lines
    stroke = max(4.0 * s, 1.4)
    pen = QPen(SYMBOL_COLOR, stroke)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(18 * s, 16 * s, 28 * s, 36 * s), 5 * s, 5 * s)
    p.drawLine(QPointF(25 * s, 31 * s), QPointF(39 * s, 31 * s))
    p.drawLine(QPointF(25 * s, 40 * s), QPointF(34 * s, 40 * s))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(SYMBOL_COLOR)
    p.drawRoundedRect(QRectF(24 * s, 10 * s, 16 * s, 10 * s), 3.5 * s, 3.5 * s)

    if paused:
        p.setBrush(PAUSE_BADGE_COLOR)
        p.drawEllipse(QRectF(36 * s, 36 * s, 28 * s, 28 * s))
        p.setBrush(SYMBOL_COLOR)
        p.drawRoundedRect(QRectF(43.5 * s, 43 * s, 4.5 * s, 14 * s), 1.2 * s, 1.2 * s)
        p.drawRoundedRect(QRectF(52 * s, 43 * s, 4.5 * s, 14 * s), 1.2 * s, 1.2 * s)
    p.end()
    return image


def make_icon(paused: bool = False) -> QIcon:
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(QPixmap.fromImage(draw_icon_image(size, paused)))
    return icon


def _png_bytes(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data.data())


def build_ico(sizes: tuple[int, ...] = ICON_SIZES) -> bytes:
    """ICO file with PNG-compressed images (supported since Windows Vista)."""
    images = [(size, _png_bytes(draw_icon_image(size))) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    entries = b""
    payload = b""
    for size, png in images:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        payload += png
        offset += len(png)
    return header + entries + payload
