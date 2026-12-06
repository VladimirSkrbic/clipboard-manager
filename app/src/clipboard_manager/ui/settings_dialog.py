"""Settings dialog: General, History, Appearance, Privacy & Security."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from clipboard_manager import APP_NAME
from clipboard_manager.history import RETENTION_SECONDS
from clipboard_manager.settings import (
    DEFAULT_HOTKEY,
    MAX_ITEM_SIZE_MB_RANGE,
    MAX_ITEMS_CHOICES,
    MAX_STORAGE_MB_RANGE,
    Settings,
)
from clipboard_manager.ui.history_view import format_size

RETENTION_LABELS = {
    "24h": "24 hours",
    "7d": "7 days",
    "30d": "30 days",
    "90d": "90 days",
    "never": "Never",
}


@dataclass
class SettingsContext:
    """What the dialog needs from the rest of the app."""

    autostart_enabled: bool
    default_data_dir: Path
    usage: Callable[[], tuple[int, int]]  # (items, bytes)
    clear_history: Callable[[bool], int]  # include pinned -> deleted count
    remove_all_data: Callable[[], None]
    running_apps: Callable[[], list[str]]


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet("color: palette(placeholder-text);")
    return label


def limits_are_stricter(old: Settings, new: Settings) -> bool:
    """True if the new history limits may delete items that the old ones kept."""
    if new.max_items and (old.max_items == 0 or new.max_items < old.max_items):
        return True
    if new.max_storage_mb < old.max_storage_mb:
        return True
    old_ret, new_ret = RETENTION_SECONDS[old.retention], RETENTION_SECONDS[new.retention]
    return new_ret is not None and (old_ret is None or new_ret < old_ret)


class SettingsDialog(QDialog):
    def __init__(
        self, settings: Settings, context: SettingsContext, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._original = settings
        self._context = context
        self._data_location = settings.data_location
        self.setWindowTitle(f"{APP_NAME} Settings")
        self.setMinimumWidth(540)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._general_tab(settings), "General")
        self.tabs.addTab(self._history_tab(settings), "History")
        self.tabs.addTab(self._appearance_tab(settings), "Appearance")
        self.tabs.addTab(self._privacy_tab(settings), "Privacy && Security")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        layout.addWidget(buttons)

    # Tabs ------------------------------------------------------------------------

    def _general_tab(self, s: Settings) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)

        self.autostart = QCheckBox("Start automatically with Windows")
        self.autostart.setChecked(self._context.autostart_enabled)
        self.autostart.setToolTip("Adds a shortcut to your Startup folder. No registry changes.")
        self.start_minimized = QCheckBox("Start minimized (only the tray icon)")
        self.start_minimized.setChecked(s.start_minimized)
        self.minimize_to_tray = QCheckBox("Minimize to system tray")
        self.minimize_to_tray.setChecked(s.minimize_to_tray)
        self.close_after_select = QCheckBox("Close window after selecting an item")
        self.close_after_select.setChecked(s.close_after_select)
        for box in (
            self.autostart,
            self.start_minimized,
            self.minimize_to_tray,
            self.close_after_select,
        ):
            form.addRow(box)

        self.default_action = QComboBox()
        self.default_action.addItem("Copy (paste yourself with Ctrl+V)", "copy")
        self.default_action.addItem("Paste into the previous application", "paste")
        self.default_action.setCurrentIndex(max(0, self.default_action.findData(s.default_action)))
        form.addRow("Default action:", self.default_action)

        self.hotkey_edit = QKeySequenceEdit(QKeySequence(s.global_hotkey))
        self.hotkey_edit.setMaximumSequenceLength(1)
        reset = QPushButton("Reset")
        reset.setToolTip(f"Reset to {DEFAULT_HOTKEY}")
        reset.clicked.connect(lambda: self.hotkey_edit.setKeySequence(QKeySequence(DEFAULT_HOTKEY)))
        row = QHBoxLayout()
        row.addWidget(self.hotkey_edit, 1)
        row.addWidget(reset)
        form.addRow("Global keyboard shortcut:", row)
        form.addRow("", _hint("Opens the clipboard history from any application."))
        return page

    def _history_tab(self, s: Settings) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)

        self.max_items = QComboBox()
        for value in MAX_ITEMS_CHOICES:
            self.max_items.addItem("Unlimited" if value == 0 else f"{value:,}", value)
        self.max_items.setCurrentIndex(max(0, self.max_items.findData(s.max_items)))
        form.addRow("Maximum number of saved items:", self.max_items)

        self.max_storage = QSpinBox()
        self.max_storage.setRange(*MAX_STORAGE_MB_RANGE)
        self.max_storage.setSuffix(" MB")
        self.max_storage.setValue(s.max_storage_mb)
        form.addRow("Maximum storage size:", self.max_storage)

        self.max_item_size = QSpinBox()
        self.max_item_size.setRange(*MAX_ITEM_SIZE_MB_RANGE)
        self.max_item_size.setSuffix(" MB")
        self.max_item_size.setValue(s.max_item_size_mb)
        form.addRow("Maximum individual item size:", self.max_item_size)

        self.retention = QComboBox()
        for key, label in RETENTION_LABELS.items():
            self.retention.addItem(label, key)
        self.retention.setCurrentIndex(max(0, self.retention.findData(s.retention)))
        form.addRow("Automatic deletion period:", self.retention)
        form.addRow(
            "",
            _hint(
                "Pinned items are never deleted automatically. If they alone exceed the "
                "storage size, you are notified."
            ),
        )

        self.remove_duplicates = QCheckBox("Remove duplicates (move the existing item to the top)")
        self.remove_duplicates.setChecked(s.remove_duplicates)
        self.save_text = QCheckBox("Save text")
        self.save_text.setChecked(s.save_text)
        self.save_images = QCheckBox("Save images")
        self.save_images.setChecked(s.save_images)
        self.save_formatted = QCheckBox("Save formatted content (HTML, RTF)")
        self.save_formatted.setChecked(s.save_formatted)
        for box in (self.remove_duplicates, self.save_text, self.save_images, self.save_formatted):
            form.addRow(box)

        self.usage_label = _hint("")
        form.addRow("Currently stored:", self.usage_label)
        self._update_usage()
        return page

    def _appearance_tab(self, s: Settings) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        theme_box = QGroupBox("Theme")
        theme_layout = QVBoxLayout(theme_box)
        self.theme_group = QButtonGroup(self)
        for key, label in (
            ("light", "Light Mode"),
            ("dark", "Dark Mode"),
            ("system", "Follow Windows Theme"),
        ):
            radio = QRadioButton(label)
            radio.setProperty("value", key)
            radio.setChecked(s.theme == key)
            self.theme_group.addButton(radio)
            theme_layout.addWidget(radio)

        density_box = QGroupBox("List")
        density_layout = QVBoxLayout(density_box)
        self.density_group = QButtonGroup(self)
        for key, label in (("compact", "Compact View"), ("comfortable", "Comfortable View")):
            radio = QRadioButton(label)
            radio.setProperty("value", key)
            radio.setChecked(s.density == key)
            self.density_group.addButton(radio)
            density_layout.addWidget(radio)

        layout.addWidget(theme_box)
        layout.addWidget(density_box)
        layout.addStretch(1)
        return page

    def _privacy_tab(self, s: Settings) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        self.paused = QCheckBox("Pause clipboard monitoring")
        self.paused.setChecked(s.monitoring_paused)
        layout.addWidget(self.paused)

        excluded_box = QGroupBox("Excluded applications")
        excluded_outer = QVBoxLayout(excluded_box)
        excluded_layout = QHBoxLayout()
        self.excluded = QListWidget()
        self.excluded.addItems(s.excluded_apps)
        self.excluded.setMaximumHeight(110)
        excluded_buttons = QVBoxLayout()
        add = QPushButton("Add…")
        add.clicked.connect(self._add_excluded)
        remove = QPushButton("Remove")
        remove.clicked.connect(self._remove_excluded)
        excluded_buttons.addWidget(add)
        excluded_buttons.addWidget(remove)
        excluded_buttons.addStretch(1)
        excluded_layout.addWidget(self.excluded, 1)
        excluded_layout.addLayout(excluded_buttons)
        excluded_outer.addLayout(excluded_layout)
        excluded_outer.addWidget(
            _hint(
                "Content copied from these programs is not recorded, when the program can be "
                "identified reliably."
            )
        )
        layout.addWidget(excluded_box)

        clear_box = QGroupBox("Clear history")
        clear_layout = QHBoxLayout(clear_box)
        clear = QPushButton("Clear History")
        clear.clicked.connect(lambda: self._clear(False))
        clear_all = QPushButton("Clear History Including Pinned Items")
        clear_all.clicked.connect(lambda: self._clear(True))
        clear_layout.addWidget(clear)
        clear_layout.addWidget(clear_all)
        clear_layout.addStretch(1)
        layout.addWidget(clear_box)

        location_box = QGroupBox("Local data storage location")
        location_layout = QHBoxLayout(location_box)
        self.location = QLineEdit()
        self.location.setReadOnly(True)
        change = QPushButton("Change…")
        change.clicked.connect(self._change_location)
        default = QPushButton("Use Default")
        default.clicked.connect(lambda: self._set_location(""))
        location_layout.addWidget(self.location, 1)
        location_layout.addWidget(change)
        location_layout.addWidget(default)
        layout.addWidget(location_box)
        self._set_location(self._data_location)

        remove_box = QGroupBox("Remove the app")
        remove_layout = QHBoxLayout(remove_box)
        remove_all = QPushButton("Remove All App Data…")
        remove_all.clicked.connect(self._remove_all)
        remove_layout.addWidget(
            _hint("Deletes history, settings, logs and the autostart shortcut, then exits."), 1
        )
        remove_layout.addWidget(remove_all)
        layout.addWidget(remove_box)
        layout.addStretch(1)
        return page

    # Privacy actions ------------------------------------------------------------------

    def _add_excluded(self) -> None:
        apps = [a for a in self._context.running_apps() if not self._is_excluded(a)]
        name, ok = QInputDialog.getItem(
            self,
            "Exclude Application",
            "Program file name (choose a running program or type one, e.g. KeePass.exe):",
            apps,
            0,
            True,
        )
        name = name.strip()
        if not ok or not name:
            return
        if not name.lower().endswith(".exe"):
            name += ".exe"
        if not self._is_excluded(name):
            self.excluded.addItem(name)

    def _is_excluded(self, name: str) -> bool:
        return any(
            self.excluded.item(i).text().casefold() == name.casefold()
            for i in range(self.excluded.count())
        )

    def _remove_excluded(self) -> None:
        for item in self.excluded.selectedItems():
            self.excluded.takeItem(self.excluded.row(item))

    def _clear(self, include_pinned: bool) -> None:
        what = "all items, including pinned items" if include_pinned else "all unpinned items"
        answer = QMessageBox.question(
            self,
            APP_NAME,
            f"Delete {what} from the clipboard history?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            count = self._context.clear_history(include_pinned)
            self._update_usage()
            QMessageBox.information(self, APP_NAME, f"{count:,} item(s) deleted.")

    def _change_location(self) -> None:
        start = self._data_location or str(self._context.default_data_dir)
        folder = QFileDialog.getExistingDirectory(self, "Choose Data Folder", start)
        if folder:
            self._set_location(folder)

    def _set_location(self, location: str) -> None:
        if location and Path(location) == self._context.default_data_dir:
            location = ""
        self._data_location = location
        self.location.setText(location or f"{self._context.default_data_dir} (default)")
        self.location.setCursorPosition(0)
        self.location.setToolTip(self.location.text())

    def _remove_all(self) -> None:
        answer = QMessageBox.warning(
            self,
            APP_NAME,
            "Delete the clipboard history (including pinned items), all settings, the log "
            "files and the autostart shortcut, and close the app?\n\n"
            "The program file itself is not deleted; you can delete it afterwards.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.reject()
            self._context.remove_all_data()

    def _update_usage(self) -> None:
        count, size = self._context.usage()
        self.usage_label.setText(f"{count:,} item(s), {format_size(size)}")

    # Result ---------------------------------------------------------------------------

    def hotkey_text(self) -> str:
        return self.hotkey_edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)

    def autostart_requested(self) -> bool:
        return self.autostart.isChecked()

    def result_settings(self) -> Settings:
        """A copy of the settings with the edited values. The hotkey is not included: the
        caller checks it, because it may be in use by another application."""
        theme = self.theme_group.checkedButton()
        density = self.density_group.checkedButton()
        return replace(
            self._original,
            start_minimized=self.start_minimized.isChecked(),
            minimize_to_tray=self.minimize_to_tray.isChecked(),
            close_after_select=self.close_after_select.isChecked(),
            default_action=self.default_action.currentData(),
            max_items=self.max_items.currentData(),
            max_storage_mb=self.max_storage.value(),
            max_item_size_mb=self.max_item_size.value(),
            retention=self.retention.currentData(),
            remove_duplicates=self.remove_duplicates.isChecked(),
            save_text=self.save_text.isChecked(),
            save_images=self.save_images.isChecked(),
            save_formatted=self.save_formatted.isChecked(),
            theme=theme.property("value") if theme else self._original.theme,
            density=density.property("value") if density else self._original.density,
            monitoring_paused=self.paused.isChecked(),
            excluded_apps=[self.excluded.item(i).text() for i in range(self.excluded.count())],
            data_location=self._data_location,
        )

    def accept(self) -> None:
        if limits_are_stricter(self._original, self.result_settings()):
            answer = QMessageBox.question(
                self,
                APP_NAME,
                "The new history limits are stricter. Older unpinned items that exceed them "
                "will be deleted now. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.tabs.setCurrentIndex(1)
                return
        super().accept()
