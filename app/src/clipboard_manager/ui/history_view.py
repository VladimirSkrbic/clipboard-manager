"""History list: filtering, list model and the row delegate (preview, type icon, time,
source, and Details / Copy / Pin / Delete buttons)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import (
    QAbstractListModel,
    QEvent,
    QModelIndex,
    QRect,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolTip

from clipboard_manager.store import ItemSummary

FILTER_ALL = "all"
FILTER_TEXT = "text"
FILTER_IMAGES = "image"
FILTER_LINKS = "link"
FILTER_PINNED = "pinned"
FILTERS = (
    ("All", FILTER_ALL),
    ("Text", FILTER_TEXT),
    ("Images", FILTER_IMAGES),
    ("Links", FILTER_LINKS),
    ("Pinned", FILTER_PINNED),
)

ITEM_ROLE = Qt.ItemDataRole.UserRole + 1

ICON_FONT_FAMILIES = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]
GLYPH_TEXT = ""
GLYPH_LINK = ""
GLYPH_IMAGE = ""
GLYPH_COPY = ""
GLYPH_PIN = ""
GLYPH_UNPIN = ""
GLYPH_DELETE = ""
GLYPH_DETAILS = ""
KIND_GLYPHS = {"text": GLYPH_TEXT, "link": GLYPH_LINK, "image": GLYPH_IMAGE}
KIND_LABELS = {"text": "Text", "link": "Link", "image": "Image"}

PREVIEW_CHARS = 300


def filter_items(
    items: list[ItemSummary],
    kind_filter: str,
    query: str,
    search_text: Callable[[ItemSummary], str],
) -> list[ItemSummary]:
    """Apply the type filter and the case-insensitive search (works together)."""
    needle = query.strip().casefold()
    result = []
    for item in items:
        if kind_filter == FILTER_PINNED and not item.pinned:
            continue
        if kind_filter in (FILTER_TEXT, FILTER_IMAGES, FILTER_LINKS) and item.kind != kind_filter:
            continue
        if needle and needle not in search_text(item):
            continue
        result.append(item)
    return result


def format_age(timestamp: float, now: float | None = None) -> str:
    seconds = max(0, int((now if now is not None else time.time()) - timestamp))
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{seconds // 60} min ago"
    if seconds < 86400:
        return f"{seconds // 3600} h ago"
    if seconds < 7 * 86400:
        return time.strftime("%a %H:%M", time.localtime(timestamp))
    return time.strftime("%d %b %Y", time.localtime(timestamp))


def format_timestamp(timestamp: float) -> str:
    return time.strftime("%d %b %Y %H:%M:%S", time.localtime(timestamp))


def format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def preview_line(text: str, limit: int = PREVIEW_CHARS) -> str:
    """Single line preview: whitespace collapsed, long text shortened."""
    line = " ".join(text[: limit * 4].split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def detail_line(item: ItemSummary, now: float | None = None) -> str:
    parts = [format_age(item.copied_at, now)]
    if item.kind == "image" and item.width and item.height:
        parts.append(f"{item.width} × {item.height}")
    if item.source_app:
        parts.append(item.source_app)
    if item.has_formatting:
        parts.append("Formatted")
    return "  ·  ".join(parts)


class HistoryModel(QAbstractListModel):
    def __init__(self, thumbnail_loader: Callable[[int], bytes | None]) -> None:
        super().__init__()
        self._items: list[ItemSummary] = []
        self._thumbnail_loader = thumbnail_loader
        self._thumbnails: dict[int, QPixmap | None] = {}

    def set_items(self, items: list[ItemSummary]) -> None:
        self.beginResetModel()
        self._items = items
        alive = {i.id for i in items}
        self._thumbnails = {k: v for k, v in self._thumbnails.items() if k in alive}
        self.endResetModel()

    def item(self, row: int) -> ItemSummary | None:
        return self._items[row] if 0 <= row < len(self._items) else None

    def row_of(self, item_id: int) -> int:
        for row, item in enumerate(self._items):
            if item.id == item_id:
                return row
        return -1

    def thumbnail(self, item: ItemSummary) -> QPixmap | None:
        if item.id not in self._thumbnails:
            data = self._thumbnail_loader(item.id)
            pixmap = None
            if data:
                image = QImage.fromData(data, "PNG")
                pixmap = None if image.isNull() else QPixmap.fromImage(image)
            self._thumbnails[item.id] = pixmap
        return self._thumbnails[item.id]

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802, B008 (Qt API)
        return 0 if parent.isValid() else len(self._items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        item = self.item(index.row())
        if item is None:
            return None
        if role == ITEM_ROLE:
            return item
        if role == Qt.ItemDataRole.DisplayRole:
            return preview_line(item.preview)
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return f"{KIND_LABELS.get(item.kind, item.kind)}: {preview_line(item.preview, 120)}"
        return None


@dataclass
class RowButton:
    action: str
    glyph: str
    tooltip: str
    rect: QRect


class HistoryDelegate(QStyledItemDelegate):
    """Paints a row and handles clicks on its buttons."""

    button_clicked = Signal(int, str)  # item id, action

    BUTTON_SIZE = 28
    ICON_BOX = 40

    def __init__(self, model: HistoryModel, parent=None) -> None:
        super().__init__(parent)
        self._model = model
        self.compact = False
        self._hover_row = -1
        self._icon_font = QFont()
        self._icon_font.setFamilies(ICON_FONT_FAMILIES)

    def set_hover_row(self, row: int) -> None:
        self._hover_row = row

    def row_height(self) -> int:
        return 40 if self.compact else 58

    def sizeHint(self, option, index) -> QSize:  # noqa: N802 (Qt API)
        return QSize(0, self.row_height())  # the view gives each row its full width

    def buttons(self, item: ItemSummary, rect: QRect) -> list[RowButton]:
        specs = [
            ("details", GLYPH_DETAILS, "Details"),
            ("copy", GLYPH_COPY, "Copy"),
            (
                "unpin" if item.pinned else "pin",
                GLYPH_UNPIN if item.pinned else GLYPH_PIN,
                "Unpin" if item.pinned else "Pin",
            ),
            ("delete", GLYPH_DELETE, "Delete"),
        ]
        size = self.BUTTON_SIZE
        top = rect.top() + (rect.height() - size) // 2
        right = rect.right() - 6
        result = []
        for action, glyph, tooltip in reversed(specs):
            result.insert(
                0, RowButton(action, glyph, tooltip, QRect(right - size, top, size, size))
            )
            right -= size + 2
        return result

    def _show_buttons(self, option: QStyleOptionViewItem, row: int) -> bool:
        return row == self._hover_row or bool(option.state & QStyle.StateFlag.State_Selected)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        item: ItemSummary | None = index.data(ITEM_ROLE)
        if item is None:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette: QPalette = option.palette
        rect = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = index.row() == self._hover_row

        if selected:
            painter.fillRect(rect, palette.color(QPalette.ColorRole.Highlight))
        elif hovered:
            hover = QColor(palette.color(QPalette.ColorRole.Highlight))
            hover.setAlpha(40)
            painter.fillRect(rect, hover)
        text_color = palette.color(
            QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text
        )
        muted = QColor(text_color)
        muted.setAlpha(150)

        # Type icon or thumbnail
        box_size = 28 if self.compact else self.ICON_BOX
        box = QRect(
            rect.left() + 8, rect.top() + (rect.height() - box_size) // 2, box_size, box_size
        )
        pixmap = self._model.thumbnail(item) if item.kind == "image" else None
        if pixmap is not None:
            scaled = pixmap.scaled(
                box.size() * pixmap.devicePixelRatio(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            target = QRect(0, 0, int(scaled.width()), int(scaled.height()))
            target.moveCenter(box.center())
            painter.drawPixmap(target, scaled)
        else:
            painter.setFont(self._icon_font)
            font = painter.font()
            font.setPixelSize(16 if self.compact else 18)
            painter.setFont(font)
            painter.setPen(muted)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, KIND_GLYPHS.get(item.kind, "?"))

        # Buttons (on hover / selection); a pinned item always shows its pin
        show_buttons = self._show_buttons(option, index.row())
        buttons = self.buttons(item, rect)
        text_right = (buttons[0].rect.left() - 6) if show_buttons else rect.right() - 8
        if show_buttons:
            for button in buttons:
                self._paint_glyph(painter, button.rect, button.glyph, text_color)
        elif item.pinned:
            pin_rect = buttons[2].rect
            self._paint_glyph(painter, pin_rect, GLYPH_PIN, palette.color(QPalette.ColorRole.Link))
            text_right = pin_rect.left() - 6

        # Texts
        left = box.right() + 10
        width = max(10, text_right - left)
        base_font = QFont(option.font)
        painter.setFont(base_font)
        fm = QFontMetrics(base_font)
        preview = fm.elidedText(
            index.data(Qt.ItemDataRole.DisplayRole) or " ", Qt.TextElideMode.ElideRight, width
        )
        if self.compact:
            painter.setPen(text_color)
            painter.drawText(
                QRect(left, rect.top(), width, rect.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                preview,
            )
        else:
            small = QFont(base_font)
            small.setPointSizeF(max(6.0, base_font.pointSizeF() - 1))
            sfm = QFontMetrics(small)
            total = fm.height() + 2 + sfm.height()
            top = rect.top() + (rect.height() - total) // 2
            painter.setPen(text_color)
            painter.drawText(
                QRect(left, top, width, fm.height()), Qt.AlignmentFlag.AlignLeft, preview
            )
            painter.setFont(small)
            painter.setPen(muted)
            details = sfm.elidedText(detail_line(item), Qt.TextElideMode.ElideRight, width)
            painter.drawText(
                QRect(left, top + fm.height() + 2, width, sfm.height()),
                Qt.AlignmentFlag.AlignLeft,
                details,
            )
        painter.restore()

    def _paint_glyph(self, painter: QPainter, rect: QRect, glyph: str, color: QColor) -> None:
        font = QFont(self._icon_font)
        font.setPixelSize(14)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, glyph)

    def button_at(self, item: ItemSummary, rect: QRect, pos) -> RowButton | None:
        for button in self.buttons(item, rect):
            if button.rect.contains(pos):
                return button
        return None

    def editorEvent(self, event, model, option, index) -> bool:  # noqa: N802 (Qt API)
        if event.type() in (QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick):
            item: ItemSummary | None = index.data(ITEM_ROLE)
            if item is not None and event.button() == Qt.MouseButton.LeftButton:
                button = self.button_at(item, option.rect, event.position().toPoint())
                if button is not None:
                    if event.type() == QEvent.Type.MouseButtonRelease:
                        self.button_clicked.emit(item.id, button.action)
                    return True
        return super().editorEvent(event, model, option, index)

    def helpEvent(self, event, view, option, index) -> bool:  # noqa: N802 (Qt API)
        item: ItemSummary | None = index.data(ITEM_ROLE) if index.isValid() else None
        if item is None or event.type() != QEvent.Type.ToolTip:
            return super().helpEvent(event, view, option, index)
        button = self.button_at(item, option.rect, event.pos())
        if button is not None:
            text = button.tooltip
        else:
            lines = [
                f"{KIND_LABELS.get(item.kind, item.kind)}, {format_size(item.size)}",
                f"Copied: {format_timestamp(item.copied_at)}",
            ]
            if item.last_used_at:
                lines.append(f"Last used: {format_timestamp(item.last_used_at)}")
            if item.source_app:
                lines.append(f"Source: {item.source_app}")
            text = "\n".join(lines)
        QToolTip.showText(event.globalPos(), text, view)
        return True
