"""Encrypted clipboard history store (SQLite in WAL mode).

Every content field (formats, thumbnail, metadata incl. preview and source app) is
encrypted with AES-256-GCM. The data key is protected with DPAPI for the current Windows
user. Duplicates are detected with an HMAC of the content, so equal content can be found
without storing a plain hash that could be used to guess short secrets.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from clipboard_manager.capture import FORMATTED_FORMATS, CapturedItem
from clipboard_manager.win32.crypto import AesGcm, CryptoError, dpapi_protect, dpapi_unprotect

log = logging.getLogger(__name__)

DB_NAME = "history.db"
KEY_NAME = "history.key"
SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE items (
    id            INTEGER PRIMARY KEY,
    uid           TEXT NOT NULL UNIQUE,
    kind          TEXT NOT NULL,
    created_at    REAL NOT NULL,
    copied_at     REAL NOT NULL,
    last_used_at  REAL,
    size          INTEGER NOT NULL,
    stored_size   INTEGER NOT NULL,
    pinned        INTEGER NOT NULL DEFAULT 0,
    has_formatting INTEGER NOT NULL DEFAULT 0,
    content_hash  BLOB NOT NULL,
    meta          BLOB NOT NULL,
    thumbnail     BLOB
);
CREATE INDEX items_copied_at ON items (copied_at);
CREATE INDEX items_content_hash ON items (content_hash);
CREATE TABLE formats (
    item_id INTEGER NOT NULL REFERENCES items (id) ON DELETE CASCADE,
    name    TEXT NOT NULL,
    data    BLOB NOT NULL,
    PRIMARY KEY (item_id, name)
);
"""


class StoreError(Exception):
    pass


@dataclass
class ItemSummary:
    id: int
    uid: str
    kind: str
    created_at: float
    copied_at: float
    last_used_at: float | None
    size: int
    pinned: bool
    has_formatting: bool
    preview: str
    source_app: str | None
    width: int | None
    height: int | None
    formats: list[str]


@dataclass
class AddResult:
    item_id: int
    duplicate: bool


@dataclass
class LimitResult:
    deleted: int = 0
    pinned_over_storage: bool = False


def _content_hash(key: bytes, formats: dict[str, bytes]) -> bytes:
    mac = hmac.new(key, digestmod=hashlib.sha256)
    for name in sorted(formats):
        data = formats[name]
        mac.update(name.encode() + b"\x00" + len(data).to_bytes(8, "little"))
        mac.update(data)
    return mac.digest()


def _move_aside(path: Path, stamp: str) -> None:
    if path.exists():
        path.replace(path.with_name(f"{path.name}.broken-{stamp}"))


class HistoryStore:
    def __init__(self, conn: sqlite3.Connection, key: bytes) -> None:
        self._conn = conn
        self._aes = AesGcm(key)
        self._hash_key = hmac.new(key, b"content-hash", hashlib.sha256).digest()
        self._lock = threading.RLock()
        self.data_dir: Path | None = None
        self._meta_cache: dict[int, dict] = {}

    # Opening ---------------------------------------------------------------------

    @staticmethod
    def file_names() -> tuple[str, ...]:
        """Files that make up a store in its folder."""
        return (DB_NAME, KEY_NAME, DB_NAME + "-wal", DB_NAME + "-shm")

    @classmethod
    def open(cls, data_dir: Path) -> tuple[HistoryStore, bool]:
        """Open or create the store. Returns (store, was_reset). A store that cannot be
        decrypted or read is moved aside and a new, empty one is created."""
        data_dir.mkdir(parents=True, exist_ok=True)
        try:
            return cls._open(data_dir), False
        except (sqlite3.DatabaseError, CryptoError, StoreError, OSError):
            log.exception("History store could not be opened; starting a new one")
            stamp = time.strftime("%Y%m%d-%H%M%S")
            for name in (DB_NAME, KEY_NAME, DB_NAME + "-wal", DB_NAME + "-shm"):
                _move_aside(data_dir / name, stamp)
            return cls._open(data_dir), True

    @classmethod
    def _open(cls, data_dir: Path) -> HistoryStore:
        db_path = data_dir / DB_NAME
        key_path = data_dir / KEY_NAME
        if key_path.exists():
            key = dpapi_unprotect(key_path.read_bytes())
            if len(key) != 32:
                raise StoreError("Invalid key")
        else:
            if db_path.exists():
                raise StoreError("Key file missing for existing history")
            key = os.urandom(32)
            tmp = key_path.with_suffix(".tmp")
            tmp.write_bytes(dpapi_protect(key))
            os.replace(tmp, key_path)

        conn = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA secure_delete = ON")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                conn.execute("PRAGMA auto_vacuum = INCREMENTAL")
                conn.execute("PRAGMA journal_mode = WAL")
                conn.executescript(
                    "BEGIN;" + _SCHEMA + f"PRAGMA user_version = {SCHEMA_VERSION};COMMIT;"
                )
            elif version != SCHEMA_VERSION:
                raise StoreError(f"Unsupported schema version {version}")
            else:
                conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise StoreError("Database integrity check failed")
        except Exception:
            conn.close()
            raise
        store = cls(conn, key)
        store.data_dir = data_dir
        try:
            store._verify_key()
        except Exception:
            store.close()
            raise
        return store

    def _verify_key(self) -> None:
        row = self._conn.execute("SELECT uid, meta FROM items LIMIT 1").fetchone()
        if row is not None:
            self._decrypt_meta(row[0], row[1])  # raises CryptoError on a wrong key

    def close(self) -> None:
        with self._lock:
            self._conn.close()
            self._aes.close()

    # Helpers ---------------------------------------------------------------------

    def _enc(self, data: bytes, context: str) -> bytes:
        return self._aes.encrypt(data, context.encode())

    def _dec(self, blob: bytes, context: str) -> bytes:
        return self._aes.decrypt(blob, context.encode())

    def _decrypt_meta(self, uid: str, blob: bytes) -> dict:
        return json.loads(self._dec(blob, f"meta:{uid}"))

    # Writing ---------------------------------------------------------------------

    def add(self, item: CapturedItem, now: float, remove_duplicates: bool = True) -> AddResult:
        content_hash = _content_hash(self._hash_key, item.formats)
        with self._lock:
            if remove_duplicates:
                row = self._conn.execute(
                    "SELECT id FROM items WHERE content_hash = ? ORDER BY copied_at DESC LIMIT 1",
                    (content_hash,),
                ).fetchone()
                if row is not None:
                    self._conn.execute("UPDATE items SET copied_at = ? WHERE id = ?", (now, row[0]))
                    return AddResult(row[0], True)

            uid = str(uuid.uuid4())
            meta = {
                "preview": item.preview,
                "source_app": item.source_app,
                "width": item.width,
                "height": item.height,
                "formats": sorted(item.formats),
            }
            meta_blob = self._enc(json.dumps(meta).encode(), f"meta:{uid}")
            thumb_blob = self._enc(item.thumbnail, f"thumb:{uid}") if item.thumbnail else None
            format_blobs = {
                name: self._enc(data, f"fmt:{uid}:{name}") for name, data in item.formats.items()
            }
            stored = (
                len(meta_blob)
                + (len(thumb_blob) if thumb_blob else 0)
                + sum(len(b) for b in format_blobs.values())
            )
            self._conn.execute("BEGIN")
            try:
                cur = self._conn.execute(
                    "INSERT INTO items (uid, kind, created_at, copied_at, size, stored_size, "
                    "has_formatting, content_hash, meta, thumbnail) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        uid,
                        item.kind,
                        now,
                        now,
                        item.size,
                        stored,
                        int(item.has_formatting),
                        content_hash,
                        meta_blob,
                        thumb_blob,
                    ),
                )
                item_id = cur.lastrowid
                self._conn.executemany(
                    "INSERT INTO formats (item_id, name, data) VALUES (?, ?, ?)",
                    [(item_id, name, blob) for name, blob in format_blobs.items()],
                )
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
            return AddResult(item_id, False)

    def touch(self, item_id: int, now: float) -> None:
        """Mark an item as used again: it moves to the top."""
        with self._lock:
            self._conn.execute(
                "UPDATE items SET copied_at = ?, last_used_at = ? WHERE id = ?",
                (now, now, item_id),
            )

    def set_pinned(self, item_id: int, pinned: bool) -> None:
        with self._lock:
            self._conn.execute("UPDATE items SET pinned = ? WHERE id = ?", (int(pinned), item_id))

    def delete(self, item_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
            self._vacuum()

    def delete_many(self, item_ids: list[int]) -> None:
        with self._lock:
            with self._conn:
                self._delete_ids(list(item_ids))
            self._vacuum()

    def clear(self, include_pinned: bool = False) -> int:
        with self._lock:
            sql = "DELETE FROM items" if include_pinned else "DELETE FROM items WHERE pinned = 0"
            count = self._conn.execute(sql).rowcount
            self._vacuum()
            return count

    def _delete_ids(self, ids: list[int]) -> None:
        for start in range(0, len(ids), 500):
            chunk = ids[start : start + 500]
            marks = ",".join("?" * len(chunk))
            self._conn.execute(f"DELETE FROM items WHERE id IN ({marks})", chunk)  # noqa: S608

    def _vacuum(self) -> None:
        self._conn.execute("PRAGMA incremental_vacuum")

    def enforce_limits(
        self,
        now: float,
        max_items: int,
        max_storage_bytes: int,
        retention_seconds: float | None,
    ) -> LimitResult:
        """Delete the oldest unpinned items until all limits hold. Pinned items are never
        deleted automatically; if they alone exceed the storage limit, report it."""
        result = LimitResult()
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                if retention_seconds is not None:
                    cur = self._conn.execute(
                        "DELETE FROM items WHERE pinned = 0 AND copied_at < ?",
                        (now - retention_seconds,),
                    )
                    result.deleted += cur.rowcount

                if max_items > 0:
                    total = self._conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
                    excess = total - max_items
                    if excess > 0:
                        ids = [
                            r[0]
                            for r in self._conn.execute(
                                "SELECT id FROM items WHERE pinned = 0 "
                                "ORDER BY copied_at ASC LIMIT ?",
                                (excess,),
                            )
                        ]
                        self._delete_ids(ids)
                        result.deleted += len(ids)

                total_size = self._total_stored()
                if total_size > max_storage_bytes:
                    ids = []
                    for item_id, stored in self._conn.execute(
                        "SELECT id, stored_size FROM items WHERE pinned = 0 ORDER BY copied_at ASC"
                    ).fetchall():
                        if total_size <= max_storage_bytes:
                            break
                        ids.append(item_id)
                        total_size -= stored
                    self._delete_ids(ids)
                    result.deleted += len(ids)
                    result.pinned_over_storage = total_size > max_storage_bytes
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
            if result.deleted:
                self._vacuum()
        return result

    # Reading ---------------------------------------------------------------------

    def _total_stored(self) -> int:
        return self._conn.execute("SELECT COALESCE(SUM(stored_size), 0) FROM items").fetchone()[0]

    def total_stored_bytes(self) -> int:
        with self._lock:
            return self._total_stored()

    def count(self) -> int:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]

    def list_items(self) -> list[ItemSummary]:
        """All items, newest first. Items that cannot be decrypted are skipped.
        Decrypted metadata never changes after insert, so it is cached per item."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, uid, kind, created_at, copied_at, last_used_at, size, pinned, "
                "has_formatting FROM items ORDER BY copied_at DESC, id DESC"
            ).fetchall()
            missing = [row[0] for row in rows if row[0] not in self._meta_cache]
            blobs = {}
            for start in range(0, len(missing), 500):
                chunk = missing[start : start + 500]
                marks = ",".join("?" * len(chunk))
                blobs.update(
                    self._conn.execute(
                        f"SELECT id, meta FROM items WHERE id IN ({marks})",  # noqa: S608
                        chunk,
                    ).fetchall()
                )
        uids = {row[0]: row[1] for row in rows}
        for item_id, blob in blobs.items():
            try:
                self._meta_cache[item_id] = self._decrypt_meta(uids[item_id], blob)
            except (CryptoError, ValueError):
                log.warning("Item %s could not be decrypted; skipped", item_id)
        alive = set(uids)
        for stale in [k for k in self._meta_cache if k not in alive]:
            del self._meta_cache[stale]

        items = []
        for row in rows:
            meta = self._meta_cache.get(row[0])
            if meta is None:
                continue
            items.append(
                ItemSummary(
                    id=row[0],
                    uid=row[1],
                    kind=row[2],
                    created_at=row[3],
                    copied_at=row[4],
                    last_used_at=row[5],
                    size=row[6],
                    pinned=bool(row[7]),
                    has_formatting=bool(row[8]),
                    preview=meta.get("preview", ""),
                    source_app=meta.get("source_app"),
                    width=meta.get("width"),
                    height=meta.get("height"),
                    formats=meta.get("formats", []),
                )
            )
        return items

    def get_formats(self, item_id: int, plain_text_only: bool = False) -> dict[str, bytes]:
        with self._lock:
            row = self._conn.execute("SELECT uid FROM items WHERE id = ?", (item_id,)).fetchone()
            if row is None:
                return {}
            uid = row[0]
            rows = self._conn.execute(
                "SELECT name, data FROM formats WHERE item_id = ?", (item_id,)
            ).fetchall()
        result = {}
        for name, blob in rows:
            if plain_text_only and name in FORMATTED_FORMATS:
                continue
            result[name] = self._dec(blob, f"fmt:{uid}:{name}")
        return result

    def get_text(self, item_id: int) -> str | None:
        return self.get_formats(item_id, plain_text_only=True).get("text", b"").decode() or None

    def texts(self, max_chars: int) -> dict[int, str]:
        """Plain text of every text item (cut to max_chars), for the search index."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT i.id, i.uid, f.data FROM items i JOIN formats f ON f.item_id = i.id "
                "WHERE f.name = 'text'"
            ).fetchall()
        result = {}
        for item_id, uid, blob in rows:
            try:
                result[item_id] = self._dec(blob, f"fmt:{uid}:text").decode()[:max_chars]
            except (CryptoError, UnicodeDecodeError):
                log.warning("Text of item %s could not be decrypted", item_id)
        return result

    def get_thumbnail(self, item_id: int) -> bytes | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT uid, thumbnail FROM items WHERE id = ?", (item_id,)
            ).fetchone()
        if row is None or row[1] is None:
            return None
        return self._dec(row[1], f"thumb:{row[0]}")
