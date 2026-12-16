import struct

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage

from clipboard_manager import imaging
from clipboard_manager.actions import AppActions
from clipboard_manager.icons import ICON_SIZES, build_ico, draw_icon_image
from clipboard_manager.store import ItemSummary
from clipboard_manager.ui.detail_dialogs import ImageDetailDialog, TextDetailDialog
from clipboard_manager.ui.history_view import (
    FILTER_ALL,
    FILTER_IMAGES,
    FILTER_LINKS,
    FILTER_PINNED,
    FILTER_TEXT,
    FILTERS,
    HistoryDelegate,
    HistoryModel,
    detail_line,
    filter_items,
    format_age,
    preview_line,
)
from clipboard_manager.ui.main_window import MainWindow


def summary(item_id, kind="text", preview="text", pinned=False, source=None, **kw):
    return ItemSummary(
        id=item_id,
        uid=f"uid-{item_id}",
        kind=kind,
        created_at=kw.get("copied_at", 1000.0),
        copied_at=kw.get("copied_at", 1000.0),
        last_used_at=None,
        size=10,
        pinned=pinned,
        has_formatting=kw.get("has_formatting", False),
        preview=preview,
        source_app=source,
        width=kw.get("width"),
        height=kw.get("height"),
        formats=["text"],
    )


ITEMS = [
    summary(1, preview="Hello World", source="WINWORD.EXE"),
    summary(2, kind="link", preview="https://Example.com/page"),
    summary(3, kind="image", preview="Image 10 × 10", pinned=True, width=10, height=10),
    summary(4, preview="Another note", pinned=True),
]


def search_text(item):
    text = item.preview.casefold()
    return f"{text}\n{item.source_app.casefold()}" if item.source_app else text


# Icons ---------------------------------------------------------------------------


def test_icons_differ_between_active_and_paused(qapp):
    assert draw_icon_image(32, paused=False) != draw_icon_image(32, paused=True)


def test_ico_header(qapp):
    data = build_ico()
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert (reserved, kind, count) == (0, 1, len(ICON_SIZES))
    first_offset = struct.unpack_from("<I", data, 6 + 12)[0]
    assert data[first_offset : first_offset + 8] == b"\x89PNG\r\n\x1a\n"


# Filtering -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "kind,query,expected",
    [
        (FILTER_ALL, "", [1, 2, 3, 4]),
        (FILTER_TEXT, "", [1, 4]),
        (FILTER_LINKS, "", [2]),
        (FILTER_IMAGES, "", [3]),
        (FILTER_PINNED, "", [3, 4]),
        (FILTER_ALL, "hello", [1]),
        (FILTER_ALL, "  EXAMPLE.com ", [2]),
        (FILTER_ALL, "winword", [1]),
        (FILTER_PINNED, "note", [4]),
        (FILTER_TEXT, "example", []),
    ],
)
def test_filter_items(kind, query, expected):
    assert [i.id for i in filter_items(ITEMS, kind, query, search_text)] == expected


def test_text_helpers():
    assert format_age(1000, now=1010) == "just now"
    assert format_age(1000, now=1000 + 300) == "5 min ago"
    assert format_age(1000, now=1000 + 7200) == "2 h ago"
    assert preview_line("a\n\n  b\tc") == "a b c"
    assert preview_line("x" * 500, limit=10) == "x" * 9 + "…"
    line = detail_line(ITEMS[2], now=1000)
    assert "10 × 10" in line


# Main window -----------------------------------------------------------------------


@pytest.fixture
def window(qtbot):
    win = MainWindow(AppActions())
    qtbot.addWidget(win)
    win.set_search_provider(search_text)
    win.set_items(list(ITEMS))
    return win


def test_layout_and_menus(window):
    assert [b.text() for b in window.filter_group.buttons()] == [label for label, _ in FILTERS]
    assert [a.text() for a in window.menuBar().actions()] == [
        "&File",
        "&History",
        "&Tools",
        "H&elp",
    ]


def test_every_tray_action_is_in_the_window_menus(qtbot):
    actions = AppActions()
    win = MainWindow(actions)
    qtbot.addWidget(win)
    menu_actions = {a for m in win.menuBar().actions() for a in m.menu().actions()}
    for action in (
        actions.pause_monitoring,
        actions.resume_monitoring,
        actions.clear_history,
        actions.settings,
        actions.exit,
    ):
        assert action in menu_actions


def test_search_and_filter_work_together(window):
    window.set_filter(FILTER_PINNED)
    assert window.visible_count() == 2
    window.search.setText("note")
    assert window.visible_count() == 1
    assert window.current_item().id == 4
    window.search.setText("nothing matches")
    assert window.stack.currentWidget() is window.empty_hint
    assert "No matching" in window.empty_hint.text()


def test_empty_history_hint(qtbot):
    win = MainWindow(AppActions())
    qtbot.addWidget(win)
    win.set_items([])
    assert "No items yet" in win.empty_hint.text()


def test_keyboard_navigation_from_search(window, qtbot):
    assert window.current_item().id == 1
    qtbot.keyClick(window.search, Qt.Key.Key_Down)
    assert window.current_item().id == 2
    qtbot.keyClick(window.search, Qt.Key.Key_Up)
    assert window.current_item().id == 1


def test_enter_activates_and_delete_requests_delete(window, qtbot):
    activated, actions = [], []
    window.activate_requested.connect(activated.append)
    window.action_requested.connect(lambda i, a: actions.append((i, a)))
    qtbot.keyClick(window.search, Qt.Key.Key_Down)
    qtbot.keyClick(window.search, Qt.Key.Key_Return)
    assert activated == [2]
    qtbot.keyClick(window.list, Qt.Key.Key_Delete)
    assert actions == [(2, "delete")]


def test_delete_in_search_edits_text_when_cursor_is_not_at_end(window, qtbot):
    actions = []
    window.action_requested.connect(lambda i, a: actions.append(a))
    window.search.setText("hello")
    window.search.setCursorPosition(0)
    qtbot.keyClick(window.search, Qt.Key.Key_Delete)
    assert window.search.text() == "ello"
    assert actions == []


def test_typing_in_list_goes_to_search(window, qtbot):
    window.list.setFocus()
    qtbot.keyClicks(window.list, "wor")
    assert window.search.text() == "wor"


def test_escape_hides_and_close_only_hides(window, qtbot):
    window.show()
    qtbot.waitExposed(window)
    window.close()
    assert not window.isVisible()
    window.show()
    qtbot.keyClick(window, Qt.Key.Key_Escape)
    assert not window.isVisible()


def test_pause_indicator(window):
    window.set_paused(True)
    assert "Paused" in window.status.text()
    window.set_paused(False)
    assert "Monitoring" in window.status.text()


# Delegate ---------------------------------------------------------------------------


def test_row_buttons_and_click(qapp):
    model = HistoryModel(lambda _i: None)
    model.set_items([ITEMS[0], ITEMS[3]])
    delegate = HistoryDelegate(model)
    rect = QRect(0, 0, 400, 58)
    buttons = delegate.buttons(ITEMS[0], rect)
    assert [b.action for b in buttons] == ["details", "copy", "pin", "delete"]
    assert [b.action for b in delegate.buttons(ITEMS[3], rect)][2] == "unpin"
    assert all(rect.contains(b.rect) for b in buttons)
    hit = delegate.button_at(ITEMS[0], rect, buttons[1].rect.center())
    assert hit.action == "copy"
    assert delegate.button_at(ITEMS[0], rect, QPoint(50, 20)) is None


def test_model_loads_thumbnails_once(qapp):
    image = QImage(8, 8, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    png = imaging.image_to_png(image)
    calls = []

    def loader(item_id):
        calls.append(item_id)
        return png

    model = HistoryModel(loader)
    model.set_items([ITEMS[2]])
    assert model.thumbnail(ITEMS[2]) is not None
    assert model.thumbnail(ITEMS[2]) is not None
    assert calls == [3]


# Detail dialogs ---------------------------------------------------------------------


def test_text_detail_copy_selection(qtbot):
    item = summary(7, preview="first line", has_formatting=True)
    dialog = TextDetailDialog(item, "first line\nsecond line")
    qtbot.addWidget(dialog)
    copied, items = [], []
    dialog.copy_text.connect(copied.append)
    dialog.copy_item.connect(lambda i, plain: items.append((i, plain)))
    assert not dialog.selection_button.isEnabled()
    dialog.view.selectAll()
    assert dialog.selection_button.isEnabled()
    qtbot.keyClick(dialog.view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert copied == ["first line\r\nsecond line"]
    dialog.plain_button.click()
    dialog.copy_button.click()
    assert items == [(7, True), (7, False)]


def test_image_detail_zoom(qtbot):
    image = QImage(400, 200, QImage.Format.Format_ARGB32)
    image.fill(QColor("blue"))
    item = summary(8, kind="image", width=400, height=200)
    dialog = ImageDetailDialog(item, imaging.image_to_png(image))
    qtbot.addWidget(dialog)
    dialog.set_zoom(1.0)
    dialog._step(1)
    assert dialog.zoom == 1.25
    dialog._step(-1)
    dialog._step(-1)
    assert dialog.zoom == 0.75
    assert dialog.label.pixmap().width() == 300


def test_delete_selects_the_next_item(window):
    window.list.setCurrentIndex(window.model.index(1))  # item 2
    window.set_items([i for i in ITEMS if i.id != 2])
    assert window.current_item().id == 3
    window.list.setCurrentIndex(window.model.index(2))  # last row, item 4
    window.set_items([i for i in ITEMS if i.id not in (2, 4)])
    assert window.current_item().id == 3


def test_new_item_keeps_selection(window):
    window.list.setCurrentIndex(window.model.index(2))  # item 3
    window.set_items([summary(9, preview="new"), *ITEMS])
    assert window.current_item().id == 3


def test_search_change_selects_first_match(window):
    window.list.setCurrentIndex(window.model.index(3))  # item 4
    window.search.setText("o")  # items 1, 2 and 4 match: item 4 stays selected
    assert window.current_item().id == 4
    window.search.setText("example")  # item 4 is filtered out: the first match is selected
    assert window.current_item().id == 2


def test_double_click_opens_details_and_row_button_selects_row(window, qtbot):
    actions = []
    window.action_requested.connect(lambda i, a: actions.append((i, a)))
    window._on_double_click(window.model.index(2))
    assert actions[-1] == (3, "details")
    window._on_row_button(4, "delete")
    assert window.current_item().id == 4
    assert actions[-1] == (4, "delete")
