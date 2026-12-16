"""Detail views for text and image items."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QImage, QKeySequence, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from clipboard_manager import APP_NAME
from clipboard_manager.store import ItemSummary
from clipboard_manager.ui import icons
from clipboard_manager.ui.history_view import KIND_LABELS, format_size, format_timestamp


def _info_text(item: ItemSummary, extra: list[str]) -> str:
    parts = [KIND_LABELS.get(item.kind, item.kind), *extra, format_size(item.size)]
    parts.append(f"copied {format_timestamp(item.copied_at)}")
    if item.source_app:
        parts.append(f"from {item.source_app}")
    return "  ·  ".join(parts)


class _CopyThroughApp:
    """Mixin for read-only text views: Ctrl+C and the context menu copy through the app,
    so the copied text is not recorded again."""

    copy_selection: Signal

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selection.emit()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802 (Qt API)
        menu = QMenu(self)
        copy = menu.addAction("Copy selection")
        copy.setEnabled(self.textCursor().hasSelection())
        copy.triggered.connect(self.copy_selection.emit)
        menu.addSeparator()
        menu.addAction("Select all", self.selectAll)
        menu.exec(event.globalPos())


class _TextView(_CopyThroughApp, QPlainTextEdit):
    copy_selection = Signal()


class FormattedView(_CopyThroughApp, QTextBrowser):
    """Shows the HTML version of an item. Nothing is loaded from outside: no images, no
    links, no files, so viewing an item never touches the network or the disk."""

    copy_selection = Signal()

    def __init__(self) -> None:
        super().__init__()
        # Formatted content is shown as on paper (white), like in the program it came
        # from: its colors are often fixed (e.g. black text) and unreadable on dark.
        self.setObjectName("Formatted")
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)

    def loadResource(self, kind, url):  # noqa: N802 (Qt API)
        return None


VIEW_FORMATTED = "formatted"
VIEW_PLAIN = "plain"


class TextDetailDialog(QDialog):
    copy_item = Signal(int, bool)  # item id, plain text only
    copy_text = Signal(str)
    view_mode_changed = Signal(str)  # "formatted" or "plain"

    def __init__(
        self,
        item: ItemSummary,
        text: str,
        parent: QWidget | None = None,
        html: str | None = None,
        mode: str = VIEW_FORMATTED,
    ) -> None:
        super().__init__(parent)
        self.item = item
        self.setWindowTitle(f"{KIND_LABELS.get(item.kind, 'Text')} – {APP_NAME}")
        self.resize(640, 480)

        info = QLabel(_info_text(item, [f"{len(text):,} characters"]))
        info.setObjectName("Meta")
        info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        selectable = (
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.view = _TextView()
        self.view.setReadOnly(True)
        self.view.setPlainText(text)
        self.view.setTextInteractionFlags(selectable)
        self.formatted_view = FormattedView()
        self.formatted_view.setTextInteractionFlags(selectable)
        if html:
            self.formatted_view.setHtml(html)
        for view in (self.view, self.formatted_view):
            view.copy_selection.connect(self._copy_selection)
            view.selectionChanged.connect(self._update_buttons)
        self.views = QStackedWidget()
        self.views.addWidget(self.view)
        self.views.addWidget(self.formatted_view)

        # Formatted / Plain text switch (only for items with a formatted version)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.formatted_button = QToolButton()
        self.formatted_button.setText("Formatted")
        self.plain_view_button = QToolButton()
        self.plain_view_button.setText("Plain text")
        for button in (self.formatted_button, self.plain_view_button):
            button.setObjectName("Chip")
            button.setCheckable(True)
            self.mode_group.addButton(button)
        self.mode_group.buttonClicked.connect(self._on_mode_clicked)
        if not html:
            self.formatted_button.setEnabled(False)
            self.formatted_button.setToolTip(
                "A formatted preview is available for HTML content (for example from Word, "
                "Outlook, Excel or a browser)."
                if item.has_formatting
                else "This item has no formatting."
            )
        switch = QWidget()
        switch_layout = QHBoxLayout(switch)
        switch_layout.setContentsMargins(0, 0, 0, 0)
        switch_layout.setSpacing(4)
        switch_layout.addWidget(self.formatted_button)
        switch_layout.addWidget(self.plain_view_button)
        switch.setVisible(item.has_formatting)

        top = QHBoxLayout()
        top.addWidget(info, 1)
        top.addWidget(switch)

        self.copy_button = QPushButton("Copy")
        self.copy_button.setObjectName("primary")
        self.copy_button.setToolTip(
            "Copy the whole item" + (" with its formatting" if item.has_formatting else "")
        )
        self.copy_button.clicked.connect(lambda: self.copy_item.emit(item.id, False))
        self.selection_button = QPushButton("Copy selection")
        self.selection_button.setToolTip("Copy the selected text as plain text")
        self.selection_button.clicked.connect(self._copy_selection)
        self.plain_button = QPushButton("Copy as plain text")
        self.plain_button.clicked.connect(lambda: self.copy_item.emit(item.id, True))
        close = QPushButton("Close")
        close.clicked.connect(self.close)

        if not item.has_formatting:
            self.plain_button.hide()  # the same as Copy for plain text
        buttons = QHBoxLayout()
        buttons.addWidget(self.selection_button)
        buttons.addWidget(self.plain_button)
        buttons.addStretch(1)
        buttons.addWidget(close)
        buttons.addWidget(self.copy_button)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.views, 1)
        layout.addLayout(buttons)
        self.set_mode(mode)
        self.copy_button.setDefault(True)

    def mode(self) -> str:
        return VIEW_FORMATTED if self.views.currentWidget() is self.formatted_view else VIEW_PLAIN

    def set_mode(self, mode: str) -> None:
        formatted = mode == VIEW_FORMATTED and self.formatted_button.isEnabled()
        self.views.setCurrentWidget(self.formatted_view if formatted else self.view)
        (self.formatted_button if formatted else self.plain_view_button).setChecked(True)
        self._update_buttons()

    def current_view(self) -> QPlainTextEdit | QTextBrowser:
        return self.views.currentWidget()

    def _on_mode_clicked(self, button) -> None:
        mode = VIEW_FORMATTED if button is self.formatted_button else VIEW_PLAIN
        if mode != self.mode():
            self.set_mode(mode)
            self.view_mode_changed.emit(mode)

    def _update_buttons(self) -> None:
        self.selection_button.setEnabled(self.current_view().textCursor().hasSelection())

    def _copy_selection(self) -> None:
        cursor = self.current_view().textCursor()
        if cursor.hasSelection():
            # Qt uses U+2029 as paragraph separator in selections.
            self.copy_text.emit(cursor.selectedText().replace(" ", "\r\n"))


class _ZoomArea(QScrollArea):
    zoom_step = Signal(int)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 (Qt API)
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_step.emit(1 if event.angleDelta().y() > 0 else -1)
            event.accept()
            return
        super().wheelEvent(event)


class ImageDetailDialog(QDialog):
    copy_item = Signal(int, bool)

    ZOOM_LEVELS = (0.1, 0.25, 0.33, 0.5, 0.67, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0)

    def __init__(self, item: ItemSummary, png: bytes, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.item = item
        self._png = png
        self._image = QImage.fromData(png, "PNG")
        self._pixmap = QPixmap.fromImage(self._image)
        self._zoom = 1.0
        self.setWindowTitle(f"Image – {APP_NAME}")
        self.resize(800, 600)

        dims = f"{self._image.width()} × {self._image.height()} px"
        info = QLabel(_info_text(item, [dims]))
        info.setObjectName("Meta")

        self.label = QLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.area = _ZoomArea()
        self.area.setObjectName("Canvas")
        self.area.setWidget(self.label)
        self.area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.area.setWidgetResizable(False)
        self.area.zoom_step.connect(self._step)

        toolbar = QWidget()
        toolbar.setObjectName("Toolbar")
        tools = QHBoxLayout(toolbar)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(2)
        for icon_name, tooltip, handler in (
            ("zoom_out", "Zoom out (Ctrl+-)", lambda: self._step(-1)),
            ("zoom_in", "Zoom in (Ctrl++)", lambda: self._step(1)),
            ("fit", "Fit to window", self.fit),
            ("actual", "Actual size (100%)", lambda: self.set_zoom(1.0)),
        ):
            button = QToolButton()
            button.setIcon(icons.icon(icon_name))
            button.setIconSize(QSize(18, 18))
            button.setToolTip(tooltip)
            button.setAccessibleName(tooltip)
            button.clicked.connect(handler)
            tools.addWidget(button)
        self.zoom_label = QLabel()
        self.zoom_label.setObjectName("Meta")
        self.zoom_label.setMinimumWidth(48)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tools.addWidget(self.zoom_label)

        copy = QPushButton("Copy image")
        copy.setObjectName("primary")
        copy.clicked.connect(lambda: self.copy_item.emit(item.id, False))
        save = QPushButton("Save as…")
        save.setIcon(icons.icon("save"))
        save.clicked.connect(self.save_as)
        close = QPushButton("Close")
        close.clicked.connect(self.close)

        bottom = QHBoxLayout()
        bottom.addWidget(toolbar)
        bottom.addStretch(1)
        bottom.addWidget(save)
        bottom.addWidget(close)
        bottom.addWidget(copy)

        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(self.area, 1)
        layout.addLayout(bottom)

        for keys, handler in (
            (QKeySequence.StandardKey.ZoomIn, lambda: self._step(1)),
            (QKeySequence.StandardKey.ZoomOut, lambda: self._step(-1)),
        ):
            action = QAction(self)
            action.setShortcut(keys)
            action.triggered.connect(handler)
            self.addAction(action)
        copy.setDefault(True)
        self._fitted = False

    def showEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().showEvent(event)
        if not self._fitted:
            self._fitted = True
            self.fit()

    @property
    def zoom(self) -> float:
        return self._zoom

    def fit(self) -> None:
        viewport = self.area.viewport().size()
        if self._image.width() == 0 or self._image.height() == 0:
            return
        scale = min(
            (viewport.width() - 4) / self._image.width(),
            (viewport.height() - 4) / self._image.height(),
            1.0,
        )
        self.set_zoom(max(scale, 0.01))

    def set_zoom(self, zoom: float) -> None:
        self._zoom = zoom
        size = self._pixmap.size() * zoom
        if zoom == 1.0:
            shown = self._pixmap
        else:
            shown = self._pixmap.scaled(
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.label.setPixmap(shown)
        self.label.resize(shown.size())
        self.zoom_label.setText(f"{round(zoom * 100)}%")

    def _step(self, direction: int) -> None:
        levels = self.ZOOM_LEVELS
        if direction > 0:
            nxt = next((z for z in levels if z > self._zoom + 1e-6), levels[-1])
        else:
            nxt = next((z for z in reversed(levels) if z < self._zoom - 1e-6), levels[0])
        self.set_zoom(nxt)

    def save_as(self) -> None:
        save_image_as(self, self._png, self._image)


def save_image_as(parent: QWidget | None, png: bytes, image: QImage | None = None) -> None:
    """Ask for a file name and save the image (PNG unchanged, or JPEG / BMP)."""
    path, selected = QFileDialog.getSaveFileName(
        parent,
        "Save image as",
        str(Path.home() / "Pictures" / "clipboard-image.png"),
        "PNG image (*.png);;JPEG image (*.jpg *.jpeg);;Bitmap image (*.bmp)",
    )
    if not path:
        return
    target = Path(path)
    if not target.suffix:
        target = target.with_suffix(
            ".jpg"
            if selected.startswith("JPEG")
            else ".bmp"
            if selected.startswith("Bitmap")
            else ".png"
        )
    try:
        if target.suffix.lower() == ".png":
            target.write_bytes(png)  # the original data, unchanged
        else:
            image = image if image is not None else QImage.fromData(png, "PNG")
            if not image.save(str(target)):
                raise OSError("The image could not be encoded")
    except OSError as exc:
        QMessageBox.warning(parent, APP_NAME, f"The image could not be saved:\n{exc}")
