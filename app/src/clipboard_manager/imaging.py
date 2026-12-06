"""Image conversions: clipboard DIB <-> QImage, PNG encoding and thumbnails."""

from __future__ import annotations

import struct

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QImage

BI_RGB = 0
BI_BITFIELDS = 3
LCS_SRGB = 0x73524742
LCS_GM_IMAGES = 4
THUMBNAIL_SIZE = 128


def _flip_vertical(image: QImage) -> QImage:
    return image.flipped(Qt.Orientation.Vertical)


def _decode_via_bmp(dib: bytes, pixel_offset: int) -> QImage | None:
    file_header = struct.pack("<2sIHHI", b"BM", 14 + len(dib), 0, 0, 14 + pixel_offset)
    image = QImage.fromData(file_header + dib, "BMP")
    return None if image.isNull() else image


def dib_to_image(dib: bytes) -> QImage | None:
    """Decode a CF_DIB / CF_DIBV5 block. Common 24/32-bit layouts are decoded directly
    (with alpha when present); everything else goes through Qt's BMP reader.
    Returns None for data that is not a valid DIB."""
    try:
        return _dib_to_image(dib)
    except (struct.error, ValueError, OverflowError):
        return None


def _dib_to_image(dib: bytes) -> QImage | None:
    if len(dib) < 40:
        return None
    header_size, width, height, _planes, bpp, compression = struct.unpack_from("<IiiHHI", dib)
    clr_used = struct.unpack_from("<I", dib, 32)[0]
    if header_size < 40 or header_size > len(dib) or width <= 0 or height == 0 or bpp == 0:
        return None

    masks_offset = None
    if compression == BI_BITFIELDS:
        masks_offset = 40
        extra_masks = 12 if header_size == 40 else 0
    else:
        extra_masks = 0
    palette = (clr_used or (1 << bpp)) * 4 if bpp <= 8 else clr_used * 4
    pixel_offset = header_size + extra_masks + palette
    if pixel_offset >= len(dib):
        return None

    top_down = height < 0
    rows = abs(height)

    if bpp in (24, 32) and compression in (BI_RGB, BI_BITFIELDS):
        if bpp == 32 and compression == BI_BITFIELDS:
            r, g, b = struct.unpack_from("<III", dib, masks_offset)
            if (r, g, b) != (0x00FF0000, 0x0000FF00, 0x000000FF):
                return _decode_via_bmp(dib, pixel_offset)
        if bpp == 24 and compression != BI_RGB:
            return _decode_via_bmp(dib, pixel_offset)
        stride = ((width * bpp + 31) // 32) * 4
        needed = pixel_offset + stride * rows
        if len(dib) < needed:
            return None
        pixels = bytes(dib[pixel_offset:needed])
        if bpp == 24:
            image = QImage(pixels, width, rows, stride, QImage.Format.Format_BGR888).copy()
        else:
            alpha_mask = 0
            if compression == BI_BITFIELDS and header_size >= 56:
                alpha_mask = struct.unpack_from("<I", dib, 52)[0]
            # Alpha is used only if declared, or if a plain BI_RGB image actually has
            # non-zero alpha bytes (many apps leave the byte at 0).
            if alpha_mask == 0xFF000000:
                has_alpha = True
            elif compression == BI_RGB:
                has_alpha = any(pixels[3::4])
            else:
                has_alpha = False
            fmt = QImage.Format.Format_ARGB32 if has_alpha else QImage.Format.Format_RGB32
            image = QImage(pixels, width, rows, stride, fmt).copy()
        return image if top_down else _flip_vertical(image)
    return _decode_via_bmp(dib, pixel_offset)


def image_to_dibv5(image: QImage) -> bytes:
    """32-bit bottom-up DIBV5 with straight alpha (Windows also synthesises CF_DIB)."""
    img = _flip_vertical(image.convertToFormat(QImage.Format.Format_ARGB32))
    width, height = img.width(), img.height()
    stride = width * 4
    bits = img.constBits()
    raw = bytes(bits)
    if img.bytesPerLine() != stride:
        raw = b"".join(
            raw[y * img.bytesPerLine() : y * img.bytesPerLine() + stride] for y in range(height)
        )
    header = struct.pack(
        "<IiiHHIIiiII4I I36s3I 4I",
        124,
        width,
        height,
        1,
        32,
        BI_BITFIELDS,
        stride * height,
        0,
        0,
        0,
        0,
        0x00FF0000,
        0x0000FF00,
        0x000000FF,
        0xFF000000,
        LCS_SRGB,
        b"\x00" * 36,
        0,
        0,
        0,
        LCS_GM_IMAGES,
        0,
        0,
        0,
    )
    return header + raw


def png_to_image(data: bytes) -> QImage | None:
    image = QImage.fromData(data, "PNG")
    return None if image.isNull() else image


def image_to_png(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    # Lower quality means stronger zlib compression for PNG; 60 is a good speed/size trade-off.
    image.save(buffer, "PNG", 60)
    buffer.close()
    return bytes(data.data())


def make_thumbnail(image: QImage, size: int = THUMBNAIL_SIZE) -> bytes:
    if image.width() > size or image.height() > size:
        image = image.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    return image_to_png(image)
