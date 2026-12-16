"""Preview of the selected item on a gray "desk": text as a white page, images with a soft
shadow, so the content stands out from the window (as in DCXI ScreenCapture)."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QLabel, QLayout, QScrollArea, QVBoxLayout, QWidget

from clipboard_manager.theme import colors
from clipboard_manager.ui.detail_dialogs import FormattedView

MARGIN = 22  # room around the content for the shadow
SHADOW_STEPS = 14
SHADOW_ALPHA = 2  # per step; the layers add up to about 28 next to the content
SHADOW_OFFSET = 3
PAGE_MAX_WIDTH = 900

MODE_NONE = "none"
MODE_TEXT = "text"
MODE_IMAGE = "image"


class _Sheet(QWidget):
    """Holds the content with a margin and paints its shadow and outline."""

    def __init__(self) -> None:
        super().__init__()
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        self.layout_.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self.content: QWidget | None = None
        self.shadow = True

    def set_content(self, widget: QWidget, shadow: bool) -> None:
        if self.content is not widget:
            if self.content is not None:
                self.layout_.removeWidget(self.content)
                self.content.hide()
            self.layout_.addWidget(widget, 0, Qt.AlignmentFlag.AlignCenter)
            self.content = widget
        widget.show()
        self.shadow = shadow
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if not self.shadow or self.content is None or not self.content.isVisible():
            return
        rect = QRectF(self.content.geometry())
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, SHADOW_ALPHA))
        for step in range(SHADOW_STEPS, 0, -1):
            p.drawRoundedRect(
                rect.adjusted(-step, -step + SHADOW_OFFSET, step, step + SHADOW_OFFSET),
                step + 2,
                step + 2,
            )
        outline = QColor(255, 255, 255, 40) if colors().dark else QColor(0, 0, 0, 60)
        p.setPen(outline)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5))
        p.end()


class PreviewDesk(QScrollArea):
    copy_text = Signal(str)  # text selected in the page and copied with Ctrl+C

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Desk")
        self.setWidgetResizable(False)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.sheet = _Sheet()
        self.setWidget(self.sheet)
        # setWidget() turns on autoFillBackground, which paints a box around the content.
        self.sheet.setAutoFillBackground(False)

        self.page = FormattedView()
        self.page.setObjectName("Page")
        self.page.document().setDocumentMargin(28)
        self.page.copy_selection.connect(self._copy_selection)
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint = QLabel()
        self.hint.setObjectName("DeskHint")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setWordWrap(True)
        for widget in (self.page, self.image_label, self.hint):
            widget.hide()

        self.mode = MODE_NONE
        self._image = QImage()
        self._pixmap = QPixmap()
        self.fit_to_window = True
        self.show_hint("")

    # Content ------------------------------------------------------------------------

    def show_text(self, text: str, html: str | None, formatted: bool) -> None:
        if formatted and html:
            self.page.setHtml(html)
        else:
            self.page.setPlainText(text)
        self.page.verticalScrollBar().setValue(0)
        self.mode = MODE_TEXT
        self.sheet.set_content(self.page, shadow=True)
        self._layout()

    def show_image(self, png: bytes) -> None:
        self._image = QImage.fromData(png, "PNG")
        self._pixmap = QPixmap.fromImage(self._image)
        if self._image.isNull():
            self.show_hint("The image could not be shown.")
            return
        self.mode = MODE_IMAGE
        self.fit_to_window = True
        self.sheet.set_content(self.image_label, shadow=True)
        self._layout()

    def show_hint(self, text: str) -> None:
        self.hint.setText(text)
        self.mode = MODE_NONE
        self.sheet.set_content(self.hint, shadow=False)
        self._layout()

    def image(self) -> QImage:
        return self._image

    # Zoom -----------------------------------------------------------------------------

    def set_fit(self, fit: bool) -> None:
        self.fit_to_window = fit
        self._layout()

    def zoom(self) -> float:
        if self.mode != MODE_IMAGE or self._image.width() == 0:
            return 1.0
        return self.image_label.width() / self._image.width()

    # Layout ---------------------------------------------------------------------------

    def _available(self) -> QSize:
        size = self.viewport().size()
        return QSize(
            max(size.width() - 2 * MARGIN - 4, 120), max(size.height() - 2 * MARGIN - 4, 90)
        )

    def _layout(self) -> None:
        room = self._available()
        if self.mode == MODE_TEXT:
            self.page.setFixedSize(min(room.width(), PAGE_MAX_WIDTH), room.height())
        elif self.mode == MODE_IMAGE:
            width, height = self._image.width(), self._image.height()
            scale = 1.0
            if self.fit_to_window:
                scale = min(room.width() / width, room.height() / height, 1.0)
            target = QSize(max(1, round(width * scale)), max(1, round(height * scale)))
            if target == self._pixmap.size():
                shown = self._pixmap
            else:
                ratio = self.devicePixelRatioF()
                shown = self._pixmap.scaled(
                    target * ratio,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                shown.setDevicePixelRatio(ratio)
            self.image_label.setPixmap(shown)
            self.image_label.setFixedSize(target)
        else:
            self.hint.setFixedSize(room)
        self.sheet.adjustSize()
        self.sheet.setAutoFillBackground(False)
        self.sheet.update()

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        self._layout()

    def _copy_selection(self) -> None:
        cursor = self.page.textCursor()
        if cursor.hasSelection():
            # Qt uses U+2029 as paragraph separator in selections.
            self.copy_text.emit(cursor.selectedText().replace(" ", "\r\n"))
