"""Application controller: wires the tray, the window, the global hotkey and the settings."""

from __future__ import annotations

import contextlib
import logging
import os
import shutil
import time
from dataclasses import fields, replace
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from clipboard_manager import APP_NAME
from clipboard_manager.actions import AppActions
from clipboard_manager.appearance import apply_theme
from clipboard_manager.history import HistoryService
from clipboard_manager.icons import make_icon
from clipboard_manager.monitor import ClipboardMonitor
from clipboard_manager.paths import AppPaths
from clipboard_manager.settings import Settings, save_settings
from clipboard_manager.store import ItemSummary
from clipboard_manager.ui.about import about_dialog
from clipboard_manager.ui.detail_dialogs import ImageDetailDialog, TextDetailDialog
from clipboard_manager.ui.first_launch import FirstLaunchDialog
from clipboard_manager.ui.main_window import MainWindow, PreviewData
from clipboard_manager.ui.settings_dialog import SettingsContext, SettingsDialog
from clipboard_manager.ui.toast import Toast
from clipboard_manager.win32 import api
from clipboard_manager.win32 import input as win_input
from clipboard_manager.win32.hotkey import HotkeyRegistration, parse_hotkey
from clipboard_manager.win32.message_window import MessageWindow
from clipboard_manager.win32.processes import running_window_apps
from clipboard_manager.win32.shortcut import Autostart
from clipboard_manager.win32.single_instance import show_history_message_id

log = logging.getLogger(__name__)

LIMITS_INTERVAL_MS = 60 * 60 * 1000
PASTE_DELAY_MS = 120
STORAGE_WARNING_INTERVAL_S = 60 * 60


class AppController(QObject):
    def __init__(self, app: QApplication, settings: Settings, paths: AppPaths) -> None:
        super().__init__()
        self._app = app
        self.settings = settings
        self.paths = paths
        self._icon_active = make_icon(paused=False)
        self._icon_paused = make_icon(paused=True)
        app.setWindowIcon(self._icon_active)

        self.actions = AppActions(self)
        self.actions.open_history.triggered.connect(self.open_history)
        self.actions.pause_monitoring.triggered.connect(lambda: self.set_paused(True))
        self.actions.resume_monitoring.triggered.connect(lambda: self.set_paused(False))
        self.actions.clear_history.triggered.connect(self.clear_history)
        self.actions.settings.triggered.connect(self.open_settings)
        self.actions.about.triggered.connect(self.show_about)
        self.actions.exit.triggered.connect(self.exit)

        self.history, was_reset = HistoryService.open(self._data_dir(), settings)
        self.history.changed.connect(self.refresh_list)
        self.history.index_ready.connect(lambda: self.window.apply_filter())
        self.history.storage_over_limit.connect(self._warn_storage_over_limit)
        self._history_was_reset = was_reset
        self._last_storage_warning = 0.0
        self._items_by_id: dict[int, ItemSummary] = {}
        self._details: list = []
        self._paste_target = 0
        self._toast: Toast | None = None

        # The store object changes when the data location is moved, so look it up each time.
        self.window = MainWindow(
            self.actions,
            lambda i: self.history.store.get_thumbnail(i),
            self._preview_data,
        )
        self.window.set_search_provider(self.history.search_text)
        self.window.set_text_view(settings.text_view)
        self.window.text_view_changed.connect(self._set_text_view)
        self.window.copy_text_requested.connect(self.copy_text)
        self.autostart = Autostart()
        self._removing = False
        self._list_outdated = True
        self.window.activate_requested.connect(self.activate_item)
        self.window.action_requested.connect(self.item_action)
        self.window.delete_selection_requested.connect(self.delete_items)

        self.tray = QSystemTrayIcon(self._icon_active, self)
        menu = QMenu()
        menu.addAction(self.actions.open_history)
        menu.addSeparator()
        menu.addAction(self.actions.pause_monitoring)
        menu.addAction(self.actions.resume_monitoring)
        menu.addAction(self.actions.clear_history)
        menu.addSeparator()
        menu.addAction(self.actions.settings)
        menu.addSeparator()
        menu.addAction(self.actions.exit)
        self._tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)

        self.messages = MessageWindow()
        self.hotkey = HotkeyRegistration(self.messages.hwnd)
        self.messages.on(api.WM_HOTKEY, self._on_hotkey)
        self.messages.on(show_history_message_id(), lambda _msg: self.open_history())

        self.monitor = ClipboardMonitor(self.messages, lambda: self.settings.monitoring_paused)
        self.monitor.snapshot_ready.connect(self.history.submit)

        self._limits_timer = QTimer(self)
        self._limits_timer.setInterval(LIMITS_INTERVAL_MS)
        self._limits_timer.timeout.connect(self.history.apply_limits_async)

        self._apply_paused_state()

    # Lifecycle -----------------------------------------------------------------

    def start(self) -> bool:
        """Start the app. Returns False if the user chose Exit on the first-launch screen."""
        self._apply_appearance()
        try:
            self.autostart.refresh()
        except OSError:
            log.warning("Autostart shortcut could not be updated", exc_info=True)
        hotkey_ok = self._register_hotkey(
            self.settings.global_hotkey, notify=self.settings.first_launch_done
        )
        if not self.settings.first_launch_done and not self._first_launch(hotkey_ok):
            log.info("First launch cancelled")
            return False
        self.tray.show()
        self.monitor.start()
        self.history.apply_limits_async()
        self.history.build_index_async()
        self._limits_timer.start()
        self.refresh_list()
        if self._history_was_reset:
            self._notify(
                "The clipboard history could not be opened and was reset. "
                "The old files were kept in the data folder.",
                QSystemTrayIcon.MessageIcon.Warning,
            )
        if not self.settings.start_minimized or not QSystemTrayIcon.isSystemTrayAvailable():
            self.open_history()
        log.info("Started (monitoring %s)", "paused" if self.settings.monitoring_paused else "on")
        return True

    def _first_launch(self, hotkey_ok: bool) -> bool:
        dialog = FirstLaunchDialog(self.hotkey.current.text if hotkey_ok else None)
        dialog.setWindowIcon(self._icon_active)
        if dialog.exec() != FirstLaunchDialog.DialogCode.Accepted:
            return False
        self.settings.first_launch_done = True
        self.settings.monitoring_paused = not dialog.monitoring_requested()
        if dialog.autostart_requested():
            try:
                self.autostart.enable()
            except OSError:
                log.warning("Autostart could not be enabled", exc_info=True)
        self._save_settings()
        self._apply_paused_state()
        shortcut = self.hotkey.current.text if self.hotkey.current else "the tray icon"
        self._notify(
            f"{APP_NAME} is running in the system tray. Press {shortcut} to open the history.",
            delay_ms=500,
        )
        return True

    def shutdown(self) -> None:
        self._limits_timer.stop()
        self.monitor.stop()
        self.history.shutdown()
        self.hotkey.unregister()
        self.messages.close()
        self.tray.hide()

    # Actions -------------------------------------------------------------------

    def open_history(self) -> None:
        # Remember where to paste to (Paste mode) before the window takes the focus.
        foreground = win_input.foreground_window()
        if foreground and win_input.window_pid(foreground) != os.getpid():
            self._paste_target = win_input.paste_target_candidate(foreground)
        if self._list_outdated:
            self._list_outdated = False
            self._reload_list()
        self.window.show_on_cursor_screen()
        api.set_foreground_window(int(self.window.winId()))

    def set_paused(self, paused: bool) -> None:
        if self.settings.monitoring_paused == paused:
            return
        self.settings.monitoring_paused = paused
        if not paused:
            self.monitor.resync()
        self._save_settings()
        self._apply_paused_state()
        log.info("Monitoring %s", "paused" if paused else "resumed")

    def clear_history(self) -> None:
        answer = QMessageBox.question(
            self._dialog_parent(),
            APP_NAME,
            "Delete all clipboard history items?\n\nPinned items are kept.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.history.clear(include_pinned=False)

    # Item actions ----------------------------------------------------------------

    def activate_item(self, item_id: int) -> None:
        """Enter / double-click: the default action from Settings."""
        if self.settings.default_action == "paste":
            self.paste_item(item_id)
        else:
            self.copy_item(item_id)

    def item_action(self, item_id: int, action: str) -> None:
        if action == "copy":
            self.copy_item(item_id)
        elif action == "copy_plain":
            self.copy_item(item_id, plain_text_only=True)
        elif action == "paste":
            self.paste_item(item_id)
        elif action == "details":
            self.open_details(item_id)
        elif action in ("pin", "unpin"):
            self.history.set_pinned(item_id, action == "pin")
        elif action == "delete":
            self.delete_item(item_id)

    def copy_item(
        self,
        item_id: int,
        plain_text_only: bool = False,
        close: bool = True,
        feedback: bool = True,
    ) -> bool:
        if not self.history.copy_to_clipboard(item_id, self.messages.hwnd, plain_text_only):
            self._notify(
                "The item could not be copied to the clipboard.",
                QSystemTrayIcon.MessageIcon.Warning,
            )
            return False
        if close and self.settings.close_after_select:
            self.window.hide()
        elif feedback:
            self._show_toast("Copied to clipboard")
        return True

    def paste_item(self, item_id: int, plain_text_only: bool = False) -> None:
        """Put the item on the clipboard, hide the window and paste into the window that was
        active before. If that is not possible, the content stays on the clipboard."""
        target = self._paste_target
        if not self.copy_item(item_id, plain_text_only, close=False, feedback=False):
            return
        self.window.hide()
        if not target or not win_input.can_paste_into(target):
            self._paste_fallback()
            return
        api.set_foreground_window(target)
        QTimer.singleShot(PASTE_DELAY_MS, lambda: self._finish_paste(target))

    def _finish_paste(self, target: int) -> None:
        current = win_input.paste_target_candidate(win_input.foreground_window())
        if current != target or not win_input.send_ctrl_v():
            self._paste_fallback()

    def _paste_fallback(self) -> None:
        log.info("Automatic paste not possible; content left on the clipboard")
        self._notify("The item is on the clipboard. Press Ctrl+V to paste it.")

    def delete_item(self, item_id: int) -> None:
        item = self._items_by_id.get(item_id)
        if item is not None and item.pinned:
            answer = QMessageBox.question(
                self._dialog_parent(),
                APP_NAME,
                "This item is pinned. Delete it anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.history.delete(item_id)

    def delete_items(self, item_ids: list[int]) -> None:
        """Delete several selected items after one confirmation."""
        if len(item_ids) == 1:
            self.delete_item(item_ids[0])
            return
        pinned = sum(
            1 for i in item_ids if (item := self._items_by_id.get(i)) is not None and item.pinned
        )
        text = f"Delete {len(item_ids)} items?"
        if pinned:
            text += f"\n\n{pinned} of them {'is' if pinned == 1 else 'are'} pinned."
        answer = QMessageBox.question(
            self._dialog_parent(),
            APP_NAME,
            text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.history.delete_many(item_ids)

    def open_details(self, item_id: int) -> None:
        item = self._items_by_id.get(item_id)
        if item is None:
            return
        parent = self.window if self.window.isVisible() else None
        if item.kind == "image":
            png = self.history.get_png(item_id)
            if not png:
                return
            dialog = ImageDetailDialog(item, png, parent)
        else:
            html = self.history.get_html(item_id) if item.has_formatting else None
            dialog = TextDetailDialog(
                item,
                self.history.get_text(item_id) or "",
                parent,
                html=html,
                mode=self.settings.text_view,
            )
            dialog.copy_text.connect(self.copy_text)
            dialog.view_mode_changed.connect(self._set_text_view)
        dialog.copy_item.connect(
            lambda i, plain: self.copy_item(i, plain_text_only=plain, close=False)
        )
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.destroyed.connect(lambda _obj=None, d=dialog: self._forget_dialog(d))
        self._details.append(dialog)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _set_text_view(self, mode: str) -> None:
        """Remember Formatted / Plain text (preview and detail view)."""
        self.settings.text_view = mode
        if self.window.text_view != mode:
            self.window.set_text_view(mode)
        self._save_settings()

    def _preview_data(self, item: ItemSummary) -> PreviewData | None:
        """Content of an item for the preview on the desk."""
        try:
            if item.kind == "image":
                png = self.history.get_png(item.id)
                return PreviewData(png=png) if png else None
            html = self.history.get_html(item.id) if item.has_formatting else None
            return PreviewData(text=self.history.get_text(item.id) or "", html=html)
        except Exception:
            log.exception("Loading the preview failed")
            return None

    def _forget_dialog(self, dialog) -> None:
        if dialog in self._details:
            self._details.remove(dialog)

    def copy_text(self, text: str) -> None:
        if not self.history.write_plain_text(text, self.messages.hwnd):
            self._notify(
                "The text could not be copied to the clipboard.",
                QSystemTrayIcon.MessageIcon.Warning,
            )
            return
        self._show_toast("Copied to clipboard")

    def _reload_list(self) -> None:
        try:
            items = self.history.items()
        except Exception:
            log.exception("Loading the history failed")
            return
        self._items_by_id = {item.id: item for item in items}
        self.window.set_items(items)

    def refresh_list(self) -> None:
        # While the window is hidden the list is only marked as outdated; it is loaded when
        # the window opens, so copying in the background stays cheap.
        if not self.window.isVisible():
            self._list_outdated = True
            return
        self._list_outdated = False
        self._reload_list()

    def open_settings(self) -> None:
        context = SettingsContext(
            autostart_enabled=self.autostart.is_enabled(),
            default_data_dir=self.paths.default_data_dir,
            usage=self.history.usage,
            clear_history=self.history.clear,
            remove_all_data=lambda: QTimer.singleShot(0, self.remove_all_data),
            running_apps=running_window_apps,
        )
        dialog = SettingsDialog(self.settings, context, self._dialog_parent())
        # While the dialog is open the shortcut must reach the key editor, not the system.
        self.hotkey.unregister()
        try:
            accepted = dialog.exec() == SettingsDialog.DialogCode.Accepted
            new_hotkey = dialog.hotkey_text()
            new_settings = dialog.result_settings()
            autostart = dialog.autostart_requested()
        finally:
            dialog.deleteLater()
        if not accepted:
            self._register_hotkey(self.settings.global_hotkey, notify=True)
            return
        self.apply_settings(new_settings, new_hotkey, autostart)

    def apply_settings(self, new: Settings, hotkey_text: str, autostart: bool) -> None:
        old = replace(self.settings)

        # Global shortcut: keep the old one if the new one cannot be registered.
        hotkey_changed = bool(hotkey_text) and hotkey_text != old.global_hotkey
        if hotkey_changed and self._register_hotkey(hotkey_text, notify=False, show_dialog=True):
            new.global_hotkey = parse_hotkey(hotkey_text).text
        else:
            new.global_hotkey = old.global_hotkey
            self._register_hotkey(old.global_hotkey, notify=not hotkey_changed)

        # Data location: move the files first; keep the old location on failure.
        if new.data_location != old.data_location:
            target = Path(new.data_location) if new.data_location else self.paths.default_data_dir
            try:
                self.history.relocate(target)
            except OSError as exc:
                new.data_location = old.data_location
                QMessageBox.warning(
                    self._dialog_parent(),
                    APP_NAME,
                    f"The history could not be moved:\n{exc}\n\nThe old location is kept.",
                )

        # Copy into the shared settings object (the history service reads it too).
        for f in fields(Settings):
            setattr(self.settings, f.name, getattr(new, f.name))
        self._save_settings()

        if new.monitoring_paused != old.monitoring_paused:
            if not new.monitoring_paused:
                self.monitor.resync()
            self._apply_paused_state()
        self._apply_appearance()
        self.history.apply_limits_async()

        if autostart != self.autostart.is_enabled():
            try:
                self.autostart.enable() if autostart else self.autostart.disable()
            except OSError as exc:
                log.warning("Autostart change failed: %s", exc)
                QMessageBox.warning(
                    self._dialog_parent(),
                    APP_NAME,
                    f"The autostart setting could not be changed:\n{exc}",
                )

    def remove_all_data(self) -> None:
        """Delete history, settings, logs and the autostart shortcut, then exit."""
        log.info("Removing all app data")
        self._removing = True
        with contextlib.suppress(OSError):
            self.autostart.disable()
        self.monitor.stop()
        self.history.delete_all_data()
        logging.shutdown()
        for handler in list(logging.getLogger().handlers):
            logging.getLogger().removeHandler(handler)
        shutil.rmtree(self.paths.root, ignore_errors=True)
        self.tray.hide()
        self._app.quit()

    def show_about(self) -> None:
        about_dialog(self._dialog_parent()).exec()

    def exit(self) -> None:
        log.info("Exit requested")
        self._app.quit()

    # Internals -----------------------------------------------------------------

    def _register_hotkey(self, text: str, notify: bool, show_dialog: bool = False) -> bool:
        try:
            hotkey = parse_hotkey(text)
        except ValueError:
            if show_dialog:
                QMessageBox.warning(
                    self._dialog_parent(),
                    APP_NAME,
                    f"'{text}' cannot be used as a global shortcut. "
                    "Use Ctrl, Alt or Win together with a letter, digit or function key.",
                )
            return False
        if self.hotkey.register(hotkey):
            self.tray.setToolTip(self._tray_tooltip())
            return True
        message = (
            f"The shortcut {hotkey.text} is already used by another application. "
            "Choose a different shortcut in Settings."
        )
        if show_dialog:
            QMessageBox.warning(self._dialog_parent(), APP_NAME, message)
        if notify:
            # Wait a moment so the tray icon exists before the notification is shown.
            self._notify(message, QSystemTrayIcon.MessageIcon.Warning, delay_ms=1500)
        self.tray.setToolTip(self._tray_tooltip())
        return False

    def _notify(
        self, message: str, icon=QSystemTrayIcon.MessageIcon.Information, delay_ms: int = 0
    ) -> None:
        QTimer.singleShot(delay_ms, lambda: self.tray.showMessage(APP_NAME, message, icon, 10_000))

    def _show_toast(self, text: str) -> None:
        """Short confirmation over the app window that has the focus (if any)."""
        anchor = QApplication.activeWindow()
        if anchor is None or not anchor.isVisible():
            return
        if self._toast is None:
            self._toast = Toast()
        self._toast.show_message(text, anchor)

    def _warn_storage_over_limit(self) -> None:
        now = time.monotonic()
        if (
            self._last_storage_warning
            and now - self._last_storage_warning < STORAGE_WARNING_INTERVAL_S
        ):
            return
        self._last_storage_warning = now
        self._notify(
            "The storage limit is reached and only pinned items are left. "
            "Unpin or delete items, or raise the limit in Settings.",
            QSystemTrayIcon.MessageIcon.Warning,
        )

    def _data_dir(self) -> Path:
        if self.settings.data_location:
            return Path(self.settings.data_location)
        return self.paths.default_data_dir

    def _tray_tooltip(self) -> str:
        state = "paused" if self.settings.monitoring_paused else "active"
        hotkey = self.hotkey.current.text if self.hotkey.current else "no shortcut"
        return f"{APP_NAME} - monitoring {state} ({hotkey})"

    def _apply_paused_state(self) -> None:
        paused = self.settings.monitoring_paused
        self.actions.set_paused(paused)
        self.tray.setIcon(self._icon_paused if paused else self._icon_active)
        self.tray.setToolTip(self._tray_tooltip())
        self.window.set_paused(paused)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_history()

    def _on_hotkey(self, msg) -> None:
        if msg.wParam == HotkeyRegistration.HOTKEY_ID:
            if self.window.isVisible() and self.window.isActiveWindow():
                self.window.hide()
            else:
                self.open_history()

    def _dialog_parent(self):
        return self.window if self.window.isVisible() else None

    def _apply_appearance(self) -> None:
        apply_theme(self._app, self.settings.theme)
        self.window.set_compact(self.settings.density == "compact")
        self.window.minimize_to_tray = self.settings.minimize_to_tray

    def _save_settings(self) -> None:
        if self._removing:
            return
        try:
            save_settings(self.paths.settings_file, self.settings)
        except OSError:
            log.exception("Settings could not be saved")
