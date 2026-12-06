import struct

from PySide6.QtCore import Qt

from clipboard_manager.actions import AppActions
from clipboard_manager.icons import ICON_SIZES, build_ico, draw_icon_image
from clipboard_manager.ui.main_window import FILTERS, MainWindow


def test_icons_differ_between_active_and_paused(qapp):
    active = draw_icon_image(32, paused=False)
    paused = draw_icon_image(32, paused=True)
    assert active.size().width() == 32
    assert active != paused


def test_ico_header(qapp):
    data = build_ico()
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert (reserved, kind, count) == (0, 1, len(ICON_SIZES))
    # First image is a PNG
    first_offset = struct.unpack_from("<I", data, 6 + 12)[0]
    assert data[first_offset : first_offset + 8] == b"\x89PNG\r\n\x1a\n"


def test_main_window_layout_and_menus(qtbot):
    actions = AppActions()
    window = MainWindow(actions)
    qtbot.addWidget(window)
    assert [b.text() for b in window.filter_group.buttons()] == list(FILTERS)
    menu_titles = [a.text() for a in window.menuBar().actions()]
    assert menu_titles == ["&File", "&History", "&Tools", "H&elp"]
    # Every tray action is reachable from the window menus.
    menu_actions = {a for m in window.menuBar().actions() for a in m.menu().actions()}
    for action in (
        actions.pause_monitoring,
        actions.resume_monitoring,
        actions.clear_history,
        actions.settings,
        actions.exit,
    ):
        assert action in menu_actions


def test_pause_toggles_actions_and_indicator(qtbot):
    actions = AppActions()
    window = MainWindow(actions)
    qtbot.addWidget(window)
    actions.set_paused(True)
    window.set_paused(True)
    assert not actions.pause_monitoring.isVisible()
    assert actions.resume_monitoring.isVisible()
    assert "Paused" in window.status.text()


def test_escape_hides_and_close_only_hides(qtbot):
    window = MainWindow(AppActions())
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    window.close()
    assert not window.isVisible()
    window.show()
    qtbot.keyClick(window, Qt.Key.Key_Escape)
    assert not window.isVisible()
