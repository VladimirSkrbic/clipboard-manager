"""Main history window: header, search, filters and the item list."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    QEvent,
    QItemSelectionModel,
    QObject,
    QPoint,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QCursor,
    QGuiApplication,
    QIcon,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMainWindow,
    QMenu,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from clipboard_manager import APP_NAME
from clipboard_manager.actions import AppActions
from clipboard_manager.store import ItemSummary
from clipboard_manager.theme import SUCCESS, refresh_app_stylesheet
from clipboard_manager.ui import icons
from clipboard_manager.ui.history_view import (
    FILTER_ALL,
    FILTERS,
    HistoryDelegate,
    HistoryModel,
    filter_items,
)

NAVIGATION_KEYS = {
    Qt.Key.Key_Up,
    Qt.Key.Key_Down,
    Qt.Key.Key_PageUp,
    Qt.Key.Key_PageDown,
}


PAUSED_COLOR = QColor(245, 158, 11)
THEME_EVENTS = {
    QEvent.Type.PaletteChange,
    QEvent.Type.ApplicationPaletteChange,
    QEvent.Type.ThemeChange,
    QEvent.Type.StyleChange,
}


def _dot(color: QColor) -> QIcon:
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawEllipse(QRectF(8, 8, 16, 16))
    p.end()
    return QIcon(pixmap)


class StatusIndicator(QToolButton):
    """Pill in the header: monitoring state; a click pauses or resumes."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Status")
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setIconSize(QSize(10, 10))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paused = False
        self.set_paused(False)

    def set_paused(self, paused: bool) -> None:
        self.paused = paused
        self.setIcon(_dot(PAUSED_COLOR if paused else SUCCESS))
        self.setText("Paused" if paused else "Monitoring")
        self.setToolTip(
            "Clipboard monitoring is paused. Click to resume."
            if paused
            else "Clipboard monitoring is on. Click to pause."
        )


class _HoverTracker(QObject):
    """Tells the delegate which row is under the mouse (for the row buttons)."""

    def __init__(self, view: QListView, delegate: HistoryDelegate) -> None:
        super().__init__(view)
        self._view = view
        self._delegate = delegate

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 (Qt API)
        if event.type() == QEvent.Type.MouseMove:
            pos = event.position().toPoint()
            self._set(self._view.indexAt(pos).row(), pos)
        elif event.type() == QEvent.Type.Leave:
            self._set(-1, QPoint(-1, -1))
        return False

    def _set(self, row: int, pos: QPoint) -> None:
        self._delegate.set_hover(row, pos)
        self._view.viewport().update()


class MainWindow(QMainWindow):
    hidden = Signal()
    activate_requested = Signal(int)  # Enter: default action
    action_requested = Signal(int, str)  # copy, paste, copy_plain, details, pin, unpin, delete
    delete_selection_requested = Signal(list)  # several selected items (ids)

    def __init__(
        self, actions: AppActions, thumbnail_loader: Callable[[int], bytes | None] = lambda _i: None
    ) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(480, 640)
        self._build_menus(actions)
        self._all_items: list[ItemSummary] = []
        self.minimize_to_tray = True
        self._search_text: Callable[[ItemSummary], str] = lambda item: item.preview.casefold()

        self._actions = actions
        self._restyle_pending = False

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header: title, monitoring status, settings
        header = QWidget()
        header.setObjectName("Header")
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 8, 8, 8)
        header_layout.setSpacing(6)
        title = QLabel(APP_NAME)
        title.setObjectName("AppTitle")
        self.status = StatusIndicator()
        self.status.clicked.connect(self._toggle_paused)
        self.settings_button = QToolButton()
        self.settings_button.setToolTip("Settings")
        self.settings_button.setAccessibleName("Settings")
        self.settings_button.setIconSize(QSize(18, 18))
        self.settings_button.clicked.connect(actions.settings.trigger)
        header_layout.addWidget(title)
        header_layout.addStretch(1)
        header_layout.addWidget(self.status)
        header_layout.addWidget(self.settings_button)
        layout.addWidget(header)

        # Search and filters
        controls = QWidget()
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(12, 10, 12, 8)
        controls_layout.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self._search_icon = self.search.addAction(
            icons.icon("search"), QLineEdit.ActionPosition.LeadingPosition
        )
        self.search.textChanged.connect(self.apply_filter)
        self.search.installEventFilter(self)
        controls_layout.addWidget(self.search)

        filters = QHBoxLayout()
        filters.setSpacing(6)
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        self._filter_keys: dict[int, str] = {}
        for index, (label, key) in enumerate(FILTERS):
            button = QToolButton()
            button.setObjectName("Chip")
            button.setText(label)
            button.setCheckable(True)
            button.setChecked(key == FILTER_ALL)
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            self.filter_group.addButton(button, index)
            self._filter_keys[index] = key
            filters.addWidget(button)
        filters.addStretch(1)
        self.filter_group.idClicked.connect(lambda _id: self.apply_filter())

        # Shown at the right of the filters while several items are selected (in the same
        # row, so the list does not move when the selection changes)
        self.selection_bar = QWidget()
        self.selection_bar.setObjectName("Toolbar")
        bar_layout = QHBoxLayout(self.selection_bar)
        bar_layout.setContentsMargins(0, 0, 0, 0)
        bar_layout.setSpacing(0)
        self.selection_label = QLabel()
        self.selection_label.setObjectName("Meta")
        bar_layout.addWidget(self.selection_label)
        bar_layout.addSpacing(4)
        self._bar_buttons: list[tuple[QToolButton, str]] = []
        for icon_name, text, action, tooltip in (
            ("copy", "Copy", "copy", "Copy (works with one item at a time)"),
            ("delete", "Delete", "delete", "Delete the selected items (Del)"),
            ("close", "", "clear", "Clear the selection (Esc)"),
        ):
            button = QToolButton()
            button.setText(text)
            button.setToolTip(tooltip)
            button.setAccessibleName(text or tooltip)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setIconSize(QSize(16, 16))
            button.clicked.connect(lambda _c=False, a=action: self._on_bar_action(a))
            button.setEnabled(action != "copy")
            bar_layout.addWidget(button)
            self._bar_buttons.append((button, icon_name))
        self.selection_bar.hide()
        filters.addWidget(self.selection_bar)
        controls_layout.addLayout(filters)
        layout.addWidget(controls)

        # List
        self.model = HistoryModel(thumbnail_loader)
        self.list = QListView()
        self.list.setObjectName("History")
        self.list.setModel(self.model)
        self.list.setSpacing(0)
        self.delegate = HistoryDelegate(self.model, self.list)
        self.list.setItemDelegate(self.delegate)
        # Ctrl+click, Shift+click and Ctrl+A select several items.
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._restoring_selection = False
        self.list.selectionModel().selectionChanged.connect(self._on_selection_changed)
        self.list.setUniformItemSizes(True)
        self.list.setMouseTracking(True)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.doubleClicked.connect(self._on_double_click)
        self.list.installEventFilter(self)
        self.list.viewport().installEventFilter(_HoverTracker(self.list, self.delegate))
        self.delegate.button_clicked.connect(self._on_row_button)

        self.empty_hint = QLabel()
        self.empty_hint.setObjectName("EmptyState")
        self.empty_hint.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_hint.setWordWrap(True)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.empty_hint)
        self.stack.addWidget(self.list)
        layout.addWidget(self.stack, 1)

        self.setCentralWidget(central)

        QShortcut(QKeySequence.StandardKey.Find, self, activated=self.focus_search)

        # Keep relative times ("5 min ago") current while the window is open.
        self._clock = QTimer(self)
        self._clock.setInterval(30_000)
        self._clock.timeout.connect(self.list.viewport().update)
        self._update_icons()
        self.apply_filter()

    # Menus -----------------------------------------------------------------------

    def _build_menus(self, actions: AppActions) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("&File")
        close_action = file_menu.addAction("Close window")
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

    # Items and filtering ---------------------------------------------------------

    def set_search_provider(self, provider: Callable[[ItemSummary], str]) -> None:
        self._search_text = provider

    def set_items(self, items: list[ItemSummary]) -> None:
        self._all_items = items
        self.apply_filter(keep_position=True)

    def current_filter(self) -> str:
        return self._filter_keys[self.filter_group.checkedId()]

    def set_filter(self, key: str) -> None:
        for index, value in self._filter_keys.items():
            if value == key:
                self.filter_group.button(index).setChecked(True)
        self.apply_filter()

    def apply_filter(self, keep_position: bool = False) -> None:
        """Rebuild the visible list. The selected item stays selected. If it is gone (e.g.
        deleted) and keep_position is set, the item now at the same position is selected,
        i.e. the next older one; otherwise the first item."""
        current = self.current_item()
        current_id = current.id if current else None
        old_row = self.list.currentIndex().row()
        selected = self.selected_ids()
        visible = filter_items(
            self._all_items, self.current_filter(), self.search.text(), self._search_text
        )
        self._restoring_selection = True
        try:
            self.model.set_items(visible)
            # Selected items that are still visible stay selected, in the same order.
            kept = [i for i in selected if self.model.row_of(i) >= 0]
            if current_id not in kept:
                current_id = kept[-1] if kept else None
            row = self.model.row_of(current_id) if current_id is not None else -1
            if row < 0:
                row = min(max(old_row, 0), len(visible) - 1) if keep_position else 0
            if visible:
                index = self.model.index(row)
                self.select_row(row)
                selection_model = self.list.selectionModel()
                for item_id in kept:
                    selection_model.select(
                        self.model.index(self.model.row_of(item_id)),
                        QItemSelectionModel.SelectionFlag.Select,
                    )
                self.list.scrollTo(index)
                self.stack.setCurrentWidget(self.list)
        finally:
            self._restoring_selection = False
        self._selection_updated()
        if not visible:
            if self._all_items:
                self.empty_hint.setText("No matching items.")
            else:
                self.empty_hint.setText("No items yet.\nCopy something and it will appear here.")
            self.stack.setCurrentWidget(self.empty_hint)

    def current_item(self) -> ItemSummary | None:
        index = self.list.currentIndex()
        return self.model.item(index.row()) if index.isValid() else None

    # Selection -----------------------------------------------------------------------

    def selected_ids(self) -> list[int]:
        """Selected items, in list order."""
        rows = sorted(index.row() for index in self.list.selectionModel().selectedIndexes())
        return [item.id for row in rows if (item := self.model.item(row)) is not None]

    def _on_selection_changed(self, _selected, _deselected) -> None:
        if not self._restoring_selection:
            self._selection_updated()

    def _selection_updated(self) -> None:
        ids = self.selected_ids()
        multi = len(ids) > 1
        self.delegate.multi_selection = multi
        self.selection_bar.setVisible(multi)
        if multi:
            self.selection_label.setText(f"{len(ids)} selected")
        self.list.viewport().update()

    def clear_selection(self) -> None:
        """Keep only the current item selected."""
        index = self.list.currentIndex()
        if index.isValid():
            self.select_row(index.row())

    def select_row(self, row: int) -> None:
        """Make the row the current and only selected one. (QListView.setCurrentIndex
        would add to the selection while Ctrl or Shift is held.)"""
        self.list.selectionModel().setCurrentIndex(
            self.model.index(row), QItemSelectionModel.SelectionFlag.ClearAndSelect
        )

    def _on_bar_action(self, action: str) -> None:
        if action == "clear":
            self.clear_selection()
        else:
            self._request(action)

    def _request(self, action: str) -> None:
        """Run an action on the current item. With several items selected only Delete is
        available (it deletes all of them)."""
        ids = self.selected_ids()
        if len(ids) > 1:
            if action == "delete":
                self.delete_selection_requested.emit(ids)
        elif action == "activate":
            self._activate_current()
        else:
            self._request_current(action)

    def visible_count(self) -> int:
        return self.model.rowCount()

    def set_compact(self, compact: bool) -> None:
        self.delegate.compact = compact
        self.list.setIconSize(QSize(28, 28) if compact else QSize(40, 40))
        self.model.layoutChanged.emit()

    # Keyboard ----------------------------------------------------------------------

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 (Qt API)
        if event.type() != QEvent.Type.KeyPress:
            return False
        key = event.key()
        if obj is self.search:
            if key in NAVIGATION_KEYS:
                forwarded = QKeyEvent(QEvent.Type.KeyPress, key, event.modifiers())
                QGuiApplication.sendEvent(self.list, forwarded)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._request("activate")
                return True
            if key == Qt.Key.Key_Delete and self.search.cursorPosition() == len(self.search.text()):
                self._request("delete")
                return True
            if event.matches(QKeySequence.StandardKey.SelectAll) and not self.search.text():
                # Ctrl+A in the empty search box selects all items.
                self.list.selectAll()
                return True
        elif obj is self.list:
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._request("activate")
                return True
            if key == Qt.Key.Key_Delete:
                self._request("delete")
                return True
            text = event.text()
            if (
                text
                and text.isprintable()
                and not event.modifiers()
                & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
            ):
                # Typing in the list goes to the search box.
                self.search.setFocus()
                self.search.insert(text)
                return True
        return False

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt API)
        if event.key() == Qt.Key.Key_Escape:
            if len(self.selected_ids()) > 1:
                self.clear_selection()
            else:
                self.hide()
            return
        super().keyPressEvent(event)

    def _activate_current(self) -> None:
        item = self.current_item()
        if item is not None:
            self.activate_requested.emit(item.id)

    def _request_current(self, action: str) -> None:
        item = self.current_item()
        if item is not None:
            self.action_requested.emit(item.id, action)

    def _on_double_click(self, index) -> None:
        item = self.model.item(index.row())
        if item is not None:
            self.action_requested.emit(item.id, "details")

    def _on_row_button(self, item_id: int, action: str) -> None:
        # With several items selected only Delete works; it deletes all of them.
        ids = self.selected_ids()
        if len(ids) > 1 and item_id in ids:
            if action == "delete":
                self.delete_selection_requested.emit(ids)
            return
        # The clicked row becomes the selected one, so that after a delete the selection
        # moves to the next item below it.
        row = self.model.row_of(item_id)
        if row >= 0:
            self.select_row(row)
        self.action_requested.emit(item_id, action)

    def _context_menu(self, pos) -> None:
        index = self.list.indexAt(pos)
        item = self.model.item(index.row()) if index.isValid() else None
        if item is None:
            return
        ids = self.selected_ids()
        if len(ids) > 1 and item.id in ids:
            self._selection_menu(ids, pos)
            return
        self.select_row(index.row())
        menu = QMenu(self)
        entries = [("Copy", "copy"), ("Paste", "paste")]
        if item.kind != "image" and item.has_formatting:
            entries.append(("Copy as plain text", "copy_plain"))
        entries.append(("Open details", "details"))
        for label, action in entries:
            menu.addAction(label, lambda a=action: self.action_requested.emit(item.id, a))
        menu.addSeparator()
        pin_label, pin_action = ("Unpin", "unpin") if item.pinned else ("Pin", "pin")
        menu.addAction(pin_label, lambda: self.action_requested.emit(item.id, pin_action))
        menu.addAction("Delete", lambda: self.action_requested.emit(item.id, "delete"))
        menu.addSeparator()
        menu.addAction("Select all (Ctrl+A)", self.list.selectAll)
        menu.exec(self.list.viewport().mapToGlobal(pos))

    def _selection_menu(self, ids: list[int], pos) -> None:
        menu = QMenu(self)
        menu.addAction(
            f"Delete {len(ids)} items", lambda: self.delete_selection_requested.emit(ids)
        )
        menu.addSeparator()
        menu.addAction("Select all (Ctrl+A)", self.list.selectAll)
        menu.addAction("Clear selection (Esc)", self.clear_selection)
        menu.exec(self.list.viewport().mapToGlobal(pos))

    # Window ------------------------------------------------------------------------

    def focus_search(self) -> None:
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    def set_paused(self, paused: bool) -> None:
        self.status.set_paused(paused)

    def _toggle_paused(self) -> None:
        if self.status.paused:
            self._actions.resume_monitoring.trigger()
        else:
            self._actions.pause_monitoring.trigger()

    # Theme -------------------------------------------------------------------------

    def _update_icons(self) -> None:
        self.settings_button.setIcon(icons.icon("settings"))
        for button, icon_name in self._bar_buttons:
            button.setIcon(icons.icon(icon_name))
        self._search_icon.setIcon(icons.icon("search", self.delegate.colors.subtle_text))

    def _restyle(self) -> None:
        """Follow a theme or accent color change while the app runs."""
        self._restyle_pending = False
        refresh_app_stylesheet()
        self.delegate.refresh_colors()
        self._update_icons()
        self.list.viewport().update()

    def show_on_cursor_screen(self) -> None:
        """Show the window centred on the monitor where the mouse cursor is."""
        if not self.isVisible():
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            area = screen.availableGeometry()
            frame = self.frameGeometry()
            frame.moveCenter(area.center())
            self.move(frame.topLeft())
            if self.model.rowCount():
                self.select_row(0)
                self.list.scrollToTop()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        self.focus_search()

    def showEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().showEvent(event)
        self._clock.start()
        self.list.viewport().update()

    def changeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().changeEvent(event)
        if event.type() in THEME_EVENTS and not getattr(self, "_restyle_pending", True):
            self._restyle_pending = True
            QTimer.singleShot(0, self._restyle)
        if (
            event.type() == QEvent.Type.WindowStateChange
            and self.isMinimized()
            and self.minimize_to_tray
        ):
            # Minimize to the tray: hide instead of leaving a taskbar button.
            QTimer.singleShot(0, self._hide_minimized)

    def _hide_minimized(self) -> None:
        self.hide()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)

    def hideEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().hideEvent(event)
        self._clock.stop()
        self.hidden.emit()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt API)
        # Closing the window never stops monitoring; the app keeps running in the tray.
        event.ignore()
        self.hide()
