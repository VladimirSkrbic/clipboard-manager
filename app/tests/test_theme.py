"""Look and feel: theme colors, app styles, drawn icons, cards and toasts."""

import re

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QStyleOptionViewItem, QWidget

from clipboard_manager.actions import AppActions
from clipboard_manager.icons import draw_icon_image
from clipboard_manager.store import ItemSummary
from clipboard_manager.theme import app_stylesheet, colors
from clipboard_manager.ui import icons
from clipboard_manager.ui.history_view import HistoryDelegate, HistoryModel
from clipboard_manager.ui.main_window import MainWindow
from clipboard_manager.ui.toast import Toast


def _item(item_id=1, kind="text", pinned=False):
    return ItemSummary(
        id=item_id,
        uid=f"uid-{item_id}",
        kind=kind,
        created_at=1000.0,
        copied_at=1000.0,
        last_used_at=None,
        size=10,
        pinned=pinned,
        has_formatting=False,
        preview="Hello",
        source_app="notepad.exe",
        width=None,
        height=None,
        formats=["text"],
    )


def test_stylesheet_only_selects_by_object_name(qapp):
    css = app_stylesheet()
    selectors = re.findall(r"^([^{}\n][^{}]*)\{", css, re.MULTILINE)
    assert selectors
    for group in selectors:
        for selector in group.split(","):
            assert "#" in selector, f"global selector: {selector.strip()}"


def test_colors_follow_the_palette(qapp):
    c = colors()
    assert c.accent.isValid()
    assert c.text == qapp.palette().color(qapp.palette().ColorRole.WindowText)


def test_every_icon_draws_something(qapp):
    for name in icons.names():
        image = icons.icon(name, QColor("black")).pixmap(24, 24).toImage()
        painted = sum(1 for x in range(24) for y in range(24) if image.pixelColor(x, y).alpha() > 0)
        assert painted > 10, name


def test_icons_are_cached_per_color(qapp):
    assert icons.icon("copy", QColor("red")) is icons.icon("copy", QColor("red"))
    assert icons.icon("copy", QColor("red")) is not icons.icon("copy", QColor("blue"))


def test_app_icon_is_blue_square_with_white_symbol(qapp):
    image = draw_icon_image(64)
    assert image.pixelColor(8, 32) == QColor(31, 111, 235)
    assert image.pixelColor(18, 32) == QColor(255, 255, 255)


def test_card_paints_in_every_state(qapp):
    model = HistoryModel(lambda _i: None)
    items = [_item(1), _item(2, kind="link", pinned=True), _item(3, kind="image")]
    model.set_items(items)
    delegate = HistoryDelegate(model)
    image = QImage(420, 70, QImage.Format.Format_ARGB32)
    for compact in (False, True):
        delegate.compact = compact
        for row in range(3):
            option = QStyleOptionViewItem()
            option.rect = QRect(0, 0, 420, delegate.row_height())
            option.font = qapp.font()
            delegate.set_hover(row if row == 1 else -1, option.rect.center())
            painter = QPainter(image)
            delegate.paint(painter, option, model.index(row))
            painter.end()


def test_status_pill_toggles_monitoring(qtbot):
    actions = AppActions()
    window = MainWindow(actions)
    qtbot.addWidget(window)
    requested = []
    actions.pause_monitoring.triggered.connect(lambda: requested.append("pause"))
    actions.resume_monitoring.triggered.connect(lambda: requested.append("resume"))
    window.status.click()
    window.set_paused(True)
    window.status.click()
    assert requested == ["pause", "resume"]


def test_toast_shows_and_hides(qtbot):
    anchor = QWidget()
    qtbot.addWidget(anchor)
    anchor.resize(300, 200)
    anchor.show()
    toast = Toast()
    qtbot.addWidget(toast)
    toast.DURATION_MS = 50
    toast.show_message("Copied to clipboard", anchor)
    assert toast.isVisible()
    assert toast.text() == "Copied to clipboard"
    assert not toast.testAttribute(Qt.WidgetAttribute.WA_WState_Hidden)
    qtbot.waitUntil(lambda: not toast.isVisible(), timeout=1000)


# DCXI layout: action bar, preview desk, status bar ----------------------------------


def _items():
    return [_item(1), _item(2, kind="image"), _item(3, kind="link", pinned=True)]


def test_icon_colors_by_group(qapp):
    from clipboard_manager.theme import icon_color

    c = colors()
    assert icon_color("delete", c) != icon_color("paste", c) != icon_color("pin", c)
    assert icon_color("settings", c) == c.text  # neutral


def test_action_bar_and_status(qtbot):
    from clipboard_manager.ui.main_window import PreviewData

    png = icons.icon("image", QColor("black")).pixmap(40, 30).toImage()
    from clipboard_manager import imaging

    data = {1: PreviewData(text="Hello"), 2: PreviewData(png=imaging.image_to_png(png))}
    window = MainWindow(AppActions(), preview_loader=lambda item: data.get(item.id))
    qtbot.addWidget(window)
    window.set_items(_items())
    assert window.toolbar.widgetForAction(window.copy_action).objectName() == "primary"
    # Text item: no image commands, preview shows the text, facts in the status bar
    assert not window.save_action.isEnabled() and not window.fit_action.isEnabled()
    window._update_preview()
    assert window.desk.mode == "text" and window.desk.page.toPlainText() == "Hello"
    assert "notepad.exe" in window.info_label.text()
    # Image item
    window.select_row(1)
    window._update_preview()
    assert window.save_action.isEnabled() and window.desk.mode == "image"
    # Pinned item: the pin command becomes Unpin
    window.select_row(2)
    assert window.pin_action.iconText() == "Unpin"
    assert window.count_label.text() == "3 items"


def test_formatted_switch(qtbot):
    from clipboard_manager.ui.main_window import PreviewData

    item = _item(1)
    item = ItemSummary(**{**item.__dict__, "has_formatting": True})
    data = PreviewData(text="Bold", html="<b>Bold</b>")
    window = MainWindow(AppActions(), preview_loader=lambda _i: data)
    qtbot.addWidget(window)
    modes = []
    window.text_view_changed.connect(modes.append)
    window.set_items([item])
    window._update_preview()
    assert window.formatted_action.isEnabled() and window.formatted_action.isChecked()
    assert window.desk.page.toHtml().count("font-weight") >= 1
    window.formatted_action.trigger()
    assert modes == ["plain"] and window.text_view == "plain"
