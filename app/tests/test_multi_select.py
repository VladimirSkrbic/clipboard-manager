"""Multiple selection: several items can be selected and deleted together."""

from PySide6.QtCore import QItemSelectionModel, Qt

from clipboard_manager.actions import AppActions
from clipboard_manager.capture import CapturedItem
from clipboard_manager.history import HistoryService
from clipboard_manager.settings import Settings
from clipboard_manager.store import ItemSummary
from clipboard_manager.ui.main_window import MainWindow


def _summary(item_id, copied_at):
    return ItemSummary(
        id=item_id,
        uid=f"u{item_id}",
        kind="text",
        created_at=copied_at,
        copied_at=copied_at,
        last_used_at=None,
        size=1,
        pinned=False,
        has_formatting=False,
        preview=f"item {item_id}",
        source_app=None,
        width=None,
        height=None,
        formats=["text"],
    )


def _window(qtbot):
    window = MainWindow(AppActions())
    qtbot.addWidget(window)
    window.set_items([_summary(i, copied_at=100 - i) for i in range(1, 6)])
    return window


def _add_to_selection(window, row):
    """Like a Ctrl+click."""
    window.list.selectionModel().select(
        window.model.index(row), QItemSelectionModel.SelectionFlag.Select
    )


def test_delete_many(tmp_path):
    service, _ = HistoryService.open(tmp_path, Settings())
    try:
        ids = [
            service.store.add(
                CapturedItem(kind="text", formats={"text": str(i).encode()}, preview=str(i)),
                now=i,
            ).item_id
            for i in range(5)
        ]
        service.delete_many(ids[1:4])
        assert sorted(i.preview for i in service.items()) == ["0", "4"]
    finally:
        service.shutdown()


def test_selection_bar_has_only_delete_enabled(qtbot):
    window = _window(qtbot)
    assert not window.selection_bar.isVisibleTo(window)
    window.select_row(0)
    _add_to_selection(window, 2)
    assert window.selected_ids() == [1, 3]
    assert window.selection_bar.isVisibleTo(window)
    assert window.selection_label.text() == "2 selected"
    enabled = {button.text(): button.isEnabled() for button, _ in window._bar_buttons}
    assert enabled == {"Copy": False, "Delete": True, "": True}
    assert window.delegate.button_enabled("delete")
    assert not window.delegate.button_enabled("copy")


def test_ctrl_a_in_empty_search_selects_all(qtbot):
    window = _window(qtbot)
    qtbot.keyClick(window.search, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert len(window.selected_ids()) == 5
    window.search.setText("item")
    qtbot.keyClick(window.search, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert window.search.selectedText() == "item"


def test_only_delete_acts_on_the_selection(qtbot):
    window = _window(qtbot)
    deletes, activated, actions = [], [], []
    window.delete_selection_requested.connect(deletes.append)
    window.activate_requested.connect(activated.append)
    window.action_requested.connect(lambda i, a: actions.append((i, a)))
    window.select_row(1)
    _add_to_selection(window, 0)
    qtbot.keyClick(window.list, Qt.Key.Key_Return)  # no copy / paste of several items
    window._on_row_button(1, "copy")
    assert activated == [] and actions == []
    qtbot.keyClick(window.list, Qt.Key.Key_Delete)
    window._on_row_button(2, "delete")
    assert deletes == [[1, 2], [1, 2]]
    qtbot.keyClick(window, Qt.Key.Key_Escape)  # Esc first clears the selection
    assert len(window.selected_ids()) == 1
    assert not window.selection_bar.isVisibleTo(window)
    assert window.delegate.button_enabled("copy")


def test_selection_survives_a_list_update(qtbot):
    window = _window(qtbot)
    window.select_row(4)  # item 5
    _add_to_selection(window, 1)  # item 2
    items = [_summary(9, copied_at=200)] + [_summary(i, copied_at=100 - i) for i in range(1, 6)]
    window.set_items(items)  # a new item arrives
    assert window.selected_ids() == [2, 5]
    window.set_items([i for i in items if i.id != 2])
    assert window.selected_ids() == [5]
