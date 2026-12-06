"""Main history window. Phase 2: basic list; full list UI, filters and search come in phase 3."""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QCursor,
    QGuiApplication,
    QIcon,
    QImage,
    QKeyEvent,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from clipboard_manager import APP_NAME
from clipboard_manager.actions import AppActions
from clipboard_manager.store import ItemSummary

FILTERS = ("All", "Text", "Images", "Links", "Pinned")
KIND_LABELS = {"text": "Text", "link": "Link", "image": "Image"}
PREVIEW_LINE_CHARS = 120
ITEM_ID_ROLE = Qt.ItemDataRole.UserRole


def format_age(timestamp: float, now: float | None = None) -> str:
    seconds = max(0, int((now if now is not None else time.time()) - timestamp))
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{seconds // 60} min ago"
    if seconds < 86400:
        return f"{seconds // 3600} h ago"
    return time.strftime("%d %b %Y %H:%M", time.localtime(timestamp))


def preview_line(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= PREVIEW_LINE_CHARS else line[: PREVIEW_LINE_CHARS - 1] + "…"


class StatusIndicator(QLabel):
    def set_paused(self, paused: bool) -> None:
        color = "#F59E0B" if paused else "#16A34A"
        text = "Paused" if paused else "Monitoring"
        self.setText(f'<span style="color:{color}">●</span> {text}')
        self.setToolTip(
            "Clipboard monitoring is paused" if paused else "Clipboard monitoring is active"
        )


class MainWindow(QMainWindow):
    hidden = Signal()
    copy_requested = Signal(int)  # item id

    def __init__(self, actions: AppActions) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(440, 600)
        self._build_menus(actions)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(8)

        # Header: title, search, settings, monitoring indicator
        header = QHBoxLayout()
        title = QLabel(APP_NAME)
        title.setStyleSheet("font-weight: 600; font-size: 11pt;")
        self.status = StatusIndicator()
        self.settings_button = QToolButton()
        self.settings_button.setDefaultAction(actions.settings)
        self.settings_button.setText("Settings")
        self.settings_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.status)
        header.addWidget(self.settings_button)
        layout.addLayout(header)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)

        # Filters
        filters = QHBoxLayout()
        filters.setSpacing(4)
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        for index, name in enumerate(FILTERS):
            button = QPushButton(name)
            button.setCheckable(True)
            button.setFlat(True)
            button.setChecked(index == 0)
            self.filter_group.addButton(button, index)
            filters.addWidget(button)
        filters.addStretch(1)
        layout.addLayout(filters)

        # List (empty in phase 1) with an empty-state hint
        self.stack = QStackedWidget()
        self.list = QListWidget()
        self.list.setIconSize(QSize(48, 48))
        self.list.setUniformItemSizes(False)
        self.list.itemActivated.connect(self._on_item_activated)
        self.empty_hint = QLabel("No items yet.\nCopy something and it will appear here.")
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_hint.setStyleSheet("color: palette(placeholder-text);")
        self.stack.addWidget(self.empty_hint)
        self.stack.addWidget(self.list)
        layout.addWidget(self.stack, 1)

        self.setCentralWidget(central)

        QShortcut(QKeySequence.StandardKey.Find, self, activated=self.focus_search)

    def _build_menus(self, actions: AppActions) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("&File")
        close_action = file_menu.addAction("Close Window")
        close_action.triggered.connect(self.hide)
        file_menu.addSeparator()
        file_menu.addAction(actions.exit)

        history_menu = bar.addMenu("&History")
        history_menu.addAction(actions.pause_monitoring)
        history_menu.addAction(actions.resume_monitoring)
        history_menu.addSeparator()
        history_menu.addAction(actions.clear_history)

        tools_menu = bar.addMenu("&Tools")
        tools_menu.addAction(actions.settings)

        help_menu = bar.addMenu("H&elp")
        help_menu.addAction(actions.about)

    def set_items(self, items: list[ItemSummary], thumbnail: Callable[[int], bytes | None]) -> None:
        current = self.list.currentItem()
        current_id = current.data(ITEM_ID_ROLE) if current else None
        self.list.clear()
        now = time.time()
        for item in items:
            details = [KIND_LABELS.get(item.kind, item.kind), format_age(item.copied_at, now)]
            if item.source_app:
                details.append(item.source_app)
            if item.has_formatting:
                details.append("formatted")
            if item.pinned:
                details.append("pinned")
            separator = "  ·  "
            entry = QListWidgetItem(f"{preview_line(item.preview)}\n{separator.join(details)}")
            entry.setData(ITEM_ID_ROLE, item.id)
            if item.kind == "image":
                data = thumbnail(item.id)
                if data:
                    entry.setIcon(QIcon(QPixmap.fromImage(QImage.fromData(data, "PNG"))))
            self.list.addItem(entry)
            if item.id == current_id:
                self.list.setCurrentItem(entry)
        self.stack.setCurrentWidget(self.list if items else self.empty_hint)

    def _on_item_activated(self, entry: QListWidgetItem) -> None:
        self.copy_requested.emit(entry.data(ITEM_ID_ROLE))

    def focus_search(self) -> None:
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    def set_paused(self, paused: bool) -> None:
        self.status.set_paused(paused)

    def show_on_cursor_screen(self) -> None:
        """Show the window centred on the monitor where the mouse cursor is."""
        if not self.isVisible():
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            area = screen.availableGeometry()
            frame = self.frameGeometry()
            frame.moveCenter(area.center())
            self.move(frame.topLeft())
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        self.focus_search()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt API name)
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802 (Qt API name)
        super().hideEvent(event)
        self.hidden.emit()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt API name)
        # Closing the window never stops monitoring; the app keeps running in the tray.
        event.ignore()
        self.hide()
