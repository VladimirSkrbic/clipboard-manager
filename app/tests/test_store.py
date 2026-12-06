import sqlite3

import pytest

from clipboard_manager.capture import CapturedItem
from clipboard_manager.store import DB_NAME, KEY_NAME, HistoryStore


def text_item(text, **formats):
    data = {"text": text.encode()}
    data.update(formats)
    return CapturedItem(kind="text", formats=data, preview=text, source_app="notepad.exe")


@pytest.fixture
def store(tmp_path):
    s, reset = HistoryStore.open(tmp_path)
    assert not reset
    yield s
    s.close()


def ids(store):
    return [i.preview for i in store.list_items()]


def test_newest_first_and_metadata(store):
    store.add(text_item("one"), now=100)
    store.add(text_item("two"), now=200)
    items = store.list_items()
    assert [i.preview for i in items] == ["two", "one"]
    assert items[0].source_app == "notepad.exe"
    assert items[0].kind == "text"
    assert items[0].size == 3
    assert len(items[0].uid) == 36


def test_duplicate_moves_to_top_and_keeps_pin(store):
    first = store.add(text_item("same"), now=100)
    store.add(text_item("other"), now=200)
    store.set_pinned(first.item_id, True)
    again = store.add(text_item("same"), now=300)
    assert again.duplicate and again.item_id == first.item_id
    items = store.list_items()
    assert [i.preview for i in items] == ["same", "other"]
    assert items[0].pinned
    assert items[0].copied_at == 300


def test_duplicates_kept_when_disabled(store):
    store.add(text_item("same"), now=100)
    store.add(text_item("same"), now=200, remove_duplicates=False)
    assert ids(store) == ["same", "same"]


def test_different_formatting_is_not_a_duplicate(store):
    store.add(text_item("same"), now=100)
    result = store.add(text_item("same", html=b"<b>same</b>"), now=200)
    assert not result.duplicate
    assert store.count() == 2


def test_formats_round_trip(store):
    item = text_item("hello", html=b"<i>hello</i>", rtf=b"{\\rtf1 hello}")
    result = store.add(item, now=1)
    assert store.get_formats(result.item_id) == item.formats
    assert store.get_formats(result.item_id, plain_text_only=True) == {"text": b"hello"}


def test_thumbnail_round_trip(store):
    item = CapturedItem(
        kind="image", formats={"png": b"PNGDATA"}, preview="Image", thumbnail=b"THUMB"
    )
    result = store.add(item, now=1)
    assert store.get_thumbnail(result.item_id) == b"THUMB"


def test_content_is_encrypted_on_disk(tmp_path):
    store, _ = HistoryStore.open(tmp_path)
    store.add(text_item("TopSecretPassword123", html=b"<b>HtmlSecret</b>"), now=1)
    store.close()
    raw = b"".join(p.read_bytes() for p in tmp_path.iterdir() if p.is_file())
    assert b"TopSecretPassword123" not in raw
    assert b"HtmlSecret" not in raw
    assert b"notepad.exe" not in raw


def test_persists_after_reopen(tmp_path):
    store, _ = HistoryStore.open(tmp_path)
    store.add(text_item("keep me"), now=1)
    store.close()
    store, reset = HistoryStore.open(tmp_path)
    assert not reset
    assert ids(store) == ["keep me"]
    store.close()


def test_missing_key_resets_history(tmp_path):
    store, _ = HistoryStore.open(tmp_path)
    store.add(text_item("x"), now=1)
    store.close()
    (tmp_path / KEY_NAME).unlink()
    store, reset = HistoryStore.open(tmp_path)
    assert reset
    assert store.count() == 0
    store.close()
    assert any(p.name.startswith(DB_NAME + ".broken-") for p in tmp_path.iterdir())


def test_wrong_key_resets_history(tmp_path):
    store, _ = HistoryStore.open(tmp_path)
    store.add(text_item("x"), now=1)
    store.close()
    other = tmp_path / "other"
    HistoryStore.open(other)[0].close()
    (tmp_path / KEY_NAME).write_bytes((other / KEY_NAME).read_bytes())
    store, reset = HistoryStore.open(tmp_path)
    assert reset and store.count() == 0
    store.close()


def test_corrupt_database_resets_history(tmp_path):
    HistoryStore.open(tmp_path)[0].close()
    (tmp_path / DB_NAME).write_bytes(b"this is not a database" * 100)
    store, reset = HistoryStore.open(tmp_path)
    assert reset and store.count() == 0
    store.close()


def test_clear_keeps_pinned(store):
    a = store.add(text_item("a"), now=1)
    store.add(text_item("b"), now=2)
    store.set_pinned(a.item_id, True)
    assert store.clear() == 1
    assert ids(store) == ["a"]
    assert store.clear(include_pinned=True) == 1
    assert store.count() == 0


def test_delete_and_touch(store):
    a = store.add(text_item("a"), now=1)
    b = store.add(text_item("b"), now=2)
    store.touch(a.item_id, now=3)
    assert ids(store) == ["a", "b"]
    assert store.list_items()[0].last_used_at == 3
    store.delete(b.item_id)
    assert ids(store) == ["a"]


def test_limit_max_items_skips_pinned(store):
    first = store.add(text_item("1"), now=1)
    store.set_pinned(first.item_id, True)
    for n in range(2, 6):
        store.add(text_item(str(n)), now=n)
    result = store.enforce_limits(
        now=10, max_items=3, max_storage_bytes=10**9, retention_seconds=None
    )
    assert result.deleted == 2
    assert ids(store) == ["5", "4", "1"]


def test_unlimited_items(store):
    for n in range(5):
        store.add(text_item(str(n)), now=n)
    store.enforce_limits(now=10, max_items=0, max_storage_bytes=10**9, retention_seconds=None)
    assert store.count() == 5


def test_retention_skips_pinned(store):
    old = store.add(text_item("old pinned"), now=0)
    store.set_pinned(old.item_id, True)
    store.add(text_item("old"), now=0)
    store.add(text_item("new"), now=95)
    result = store.enforce_limits(
        now=100, max_items=0, max_storage_bytes=10**9, retention_seconds=10
    )
    assert result.deleted == 1
    assert ids(store) == ["new", "old pinned"]


def test_storage_limit_deletes_oldest(store):
    for n in range(5):
        store.add(text_item(str(n) * 1000), now=n)
    per_item = store.total_stored_bytes() // 5
    result = store.enforce_limits(
        now=10, max_items=0, max_storage_bytes=per_item * 2 + 10, retention_seconds=None
    )
    assert result.deleted == 3
    assert not result.pinned_over_storage
    assert [p[0] for p in ids(store)] == ["4", "3"]


def test_storage_limit_reports_pinned_over_limit(store):
    a = store.add(text_item("a" * 5000), now=1)
    store.set_pinned(a.item_id, True)
    store.add(text_item("b" * 5000), now=2)
    result = store.enforce_limits(
        now=10, max_items=0, max_storage_bytes=100, retention_seconds=None
    )
    assert result.deleted == 1
    assert result.pinned_over_storage
    assert store.count() == 1


def test_wal_mode(tmp_path):
    HistoryStore.open(tmp_path)[0].close()
    conn = sqlite3.connect(tmp_path / DB_NAME)
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    conn.close()


def test_texts_for_search_index(store):
    a = store.add(text_item("Full text that is long"), now=1)
    store.add(CapturedItem(kind="image", formats={"png": b"x"}, preview="Image"), now=2)
    assert store.texts(max_chars=9) == {a.item_id: "Full text"}
    assert store.get_text(a.item_id) == "Full text that is long"
