import struct

from PySide6.QtGui import QColor, QImage

from clipboard_manager import imaging


def _bitmapinfoheader(width, height, bpp, compression=0, clr_used=0):
    return struct.pack("<IiiHHIIiiII", 40, width, height, 1, bpp, compression, 0, 0, 0, clr_used, 0)


def _sample_image(width=3, height=2, alpha=255):
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    for y in range(height):
        for x in range(width):
            image.setPixelColor(x, y, QColor(x * 80, y * 120, 50, alpha))
    return image


def test_dibv5_round_trip_keeps_alpha(qapp):
    original = _sample_image(alpha=128)
    decoded = imaging.dib_to_image(imaging.image_to_dibv5(original))
    assert decoded.size() == original.size()
    assert decoded.hasAlphaChannel()
    for y in range(2):
        for x in range(3):
            assert decoded.pixelColor(x, y) == original.pixelColor(x, y)


def test_32bit_bi_rgb_bottom_up_without_alpha_is_opaque(qapp):
    # 2x2, bottom-up: first row in memory is the bottom row. Alpha bytes are 0.
    bottom = bytes([255, 0, 0, 0, 0, 255, 0, 0])  # blue, green
    top = bytes([0, 0, 255, 0, 255, 255, 255, 0])  # red, white
    dib = _bitmapinfoheader(2, 2, 32) + bottom + top
    image = imaging.dib_to_image(dib)
    assert not image.hasAlphaChannel()
    assert image.pixelColor(0, 0) == QColor(255, 0, 0)
    assert image.pixelColor(1, 0) == QColor(255, 255, 255)
    assert image.pixelColor(0, 1) == QColor(0, 0, 255)
    assert image.pixelColor(1, 1) == QColor(0, 255, 0)


def test_24bit_with_row_padding(qapp):
    # 1x2 image: each row is 3 bytes + 1 padding byte.
    dib = _bitmapinfoheader(1, -2, 24) + bytes([0, 0, 255, 0]) + bytes([255, 0, 0, 0])
    image = imaging.dib_to_image(dib)
    assert image.pixelColor(0, 0) == QColor(255, 0, 0)  # top-down: first row is the top
    assert image.pixelColor(0, 1) == QColor(0, 0, 255)


def test_8bit_palette_uses_bmp_fallback(qapp):
    palette = bytes([0, 0, 255, 0, 0, 255, 0, 0])  # index 0 red, index 1 green
    row = bytes([0, 1, 0, 0])  # 2 pixels + padding
    dib = _bitmapinfoheader(2, 1, 8, clr_used=2) + palette + row
    image = imaging.dib_to_image(dib)
    assert image is not None
    assert image.pixelColor(0, 0) == QColor(255, 0, 0)
    assert image.pixelColor(1, 0) == QColor(0, 255, 0)


def test_invalid_dib(qapp):
    assert imaging.dib_to_image(b"short") is None
    assert imaging.dib_to_image(_bitmapinfoheader(2, 2, 32)) is None  # pixels missing


def test_png_round_trip_and_thumbnail(qapp):
    image = _sample_image(400, 200)
    png = imaging.image_to_png(image)
    assert imaging.png_to_image(png).size() == image.size()
    thumb = imaging.png_to_image(imaging.make_thumbnail(image))
    assert (thumb.width(), thumb.height()) == (128, 64)
