import pytest
from PySide6.QtGui import QColor, QImage

from clipboard_manager import imaging
from clipboard_manager.capture import (
    FMT_HTML,
    FMT_PNG,
    FMT_RTF,
    FMT_TEXT,
    KIND_IMAGE,
    KIND_LINK,
    KIND_TEXT,
    build_item,
    is_link,
)
from clipboard_manager.settings import Settings
from clipboard_manager.win32.clipboard import RawSnapshot


def snap(**kwargs):
    return RawSnapshot(sequence=1, **kwargs)


def _png(width=20, height=10):
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(QColor(10, 20, 30, 100))
    return imaging.image_to_png(image)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("https://example.com/a?b=1", True),
        ("  http://x.y  ", True),
        ("www.example.com", True),
        ("mailto:someone@example.com", True),
        ("see https://example.com", False),
        ("https://a.com\nhttps://b.com", False),
        ("example.com", False),
        ("", False),
    ],
)
def test_is_link(text, expected):
    assert is_link(text) is expected


def test_plain_text():
    item, reason = build_item(snap(text="Hello šđč \U0001f600"), Settings())
    assert reason == "ok"
    assert item.kind == KIND_TEXT
    assert item.formats == {FMT_TEXT: "Hello šđč \U0001f600".encode()}
    assert not item.has_formatting


def test_link():
    item, _ = build_item(snap(text="https://example.com"), Settings())
    assert item.kind == KIND_LINK


def test_rich_text_keeps_formats():
    item, _ = build_item(snap(text="Hi", html=b"<b>Hi</b>", rtf=b"{\\rtf1 Hi}"), Settings())
    assert set(item.formats) == {FMT_TEXT, FMT_HTML, FMT_RTF}
    assert item.has_formatting


def test_save_formatted_off_drops_formats():
    item, _ = build_item(snap(text="Hi", html=b"<b>Hi</b>"), Settings(save_formatted=False))
    assert set(item.formats) == {FMT_TEXT}


def test_whitespace_only_text_is_ignored():
    item, reason = build_item(snap(text="  \r\n "), Settings())
    assert item is None and reason == "no supported format"


def test_text_wins_over_image():
    item, _ = build_item(snap(text="cells", png=_png()), Settings())
    assert item.kind == KIND_TEXT
    assert FMT_PNG not in item.formats


def test_image_from_png(qapp):
    png = _png(300, 150)
    item, _ = build_item(snap(png=png), Settings())
    assert item.kind == KIND_IMAGE
    assert item.formats[FMT_PNG] == png
    assert (item.width, item.height) == (300, 150)
    assert item.thumbnail


def test_image_from_dib(qapp):
    image = QImage(4, 3, QImage.Format.Format_ARGB32)
    image.fill(QColor(200, 0, 0, 255))
    item, _ = build_item(snap(dib=imaging.image_to_dibv5(image)), Settings())
    assert item.kind == KIND_IMAGE
    assert imaging.png_to_image(item.formats[FMT_PNG]).pixelColor(1, 1) == QColor(200, 0, 0)


@pytest.mark.parametrize(
    "settings,kwargs,reason",
    [
        (Settings(save_text=False), {"text": "x"}, "text disabled"),
        (Settings(save_images=False), {"dib": b"x" * 100}, "images disabled"),
        (
            Settings(excluded_apps=["KeePass.exe"]),
            {"text": "x", "source_app": "keepass.EXE"},
            "excluded application",
        ),
        (Settings(), {"skip_reason": "excluded by source", "text": "x"}, "excluded by source"),
        (Settings(), {}, "no supported format"),
        (Settings(), {"dib": b"garbage" * 10}, "unsupported image"),
    ],
)
def test_not_stored(qapp, settings, kwargs, reason):
    item, got = build_item(snap(**kwargs), settings)
    assert item is None
    assert got == reason


def test_item_size_limit():
    big = "a" * (1024 * 1024 + 1)
    item, reason = build_item(snap(text=big), Settings(max_item_size_mb=1))
    assert item is None and reason == "item larger than the maximum item size"
