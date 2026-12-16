"""History list: filtering, list model and the card delegate (preview, type icon, time,
source, and Details / Copy / Pin / Delete buttons)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import (
    QAbstractListModel,
    QEvent,
    QModelIndex,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolTip

from clipboard_manager.store import ItemSummary
from clipboard_manager.theme import DANGER, Colors, colors, icon_color
from clipboard_manager.ui import icons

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

KIND_ICONS = {"text": "text", "link": "link", "image": "image"}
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
    icon: str
    tooltip: str
    rect: QRect


class HistoryDelegate(QStyledItemDelegate):
    """Paints an item as a card and handles clicks on its buttons."""

    button_clicked = Signal(int, str)  # item id, action

    BUTTON_SIZE = 28
    ICON_BOX = 40
    CARD_MARGIN_X = 10
    CARD_MARGIN_Y = 3
    RADIUS = 8

    def __init__(self, model: HistoryModel, parent=None) -> None:
        super().__init__(parent)
        self._model = model
        self.compact = False
        self._hover_row = -1
        self._hover_pos = QPoint(-1, -1)
        self.colors: Colors = colors()
        # Several items selected: only Delete works on the cards
        self.multi_selection = False

    def refresh_colors(self) -> None:
        self.colors = colors()

    def set_hover(self, row: int, pos: QPoint) -> None:
        self._hover_row = row
        self._hover_pos = pos

    def row_height(self) -> int:
        return 46 if self.compact else 66

    def sizeHint(self, option, index) -> QSize:  # noqa: N802 (Qt API)
        return QSize(0, self.row_height())  # the view gives each row its full width

    def card_rect(self, rect: QRect) -> QRect:
        return rect.adjusted(
            self.CARD_MARGIN_X, self.CARD_MARGIN_Y, -self.CARD_MARGIN_X, -self.CARD_MARGIN_Y
        )

    def buttons(self, item: ItemSummary, rect: QRect) -> list[RowButton]:
        specs = [
            ("unpin", "unpin", "Unpin") if item.pinned else ("pin", "pin", "Pin"),
            ("delete", "delete", "Delete (Del)"),
        ]
        card = self.card_rect(rect)
        size = self.BUTTON_SIZE
        top = card.top() + (card.height() - size) // 2
        right = card.right() - 6
        result = []
        for action, icon_name, tooltip in reversed(specs):
            result.insert(
                0, RowButton(action, icon_name, tooltip, QRect(right - size, top, size, size))
            )
            right -= size + 2
        return result

    def _show_buttons(self, option: QStyleOptionViewItem, row: int) -> bool:
        if row == self._hover_row:
            return True
        # With several items selected only the hovered card shows its buttons.
        return not self.multi_selection and bool(option.state & QStyle.StateFlag.State_Selected)

    def button_enabled(self, action: str) -> bool:
        return not self.multi_selection or action == "delete"

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        item: ItemSummary | None = index.data(ITEM_ROLE)
        if item is None:
            return
        c = self.colors
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = self.card_rect(option.rect)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = index.row() == self._hover_row

        # Card: surface, hover tint, selection = accent border on a soft accent fill
        body = QRectF(card).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(c.border, 1))
        painter.setBrush(c.card)
        painter.drawRoundedRect(body, self.RADIUS, self.RADIUS)
        if selected:
            painter.setBrush(c.accent_soft)
            painter.setPen(QPen(c.accent, 2))
            painter.drawRoundedRect(
                QRectF(card).adjusted(1, 1, -1, -1), self.RADIUS - 0.5, self.RADIUS - 0.5
            )
        elif hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(c.hover)
            painter.drawRoundedRect(body, self.RADIUS, self.RADIUS)

        # Type icon or thumbnail on a small tile
        box_size = 30 if self.compact else self.ICON_BOX
        box = QRect(
            card.left() + 8, card.top() + (card.height() - box_size) // 2, box_size, box_size
        )
        pixmap = self._model.thumbnail(item) if item.kind == "image" else None
        if pixmap is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(c.canvas)
            painter.drawRoundedRect(QRectF(box), 6, 6)
            scaled = pixmap.scaled(
                box.size() * pixmap.devicePixelRatio(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            target = QRect(0, 0, int(scaled.width()), int(scaled.height()))
            target.moveCenter(box.center())
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(box), 6, 6)
            painter.setClipPath(clip)
            painter.drawPixmap(target, scaled)
            painter.setClipping(False)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(c.hover)
            painter.drawRoundedRect(QRectF(box), 6, 6)
            glyph = 16 if self.compact else 20
            icon_rect = QRect(0, 0, glyph, glyph)
            icon_rect.moveCenter(box.center())
            kind_icon = KIND_ICONS.get(item.kind, "text")
            icons.icon(kind_icon, icon_color(kind_icon, c)).paint(painter, icon_rect)

        # Buttons (on hover / selection); a pinned item always shows its pin
        show_buttons = self._show_buttons(option, index.row())
        buttons = self.buttons(item, option.rect)
        text_right = (buttons[0].rect.left() - 6) if show_buttons else card.right() - 10
        if show_buttons:
            for button in buttons:
                self._paint_button(painter, button)
        elif item.pinned:
            pin_rect = buttons[0].rect
            self._paint_icon(painter, pin_rect, "pin", icon_color("pin", c))
            text_right = pin_rect.left() - 6

        # Texts: preview (semibold) and details (subtle)
        left = box.right() + 12
        width = max(10, text_right - left)
        title_font = QFont(option.font)
        title_font.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(title_font)
        preview = fm.elidedText(
            index.data(Qt.ItemDataRole.DisplayRole) or " ", Qt.TextElideMode.ElideRight, width
        )
        painter.setFont(title_font)
        painter.setPen(c.text)
        if self.compact:
            painter.drawText(
                QRect(left, card.top(), width, card.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                preview,
            )
        else:
            small = QFont(option.font)
            small.setPointSizeF(max(6.0, option.font.pointSizeF() - 1))
            sfm = QFontMetrics(small)
            total = fm.height() + 3 + sfm.height()
            top = card.top() + (card.height() - total) // 2
            painter.drawText(
                QRect(left, top, width, fm.height()), Qt.AlignmentFlag.AlignLeft, preview
            )
            painter.setFont(small)
            painter.setPen(c.subtle_text)
            details = sfm.elidedText(detail_line(item), Qt.TextElideMode.ElideRight, width)
            painter.drawText(
                QRect(left, top + fm.height() + 3, width, sfm.height()),
                Qt.AlignmentFlag.AlignLeft,
                details,
            )
        painter.restore()

    def _paint_button(self, painter: QPainter, button: RowButton) -> None:
        c = self.colors
        # Pin in its group color; Delete stays neutral until hovered (then red)
        color = c.text if button.action == "delete" else icon_color(button.icon, c)
        if not self.button_enabled(button.action):
            color = QColor(c.text)
            color.setAlphaF(0.3)
        elif button.rect.contains(self._hover_pos):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(c.hover)
            painter.drawRoundedRect(QRectF(button.rect), 6, 6)
            if button.action == "delete":
                color = DANGER
        self._paint_icon(painter, button.rect, button.icon, color)

    @staticmethod
    def _paint_icon(painter: QPainter, rect: QRect, name: str, color: QColor) -> None:
        target = QRect(0, 0, 16, 16)
        target.moveCenter(rect.center())
        icons.icon(name, color).paint(painter, target)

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
            if not self.button_enabled(button.action):
                text += " (works with one item at a time)"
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
