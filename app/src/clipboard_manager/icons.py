"""App and tray icons drawn in code, plus an ICO file writer for the build."""

from __future__ import annotations

import struct

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPixmap

ACTIVE_COLOR = QColor("#2563EB")
PAUSED_COLOR = QColor("#6B7280")
CLIP_COLOR = QColor("#1F2937")
PAPER_COLOR = QColor("#FFFFFF")
PAUSE_BADGE_COLOR = QColor("#F59E0B")

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def draw_icon_image(size: int, paused: bool = False) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    s = size / 64.0
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)

    # Board
    p.setBrush(PAUSED_COLOR if paused else ACTIVE_COLOR)
    p.drawRoundedRect(QRectF(8 * s, 8 * s, 48 * s, 54 * s), 7 * s, 7 * s)
    # Paper
    p.setBrush(PAPER_COLOR)
    p.drawRoundedRect(QRectF(15 * s, 17 * s, 34 * s, 39 * s), 3 * s, 3 * s)
    # Lines on the paper
    p.setBrush(PAUSED_COLOR if paused else ACTIVE_COLOR)
    for i, width in enumerate((24, 20, 24, 14)):
        p.drawRoundedRect(QRectF(20 * s, (25 + i * 7) * s, width * s, 3 * s), 1.5 * s, 1.5 * s)
    # Clip
    p.setBrush(CLIP_COLOR)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(21 * s, 2 * s, 22 * s, 13 * s), 4 * s, 4 * s)
    p.drawPath(clip)

    if paused:
        p.setBrush(PAUSE_BADGE_COLOR)
        p.drawEllipse(QRectF(34 * s, 34 * s, 30 * s, 30 * s))
        p.setBrush(PAPER_COLOR)
        p.drawRect(QRectF(42.5 * s, 41 * s, 4.5 * s, 16 * s))
        p.drawRect(QRectF(51 * s, 41 * s, 4.5 * s, 16 * s))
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
