"""Turn a raw clipboard snapshot into a history item, applying the user's settings."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from clipboard_manager import imaging
from clipboard_manager.settings import Settings
from clipboard_manager.win32.clipboard import RawSnapshot

log = logging.getLogger(__name__)

KIND_TEXT = "text"
KIND_LINK = "link"
KIND_IMAGE = "image"

# Stored format names
FMT_TEXT = "text"  # UTF-8
FMT_HTML = "html"  # CF_HTML as provided
FMT_RTF = "rtf"
FMT_CSV = "csv"
FMT_PNG = "png"
FORMATTED_FORMATS = (FMT_HTML, FMT_RTF, FMT_CSV)

PREVIEW_CHARS = 2000

_URL_RE = re.compile(r"^(?:(?:https?|ftp)://|www\.|mailto:)\S+$", re.IGNORECASE)


@dataclass
class CapturedItem:
    kind: str
    formats: dict[str, bytes]
    preview: str
    source_app: str | None = None
    width: int | None = None
    height: int | None = None
    thumbnail: bytes | None = None
    meta: dict = field(default_factory=dict)

    @property
    def size(self) -> int:
        return sum(len(v) for v in self.formats.values())

    @property
    def has_formatting(self) -> bool:
        return any(f in self.formats for f in FORMATTED_FORMATS)


_CF_HTML_OFFSET = re.compile(rb"^(StartHTML|EndHTML|StartFragment|EndFragment):(-?\d+)\s*$", re.M)


def cf_html_document(data: bytes) -> str | None:
    """The HTML inside a CF_HTML clipboard block (header with byte offsets + HTML)."""
    if not data:
        return None
    header = data[:1024]
    offsets = {k.decode(): int(v) for k, v in _CF_HTML_OFFSET.findall(header)}
    for start_key, end_key in (("StartHTML", "EndHTML"), ("StartFragment", "EndFragment")):
        start, end = offsets.get(start_key, -1), offsets.get(end_key, -1)
        if 0 <= start < end <= len(data):
            return data[start:end].decode("utf-8", errors="replace")
    start = data.find(b"<")
    if start < 0:
        return None
    return data[start:].decode("utf-8", errors="replace")


def is_link(text: str) -> bool:
    stripped = text.strip()
    return bool(stripped) and "\n" not in stripped and bool(_URL_RE.match(stripped))


def is_excluded_app(source_app: str | None, excluded: list[str]) -> bool:
    if not source_app:
        return False
    name = source_app.lower()
    return any(name == e.strip().lower() for e in excluded)


def build_item(snap: RawSnapshot, settings: Settings) -> tuple[CapturedItem | None, str]:
    """Return (item, reason). item is None when nothing should be stored; reason says why."""
    if snap.skip_reason:
        return None, snap.skip_reason
    if is_excluded_app(snap.source_app, settings.excluded_apps):
        return None, "excluded application"

    formats: dict[str, bytes] = {}
    text = snap.text if snap.text and snap.text.strip() else None

    if text is not None:
        if not settings.save_text:
            return None, "text disabled"
        formats[FMT_TEXT] = text.encode("utf-8")
        if settings.save_formatted:
            for name, data in ((FMT_HTML, snap.html), (FMT_RTF, snap.rtf), (FMT_CSV, snap.csv)):
                if data:
                    formats[name] = data
        item = CapturedItem(
            kind=KIND_LINK if is_link(text) else KIND_TEXT,
            formats=formats,
            preview=text[:PREVIEW_CHARS],
            source_app=snap.source_app,
        )
    elif snap.png or snap.dib:
        if not settings.save_images:
            return None, "images disabled"
        image = imaging.png_to_image(snap.png) if snap.png else None
        if image is not None:
            formats[FMT_PNG] = snap.png  # keep the original PNG as provided
        elif snap.dib:
            image = imaging.dib_to_image(snap.dib)
            if image is not None:
                formats[FMT_PNG] = imaging.image_to_png(image)
        if image is None:
            return None, "unsupported image"
        if settings.save_formatted and snap.html:
            formats[FMT_HTML] = snap.html
        item = CapturedItem(
            kind=KIND_IMAGE,
            formats=formats,
            preview=f"Image {image.width()} × {image.height()}",
            source_app=snap.source_app,
            width=image.width(),
            height=image.height(),
            thumbnail=imaging.make_thumbnail(image),
        )
    else:
        return None, "no supported format"

    if item.size > settings.max_item_size_mb * 1024 * 1024:
        return None, "item larger than the maximum item size"
    return item, "ok"
