"""Detail views for text and image items."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QImage, QKeySequence, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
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
    QVBoxLayout,
    QWidget,
)

from clipboard_manager import APP_NAME
from clipboard_manager.store import ItemSummary
from clipboard_manager.ui.history_view import KIND_LABELS, format_size, format_timestamp


def _info_text(item: ItemSummary, extra: list[str]) -> str:
    parts = [KIND_LABELS.get(item.kind, item.kind), *extra, format_size(item.size)]
    parts.append(f"copied {format_timestamp(item.copied_at)}")
    if item.source_app:
        parts.append(f"from {item.source_app}")
    return "  ·  ".join(parts)


class _TextView(QPlainTextEdit):
    """Read-only text whose copy goes through the app (so it is not recorded again)."""

    copy_selection = Signal()

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selection.emit()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802 (Qt API)
        menu = QMenu(self)
        copy = menu.addAction("Copy Selection")
        copy.setEnabled(self.textCursor().hasSelection())
        copy.triggered.connect(self.copy_selection.emit)
        menu.addSeparator()
        menu.addAction("Select All", self.selectAll)
        menu.exec(event.globalPos())


class TextDetailDialog(QDialog):
    copy_item = Signal(int, bool)  # item id, plain text only
    copy_text = Signal(str)

    def __init__(self, item: ItemSummary, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.item = item
        self.setWindowTitle(f"{KIND_LABELS.get(item.kind, 'Text')} – {APP_NAME}")
        self.resize(640, 480)

        info = QLabel(_info_text(item, [f"{len(text):,} characters"]))
        info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.view = _TextView()
        self.view.setReadOnly(True)
        self.view.setPlainText(text)
        self.view.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.view.copy_selection.connect(self._copy_selection)
        self.view.selectionChanged.connect(self._update_buttons)

        self.copy_button = QPushButton("Copy")
        self.copy_button.setToolTip(
            "Copy the whole item" + (" with its formatting" if item.has_formatting else "")
        )
        self.copy_button.clicked.connect(lambda: self.copy_item.emit(item.id, False))
        self.selection_button = QPushButton("Copy Selection")
        self.selection_button.clicked.connect(self._copy_selection)
        self.plain_button = QPushButton("Copy as Plain Text")
        self.plain_button.clicked.connect(lambda: self.copy_item.emit(item.id, True))
        close = QPushButton("Close")
        close.clicked.connect(self.close)

        buttons = QHBoxLayout()
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.selection_button)
        buttons.addWidget(self.plain_button)
        buttons.addStretch(1)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(self.view, 1)
        layout.addLayout(buttons)
        self._update_buttons()
        self.copy_button.setDefault(True)

    def _update_buttons(self) -> None:
        self.selection_button.setEnabled(self.view.textCursor().hasSelection())

    def _copy_selection(self) -> None:
        cursor = self.view.textCursor()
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

        self.label = QLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.area = _ZoomArea()
        self.area.setWidget(self.label)
        self.area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.area.setWidgetResizable(False)
        self.area.zoom_step.connect(self._step)

        zoom_out = QPushButton("−")
        zoom_out.setToolTip("Zoom out (Ctrl+-)")
        zoom_out.clicked.connect(lambda: self._step(-1))
        zoom_in = QPushButton("+")
        zoom_in.setToolTip("Zoom in (Ctrl++)")
        zoom_in.clicked.connect(lambda: self._step(1))
        fit = QPushButton("Fit")
        fit.clicked.connect(self.fit)
        actual = QPushButton("100%")
        actual.clicked.connect(lambda: self.set_zoom(1.0))
        self.zoom_label = QLabel()
        self.zoom_label.setMinimumWidth(48)
        for button in (zoom_out, zoom_in):
            button.setFixedWidth(32)

        copy = QPushButton("Copy Image")
        copy.clicked.connect(lambda: self.copy_item.emit(item.id, False))
        save = QPushButton("Save Image As…")
        save.clicked.connect(self.save_as)
        close = QPushButton("Close")
        close.clicked.connect(self.close)

        toolbar = QHBoxLayout()
        toolbar.addWidget(zoom_out)
        toolbar.addWidget(zoom_in)
        toolbar.addWidget(fit)
        toolbar.addWidget(actual)
        toolbar.addWidget(self.zoom_label)
        toolbar.addStretch(1)
        toolbar.addWidget(copy)
        toolbar.addWidget(save)
        toolbar.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(self.area, 1)
        layout.addLayout(toolbar)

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
        path, selected = QFileDialog.getSaveFileName(
            self,
            "Save Image As",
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
                target.write_bytes(self._png)  # the original data, unchanged
            elif not self._image.save(str(target)):
                raise OSError("The image could not be encoded")
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"The image could not be saved:\n{exc}")
