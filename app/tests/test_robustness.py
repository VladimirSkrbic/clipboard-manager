"""Reliability: locked clipboard, pause, sleep/resume, crash safety, first launch."""

import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

from clipboard_manager import monitor as monitor_module
from clipboard_manager.monitor import (
    PBT_APMRESUMEAUTOMATIC,
    RETRY_DELAYS_MS,
    WM_POWERBROADCAST,
    ClipboardMonitor,
)
from clipboard_manager.store import HistoryStore
from clipboard_manager.ui.first_launch import FirstLaunchDialog
from clipboard_manager.win32 import clipboard as clipboard_module
from clipboard_manager.win32.clipboard import WM_CLIPBOARDUPDATE, RawSnapshot

SRC = Path(__file__).resolve().parents[1] / "src"


class FakeMessages:
    hwnd = 1234

    def __init__(self):
        self.handlers = {}

    def on(self, message, handler):
        self.handlers[message] = handler


class FakeClipboard:
    """Stands in for win32.clipboard inside the monitor."""

    def __init__(self):
        self.sequence = 1
        self.locked_reads = 0
        self.reads = 0
        self.listeners = 0

    def sequence_number(self):
        return self.sequence

    def read_snapshot(self, hwnd):
        self.reads += 1
        if self.locked_reads > 0:
            self.locked_reads -= 1
            return None
        return RawSnapshot(sequence=self.sequence, text=f"text {self.sequence}")

    def add_listener(self, hwnd):
        self.listeners += 1
        return True

    def remove_listener(self, hwnd):
        self.listeners -= 1


@pytest.fixture
def setup(qapp, monkeypatch):
    fake = FakeClipboard()
    for name in ("sequence_number", "read_snapshot", "add_listener", "remove_listener"):
        monkeypatch.setattr(monitor_module.clipboard, name, getattr(fake, name))
    messages = FakeMessages()
    state = SimpleNamespace(paused=False)
    mon = ClipboardMonitor(messages, lambda: state.paused)
    snapshots = []
    mon.snapshot_ready.connect(snapshots.append)
    mon.start()
    return SimpleNamespace(
        fake=fake, messages=messages, state=state, monitor=mon, snapshots=snapshots
    )


def _change(setup):
    setup.fake.sequence += 1
    setup.messages.handlers[WM_CLIPBOARDUPDATE](None)


def test_content_before_start_is_not_recorded(setup, qtbot):
    qtbot.wait(150)
    assert setup.snapshots == []


def test_change_is_recorded_once(setup, qtbot):
    _change(setup)
    setup.messages.handlers[WM_CLIPBOARDUPDATE](None)  # same change reported twice
    qtbot.waitUntil(lambda: len(setup.snapshots) == 1, timeout=1000)
    qtbot.wait(150)
    assert [s.text for s in setup.snapshots] == ["text 2"]


def test_rapid_changes_are_debounced(setup, qtbot):
    for _ in range(5):
        _change(setup)
    qtbot.waitUntil(lambda: len(setup.snapshots) == 1, timeout=1000)
    assert setup.snapshots[0].text == "text 6"


def test_locked_clipboard_is_retried(setup, qtbot):
    setup.fake.locked_reads = 3
    _change(setup)
    qtbot.waitUntil(lambda: len(setup.snapshots) == 1, timeout=3000)
    assert setup.fake.reads == 4


def test_clipboard_locked_too_long_is_skipped(setup, qtbot):
    setup.fake.locked_reads = 100
    _change(setup)
    qtbot.wait(sum(RETRY_DELAYS_MS) + 500)
    assert setup.snapshots == []
    assert setup.fake.reads == len(RETRY_DELAYS_MS) + 1
    setup.fake.locked_reads = 0
    _change(setup)  # monitoring continues after the failure
    qtbot.waitUntil(lambda: len(setup.snapshots) == 1, timeout=1000)


def test_paused_changes_are_not_recorded_even_after_resume(setup, qtbot):
    setup.state.paused = True
    _change(setup)
    qtbot.wait(150)
    setup.state.paused = False
    setup.monitor.resync()
    qtbot.wait(150)
    assert setup.snapshots == []
    _change(setup)
    qtbot.waitUntil(lambda: len(setup.snapshots) == 1, timeout=1000)


def test_resume_from_sleep_reattaches_and_reads(setup, qtbot):
    setup.fake.sequence += 1  # changed while the computer was asleep
    setup.messages.handlers[WM_POWERBROADCAST](SimpleNamespace(wParam=PBT_APMRESUMEAUTOMATIC))
    assert setup.fake.listeners == 1
    qtbot.waitUntil(lambda: len(setup.snapshots) == 1, timeout=1000)


def test_read_error_does_not_stop_monitoring(setup, qtbot, monkeypatch):
    def broken(_hwnd):
        raise OSError("boom")

    monkeypatch.setattr(monitor_module.clipboard, "read_snapshot", broken)
    _change(setup)
    qtbot.wait(200)
    monkeypatch.setattr(monitor_module.clipboard, "read_snapshot", setup.fake.read_snapshot)
    _change(setup)
    qtbot.waitUntil(lambda: len(setup.snapshots) == 1, timeout=1000)


def test_write_retries_while_clipboard_is_locked(monkeypatch):
    attempts = []

    def fake_open(hwnd):
        attempts.append(hwnd)
        return len(attempts) >= 3

    monkeypatch.setattr(clipboard_module, "try_open", fake_open)
    assert clipboard_module.open_with_retry(1, attempts=5, delay=0)
    assert len(attempts) == 3
    attempts.clear()
    monkeypatch.setattr(clipboard_module, "try_open", lambda hwnd: False)
    assert not clipboard_module.open_with_retry(1, attempts=3, delay=0)


def test_history_survives_a_killed_process(tmp_path):
    """Write items and end the process without closing the database."""
    script = textwrap.dedent(
        f"""
        import os, sys
        sys.path.insert(0, {str(SRC)!r})
        from pathlib import Path
        from clipboard_manager.capture import CapturedItem
        from clipboard_manager.store import HistoryStore
        store, _ = HistoryStore.open(Path({str(tmp_path)!r}))
        for i in range(50):
            item = CapturedItem(kind="text", formats={{"text": str(i).encode()}}, preview=str(i))
            store.add(item, now=i)
        os._exit(1)
        """
    )
    result = subprocess.run([sys.executable, "-c", script], timeout=60)
    assert result.returncode == 1
    store, reset = HistoryStore.open(tmp_path)
    try:
        assert not reset
        assert store.count() == 50
        assert store.list_items()[0].preview == "49"
    finally:
        store.close()


def test_meta_cache_follows_deletes(tmp_path):
    from clipboard_manager.capture import CapturedItem

    store, _ = HistoryStore.open(tmp_path)
    try:
        a = store.add(CapturedItem(kind="text", formats={"text": b"a"}, preview="a"), now=1)
        store.add(CapturedItem(kind="text", formats={"text": b"b"}, preview="b"), now=2)
        assert [i.preview for i in store.list_items()] == ["b", "a"]
        store.delete(a.item_id)
        assert [i.preview for i in store.list_items()] == ["b"]
        store.add(CapturedItem(kind="text", formats={"text": b"c"}, preview="c"), now=3)
        assert [i.preview for i in store.list_items()] == ["c", "b"]
    finally:
        store.close()


def _labels(dialog):
    from PySide6.QtWidgets import QLabel

    return " ".join(w.text() for w in dialog.findChildren(QLabel))


def test_first_launch_dialog(qtbot):
    dialog = FirstLaunchDialog("Ctrl+Alt+V")
    qtbot.addWidget(dialog)
    assert dialog.monitoring_requested()
    assert not dialog.autostart_requested()
    labels = _labels(dialog)
    assert "Ctrl+Alt+V" in labels
    assert "only on this computer" in labels


def test_first_launch_dialog_without_hotkey(qtbot):
    dialog = FirstLaunchDialog(None)
    qtbot.addWidget(dialog)
    assert "already used by another program" in _labels(dialog)
