"""History service: converts and stores snapshots on a worker thread, applies limits and
puts items back on the clipboard."""

from __future__ import annotations

import contextlib
import logging
import shutil
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from clipboard_manager import imaging
from clipboard_manager.capture import (
    FMT_CSV,
    FMT_HTML,
    FMT_PNG,
    FMT_RTF,
    FMT_TEXT,
    build_item,
    cf_html_document,
)
from clipboard_manager.settings import Settings
from clipboard_manager.store import DB_NAME, KEY_NAME, HistoryStore, ItemSummary, LimitResult
from clipboard_manager.win32 import clipboard

log = logging.getLogger(__name__)

SEARCH_TEXT_LIMIT = 200_000  # characters per item kept in the in-memory search index

RETENTION_SECONDS = {
    "24h": 24 * 3600,
    "7d": 7 * 24 * 3600,
    "30d": 30 * 24 * 3600,
    "90d": 90 * 24 * 3600,
    "never": None,
}


class HistoryService(QObject):
    changed = Signal()
    index_ready = Signal()
    storage_over_limit = Signal()  # pinned items alone exceed the storage limit

    def __init__(self, store: HistoryStore, settings: Settings) -> None:
        super().__init__()
        self.store = store
        self.settings = settings
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="history")
        # item id -> case-folded full text; filled on the worker thread
        self._search_index: dict[int, str] = {}
        self._closed = False

    @classmethod
    def open(cls, data_dir: Path, settings: Settings) -> tuple[HistoryService, bool]:
        store, was_reset = HistoryStore.open(data_dir)
        return cls(store, settings), was_reset

    def shutdown(self) -> None:
        self._executor.shutdown(wait=True, cancel_futures=False)
        if not self._closed:
            self.store.close()
            self._closed = True

    def _run_exclusive(self, fn):
        """Run fn on the worker thread and wait, so nothing else touches the store."""
        return self._executor.submit(fn).result()

    def relocate(self, new_dir: Path) -> None:
        """Move the history files to another folder and continue there.
        Raises OSError (the old location stays in use) if that is not possible."""

        def run() -> None:
            old_dir = self.store.data_dir
            if old_dir is not None and new_dir.resolve() == old_dir.resolve():
                return
            new_dir.mkdir(parents=True, exist_ok=True)
            if any((new_dir / name).exists() for name in HistoryStore.file_names()):
                raise OSError(f"The folder already contains clipboard history files: {new_dir}")
            self.store.close()
            moved: list[str] = []
            try:
                for name in HistoryStore.file_names():
                    source = old_dir / name
                    if source.exists():
                        shutil.move(str(source), str(new_dir / name))
                        moved.append(name)
                self.store, _ = HistoryStore.open(new_dir)
                log.info("History moved to a new location")
            except Exception:
                log.exception("Moving the history failed; moving it back")
                for name in moved:
                    with contextlib.suppress(OSError):
                        shutil.move(str(new_dir / name), str(old_dir / name))
                self.store, _ = HistoryStore.open(old_dir)
                raise

        self._run_exclusive(run)
        self.changed.emit()

    def delete_all_data(self) -> None:
        """Close the store and delete its files (used when the app data is removed)."""

        def run() -> None:
            data_dir = self.store.data_dir
            self.store.close()
            self._closed = True
            self._search_index.clear()
            if data_dir is None or not data_dir.exists():
                return
            for path in data_dir.iterdir():
                if path.name.startswith(DB_NAME) or path.name.startswith(KEY_NAME):
                    with contextlib.suppress(OSError):
                        path.unlink()
            with contextlib.suppress(OSError):
                data_dir.rmdir()  # only if empty

        self._run_exclusive(run)

    def usage(self) -> tuple[int, int]:
        return self.store.count(), self.store.total_stored_bytes()

    # Capture ---------------------------------------------------------------------

    def submit(self, snapshot: clipboard.RawSnapshot) -> Future:
        return self._executor.submit(self._process, snapshot)

    def _process(self, snapshot: clipboard.RawSnapshot) -> None:
        try:
            item, reason = build_item(snapshot, self.settings)
            if item is None:
                log.info("Clipboard change not stored: %s", reason)
                return
            result = self.store.add(item, time.time(), self.settings.remove_duplicates)
            if FMT_TEXT in item.formats and result.item_id not in self._search_index:
                text = item.formats[FMT_TEXT].decode()[:SEARCH_TEXT_LIMIT]
                self._search_index[result.item_id] = text.casefold()
            log.info(
                "Clipboard item %s: %s, %d bytes",
                "moved to top" if result.duplicate else "stored",
                item.kind,
                item.size,
            )
            self._apply_limits()
            self.changed.emit()
        except Exception:
            log.exception("Processing a clipboard change failed")

    # Limits ----------------------------------------------------------------------

    def _apply_limits(self) -> LimitResult:
        result = self.store.enforce_limits(
            now=time.time(),
            max_items=self.settings.max_items,
            max_storage_bytes=self.settings.max_storage_mb * 1024 * 1024,
            retention_seconds=RETENTION_SECONDS[self.settings.retention],
        )
        if result.deleted:
            log.info("Limits applied: %d item(s) deleted", result.deleted)
        if result.pinned_over_storage:
            self.storage_over_limit.emit()
        return result

    def apply_limits_async(self) -> Future:
        def run() -> None:
            try:
                if self._apply_limits().deleted:
                    self.changed.emit()
            except Exception:
                log.exception("Applying limits failed")

        return self._executor.submit(run)

    # Search index ----------------------------------------------------------------

    def build_index_async(self) -> Future:
        def run() -> None:
            try:
                texts = self.store.texts(SEARCH_TEXT_LIMIT)
                for item_id, text in texts.items():
                    self._search_index.setdefault(item_id, text.casefold())
                log.info("Search index ready (%d text items)", len(texts))
                self.index_ready.emit()
            except Exception:
                log.exception("Building the search index failed")

        return self._executor.submit(run)

    def search_text(self, item: ItemSummary) -> str:
        """Case-folded text used for search: full text when indexed, otherwise the preview,
        plus the source application."""
        text = self._search_index.get(item.id)
        if text is None:
            text = item.preview.casefold()
        if item.source_app:
            text = f"{text}\n{item.source_app.casefold()}"
        return text

    # Item actions (UI thread) ----------------------------------------------------

    def items(self) -> list[ItemSummary]:
        items = self.store.list_items()
        alive = {i.id for i in items}
        for stale in [k for k in list(self._search_index) if k not in alive]:
            self._search_index.pop(stale, None)
        return items

    def clear(self, include_pinned: bool = False) -> int:
        count = self.store.clear(include_pinned)
        log.info("History cleared: %d item(s) deleted", count)
        self.changed.emit()
        return count

    def delete(self, item_id: int) -> None:
        self.store.delete(item_id)
        self._search_index.pop(item_id, None)
        self.changed.emit()

    def delete_many(self, item_ids: list[int]) -> None:
        self.store.delete_many(item_ids)
        for item_id in item_ids:
            self._search_index.pop(item_id, None)
        self.changed.emit()

    def set_pinned(self, item_id: int, pinned: bool) -> None:
        self.store.set_pinned(item_id, pinned)
        self.changed.emit()

    def get_text(self, item_id: int) -> str | None:
        return self.store.get_text(item_id)

    def get_html(self, item_id: int) -> str | None:
        """The formatted (HTML) version of a text item, if it was saved."""
        return cf_html_document(self.store.get_formats(item_id).get(FMT_HTML, b""))

    def get_png(self, item_id: int) -> bytes | None:
        return self.store.get_formats(item_id).get(FMT_PNG)

    def write_plain_text(self, text: str, hwnd: int) -> bool:
        """Put text on the clipboard without creating a new history item."""
        entries = [(clipboard.CF_UNICODETEXT, clipboard.encode_unicode_text(text))]
        return clipboard.write_formats(hwnd, entries, mark_internal=True)

    def copy_to_clipboard(self, item_id: int, hwnd: int, plain_text_only: bool = False) -> bool:
        formats = self.store.get_formats(item_id, plain_text_only=plain_text_only)
        if not formats:
            return False
        entries: list[tuple[int | str, bytes]] = []
        if FMT_TEXT in formats:
            entries.append(
                (
                    clipboard.CF_UNICODETEXT,
                    clipboard.encode_unicode_text(formats[FMT_TEXT].decode()),
                )
            )
        for name, fmt in (
            (FMT_HTML, clipboard.HTML_FORMAT),
            (FMT_RTF, clipboard.RTF_FORMAT),
            (FMT_CSV, clipboard.CSV_FORMAT),
        ):
            if name in formats:
                entries.append((fmt, formats[name] + b"\x00"))
        if FMT_PNG in formats:
            entries.append((clipboard.PNG_FORMAT, formats[FMT_PNG]))
            image = imaging.png_to_image(formats[FMT_PNG])
            if image is not None:
                entries.append((clipboard.CF_DIBV5, imaging.image_to_dibv5(image)))
        ok = clipboard.write_formats(hwnd, entries, mark_internal=True)
        if ok:
            self.store.touch(item_id, time.time())
            self.changed.emit()
        else:
            log.warning("Writing to the clipboard failed")
        return ok
