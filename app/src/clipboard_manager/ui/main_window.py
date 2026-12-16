"""Main history window (DCXI look): action bar, the item list on the left, a preview of
the selected item on the desk, and a status bar."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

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
    QAction,
    QCloseEvent,
    QColor,
    QCursor,
    QGuiApplication,
    QIcon,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPixmap,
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
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from clipboard_manager import APP_NAME
from clipboard_manager.actions import AppActions
from clipboard_manager.store import ItemSummary
from clipboard_manager.theme import PAUSED, SUCCESS, icon_color, refresh_app_stylesheet
from clipboard_manager.ui import icons
from clipboard_manager.ui.detail_dialogs import save_image_as
from clipboard_manager.ui.history_view import (
    FILTER_ALL,
    FILTERS,
    KIND_LABELS,
    HistoryDelegate,
    HistoryModel,
    filter_items,
    format_size,
    format_timestamp,
)
from clipboard_manager.ui.preview import PreviewDesk

NAVIGATION_KEYS = {
    Qt.Key.Key_Up,
    Qt.Key.Key_Down,
    Qt.Key.Key_PageUp,
    Qt.Key.Key_PageDown,
}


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
    """Pill in the status bar: monitoring state; a click pauses or resumes."""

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
        self.setIcon(_dot(PAUSED if paused else SUCCESS))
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


@dataclass
class PreviewData:
    text: str = ""
    html: str | None = None
    png: bytes | None = None


PreviewLoader = Callable[[ItemSummary], PreviewData | None]


class MainWindow(QMainWindow):
    hidden = Signal()
    activate_requested = Signal(int)  # Enter: default action
    action_requested = Signal(int, str)  # copy, paste, copy_plain, details, pin, unpin, delete
    delete_selection_requested = Signal(list)  # several selected items (ids)
    text_view_changed = Signal(str)  # "formatted" or "plain"
    copy_text_requested = Signal(str)  # text selected in the preview, copied with Ctrl+C

    def __init__(
        self,
        actions: AppActions,
        thumbnail_loader: Callable[[int], bytes | None] = lambda _i: None,
        preview_loader: PreviewLoader | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1000, 660)
        self.setMinimumSize(720, 460)
        self._all_items: list[ItemSummary] = []
        self.minimize_to_tray = True
        self._search_text: Callable[[ItemSummary], str] = lambda item: item.preview.casefold()
        self._preview_loader = preview_loader
        self._preview_key: tuple | None = None
        self.text_view = "formatted"

        self._actions = actions
        self._restyle_pending = False
        self._icon_actions: list[tuple[QAction, str]] = []
        self._create_actions()
        self._build_menus(actions)
        self._build_toolbar(actions)

        # Library pane (left): search, filters, count and the item cards
        library = QWidget()
        library.setObjectName("Library")
        library.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        library.setMinimumWidth(340)
        library_layout = QVBoxLayout(library)
        library_layout.setContentsMargins(0, 0, 0, 0)
        library_layout.setSpacing(0)

        controls = QWidget()
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(12, 10, 12, 8)
        controls_layout.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search text and source app (Ctrl+F)")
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
        self.count_label = QLabel()
        self.count_label.setObjectName("Meta")
        filters.addWidget(self.count_label)
        self.filter_group.idClicked.connect(lambda _id: self.apply_filter())
        controls_layout.addLayout(filters)
        library_layout.addWidget(controls)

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
        self.list.selectionModel().currentChanged.connect(lambda *_: self._selection_updated())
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
        library_layout.addWidget(self.stack, 1)

        # Preview (right): the selected item on the desk
        self.desk = PreviewDesk()
        self.desk.copy_text.connect(self.copy_text_requested)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("Main")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(1)
        self.splitter.addWidget(library)
        self.splitter.addWidget(self.desk)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([420, 580])
        self.setCentralWidget(self.splitter)

        # Status bar: facts about the selected item; monitoring state on the right
        status_bar = QStatusBar()
        status_bar.setObjectName("StatusBar")
        status_bar.setSizeGripEnabled(False)
        self.info_label = QLabel()
        status_bar.addWidget(self.info_label, 1)
        self.status = StatusIndicator()
        self.status.clicked.connect(self._toggle_paused)
        status_bar.addPermanentWidget(self.status)
        self.setStatusBar(status_bar)

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(40)  # browsing with the arrow keys stays smooth
        self._preview_timer.timeout.connect(self._update_preview)

        # Keep relative times ("5 min ago") current while the window is open.
        self._clock = QTimer(self)
        self._clock.setInterval(30_000)
        self._clock.timeout.connect(self.list.viewport().update)
        self._update_icons()
        self.apply_filter()

    # Actions, menus and toolbar -----------------------------------------------------------

    def _action(self, name: str, text: str, icon_text: str, tooltip: str, handler) -> QAction:
        action = QAction(text, self)
        action.setIconText(icon_text)
        action.setToolTip(tooltip)
        action.triggered.connect(handler)
        self._icon_actions.append((action, name))
        return action

    def _create_actions(self) -> None:
        request = self._request
        self.copy_action = self._action(
            "copy", "&Copy\tEnter", "Copy", "Copy (Enter)", lambda: request("copy")
        )
        self.paste_action = self._action(
            "paste",
            "&Paste into previous window",
            "Paste",
            "Paste into the window you were working in",
            lambda: request("paste"),
        )
        self.copy_plain_action = self._action(
            "text",
            "Copy as plain &text",
            "Plain text",
            "Copy as plain text, without formatting",
            lambda: request("copy_plain"),
        )
        self.pin_action = self._action(
            "pin", "P&in", "Pin", "Pin: never deleted automatically", self._toggle_pin
        )
        self.delete_action = self._action(
            "delete", "&Delete\tDel", "Delete", "Delete (Del)", lambda: request("delete")
        )
        self.details_action = self._action(
            "details",
            "&Open in window",
            "Open",
            "Open in a separate window (double-click)",
            lambda: request("details"),
        )
        self.save_action = self._action(
            "save", "&Save image as…", "Save as", "Save the image as a file", self._save_image
        )
        self.formatted_action = self._action(
            "format",
            "Show &formatting",
            "Formatted",
            "Show formatted text with its formatting, or as plain text",
            self._toggle_formatted,
        )
        self.formatted_action.setCheckable(True)
        self.formatted_action.setChecked(True)
        self.fit_action = self._action(
            "fit",
            "&Fit to window",
            "Fit",
            "Fit the image to the window",
            lambda: self.desk.set_fit(True),
        )
        self.actual_action = self._action(
            "actual",
            "&Actual size (100%)",
            "100%",
            "Actual size (100%)",
            lambda: self.desk.set_fit(False),
        )
        self.select_all_action = QAction("Select &all\tCtrl+A", self)
        self.select_all_action.triggered.connect(self.list_select_all)
        self.find_action = QAction("&Find", self)
        self.find_action.setShortcut(QKeySequence.StandardKey.Find)
        self.find_action.triggered.connect(self.focus_search)
        self.addAction(self.find_action)

    def _build_menus(self, actions: AppActions) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("&File")
        file_menu.addAction(self.save_action)
        file_menu.addSeparator()
        file_menu.addAction(actions.settings)
        file_menu.addSeparator()
        close_action = file_menu.addAction("Close window\tEsc")
        close_action.triggered.connect(self.hide)
        file_menu.addAction(actions.exit)

        edit_menu = bar.addMenu("&Edit")
        edit_menu.addAction(self.copy_action)
        edit_menu.addAction(self.paste_action)
        edit_menu.addAction(self.copy_plain_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.pin_action)
        edit_menu.addAction(self.delete_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.select_all_action)
        edit_menu.addAction(self.find_action)

        view_menu = bar.addMenu("&View")
        view_menu.addAction(self.formatted_action)
        view_menu.addSeparator()
        view_menu.addAction(self.fit_action)
        view_menu.addAction(self.actual_action)
        view_menu.addSeparator()
        view_menu.addAction(self.details_action)

        history_menu = bar.addMenu("&History")
        history_menu.addAction(actions.pause_monitoring)
        history_menu.addAction(actions.resume_monitoring)
        history_menu.addSeparator()
        history_menu.addAction(actions.clear_history)

        help_menu = bar.addMenu("&Help")
        help_menu.addAction(actions.about)

    def _build_toolbar(self, actions: AppActions) -> None:
        bar = QToolBar("Actions")
        bar.setObjectName("Tools")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setIconSize(QSize(20, 20))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        groups = [
            [self.paste_action, self.copy_plain_action],
            [self.pin_action, self.delete_action],
            [self.formatted_action, self.fit_action, self.actual_action],
            [self.details_action, self.save_action],
        ]
        for number, group in enumerate(groups):
            if number:
                bar.addSeparator()
            for action in group:
                bar.addAction(action)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(spacer)
        self.settings_tool = QAction(self)
        self.settings_tool.setToolTip("Settings")
        self.settings_tool.triggered.connect(actions.settings.trigger)
        self._icon_actions.append((self.settings_tool, "settings"))
        bar.addAction(self.settings_tool)
        bar.addAction(self.copy_action)
        for action in (
            self.fit_action,
            self.actual_action,
            self.details_action,
            self.settings_tool,
        ):
            bar.widgetForAction(action).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        bar.widgetForAction(self.copy_action).setObjectName("primary")
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, bar)
        self.toolbar = bar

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
        self._update_count()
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
        self.delegate.multi_selection = len(ids) > 1
        self._update_count()
        self._update_actions()
        self._update_info()
        self._preview_timer.start()
        self.list.viewport().update()

    def _update_count(self) -> None:
        selected = len(self.selected_ids())
        visible, total = self.model.rowCount(), len(self._all_items)
        if selected > 1:
            text = f"{selected} selected"
        elif visible == total:
            text = f"{total} item{'s' if total != 1 else ''}"
        else:
            text = f"{visible} of {total}"
        self.count_label.setText(text)

    def _single_item(self) -> ItemSummary | None:
        """The current item, or None while several items (or none) are selected."""
        return self.current_item() if len(self.selected_ids()) == 1 else None

    def _update_actions(self) -> None:
        """Commands that cannot act right now look disabled (no dead clicks)."""
        item = self._single_item()
        single = item is not None
        image = single and item.kind == "image"
        formatted = single and item.kind != "image" and item.has_formatting
        for action in (self.copy_action, self.paste_action, self.pin_action, self.details_action):
            action.setEnabled(single)
        self.copy_plain_action.setEnabled(formatted)
        self.formatted_action.setEnabled(formatted)
        for action in (self.save_action, self.fit_action, self.actual_action):
            action.setEnabled(image)
        self.delete_action.setEnabled(bool(self.selected_ids()))
        pinned = single and item.pinned
        self.pin_action.setText("Unp&in" if pinned else "P&in")
        self.pin_action.setIconText("Unpin" if pinned else "Pin")
        self.pin_action.setToolTip(
            "Unpin: can be deleted automatically again"
            if pinned
            else "Pin: never deleted automatically"
        )
        self._set_icon(self.pin_action, "unpin" if pinned else "pin")

    def _update_info(self) -> None:
        ids = self.selected_ids()
        item = self._single_item()
        if len(ids) > 1:
            text = f"{len(ids)} items selected. Press Del to delete them."
        elif item is None:
            text = ""
        else:
            parts = [KIND_LABELS.get(item.kind, item.kind)]
            if item.kind == "image" and item.width and item.height:
                parts.append(f"{item.width} × {item.height} px")
            parts.append(format_size(item.size))
            if item.has_formatting:
                parts.append("formatted")
            parts.append(f"copied {format_timestamp(item.copied_at)}")
            if item.source_app:
                parts.append(f"from {item.source_app}")
            if item.pinned:
                parts.append("pinned")
            text = "  •  ".join(parts)
        self.info_label.setText(text)

    def _update_preview(self) -> None:
        ids = self.selected_ids()
        item = self._single_item()
        if len(ids) > 1:
            key: tuple = ("multi", len(ids))
            if key != self._preview_key:
                self.desk.show_hint(f"{len(ids)} items selected")
        elif item is None:
            key = ("none", bool(self._all_items))
            if key != self._preview_key:
                self.desk.show_hint("" if self._all_items else "Copied items appear here.")
        else:
            key = ("item", item.id, self.text_view)
            if key != self._preview_key:
                data = self._preview_loader(item) if self._preview_loader else None
                if data is None:
                    self.desk.show_text(item.preview, None, False)
                elif data.png is not None:
                    self.desk.show_image(data.png)
                else:
                    self.desk.show_text(data.text, data.html, self.text_view == "formatted")
        self._preview_key = key

    def refresh_preview(self) -> None:
        """Load the preview again (e.g. after the item's content was changed)."""
        self._preview_key = None
        self._update_preview()

    def set_text_view(self, mode: str) -> None:
        self.text_view = mode
        self.formatted_action.setChecked(mode == "formatted")
        self._update_preview()

    def _toggle_formatted(self) -> None:
        mode = "formatted" if self.formatted_action.isChecked() else "plain"
        self.text_view = mode
        self._update_preview()
        self.text_view_changed.emit(mode)

    def _toggle_pin(self) -> None:
        item = self._single_item()
        if item is not None:
            self.action_requested.emit(item.id, "unpin" if item.pinned else "pin")

    def _save_image(self) -> None:
        item = self._single_item()
        if item is None or item.kind != "image" or self._preview_loader is None:
            return
        data = self._preview_loader(item)
        if data is not None and data.png:
            save_image_as(self, data.png)

    def list_select_all(self) -> None:
        self.list.selectAll()
        self.list.setFocus()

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
                self.list_select_all()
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

    def _set_icon(self, action: QAction, name: str) -> None:
        c = self.delegate.colors
        color = c.accent_text if action is self.copy_action else icon_color(name, c)
        action.setIcon(icons.icon(name, color))

    def _update_icons(self) -> None:
        """Icons in their group colors; rebuilt after a theme change."""
        for action, name in self._icon_actions:
            if action is self.pin_action:
                item = self._single_item()
                name = "unpin" if item is not None and item.pinned else "pin"
            self._set_icon(action, name)
        self._search_icon.setIcon(icons.icon("search", self.delegate.colors.subtle_text))

    def _restyle(self) -> None:
        """Follow a theme or accent color change while the app runs."""
        self._restyle_pending = False
        refresh_app_stylesheet()
        self.delegate.refresh_colors()
        self._update_icons()
        self.list.viewport().update()
        self.desk.sheet.update()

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
