"""App rename (data folder migration) and the Formatted / Plain text detail view."""

from PySide6.QtCore import QUrl
from PySide6.QtGui import QTextDocument

from clipboard_manager import APP_AUTHOR, APP_NAME
from clipboard_manager.capture import CapturedItem, cf_html_document
from clipboard_manager.history import HistoryService
from clipboard_manager.paths import migrate_legacy_root
from clipboard_manager.settings import Settings, settings_from_dict
from clipboard_manager.store import ItemSummary
from clipboard_manager.ui.detail_dialogs import TextDetailDialog


def _cf_html(html: str) -> bytes:
    body = html.encode("utf-8")
    header_template = (
        "Version:0.9\r\nStartHTML:{0:010d}\r\nEndHTML:{1:010d}\r\n"
        "StartFragment:{0:010d}\r\nEndFragment:{1:010d}\r\n"
    )
    size = len(header_template.format(0, 0).encode())
    return header_template.format(size, size + len(body)).encode() + body


def _item(has_formatting=True):
    return ItemSummary(
        id=5,
        uid="u5",
        kind="text",
        created_at=1.0,
        copied_at=1.0,
        last_used_at=None,
        size=10,
        pinned=False,
        has_formatting=has_formatting,
        preview="Bold text",
        source_app="WINWORD.EXE",
        width=None,
        height=None,
        formats=["text", "html"],
    )


def test_names():
    assert APP_NAME == "DCXI ClipboardManager"
    assert APP_AUTHOR == "Vladimir Skrbic"


def test_cf_html_document():
    html = "<html><body><b>Bold</b> text č</body></html>"
    assert cf_html_document(_cf_html(html)) == html
    assert cf_html_document(b"Version:0.9\r\n<p>x</p>") == "<p>x</p>"
    assert cf_html_document(b"") is None
    assert cf_html_document(b"no markup") is None


def test_legacy_data_folder_is_moved(tmp_path):
    legacy, root = tmp_path / "Clipboard Manager", tmp_path / "DCXI ClipboardManager"
    (legacy / "data").mkdir(parents=True)
    (legacy / "settings.json").write_text("{}")
    assert migrate_legacy_root(legacy, root) == root
    assert (root / "settings.json").exists() and (root / "data").is_dir()
    assert not legacy.exists()
    # Nothing to migrate, or the new folder already exists: the new folder is used.
    assert migrate_legacy_root(legacy, root) == root
    legacy.mkdir()
    assert migrate_legacy_root(legacy, root) == root


def test_text_view_setting_is_validated():
    assert Settings().text_view == "formatted"
    assert settings_from_dict({"text_view": "plain"}).text_view == "plain"
    assert settings_from_dict({"text_view": "fancy"}).text_view == "formatted"


def test_history_returns_html(tmp_path):
    service, _ = HistoryService.open(tmp_path, Settings())
    try:
        html = "<html><body><b>Bold</b></body></html>"
        item = CapturedItem(
            kind="text",
            formats={"text": b"Bold", "html": _cf_html(html)},
            preview="Bold",
        )
        added = service.store.add(item, now=1)
        assert service.get_html(added.item_id) == html
    finally:
        service.shutdown()


def test_switch_between_formatted_and_plain(qtbot):
    html = "<html><body><p><b>Bold</b> text</p></body></html>"
    dialog = TextDetailDialog(_item(), "Bold text", html=html, mode="formatted")
    qtbot.addWidget(dialog)
    modes = []
    dialog.view_mode_changed.connect(modes.append)
    assert dialog.mode() == "formatted"
    assert "Bold" in dialog.formatted_view.toPlainText()
    dialog.plain_view_button.click()
    assert dialog.mode() == "plain"
    dialog.formatted_button.click()
    assert dialog.mode() == "formatted"
    assert modes == ["plain", "formatted"]
    # Copy selection works in the formatted view too (as plain text)
    copied = []
    dialog.copy_text.connect(copied.append)
    dialog.formatted_view.selectAll()
    assert dialog.selection_button.isEnabled()
    dialog.selection_button.click()
    assert copied == ["Bold text"]


def test_without_html_the_plain_view_is_used(qtbot):
    dialog = TextDetailDialog(_item(), "Plain", html=None, mode="formatted")
    qtbot.addWidget(dialog)
    assert dialog.mode() == "plain"
    assert not dialog.formatted_button.isEnabled()


def test_switch_is_hidden_for_plain_items(qtbot):
    dialog = TextDetailDialog(_item(has_formatting=False), "Plain")
    qtbot.addWidget(dialog)
    assert dialog.formatted_button.isHidden() or not dialog.formatted_button.isVisibleTo(dialog)


def test_formatted_view_loads_nothing(qtbot):
    dialog = TextDetailDialog(_item(), "x", html='<img src="file:///C:/Windows/win.ini">')
    qtbot.addWidget(dialog)
    view = dialog.formatted_view
    url = QUrl("file:///C:/Windows/win.ini")
    assert view.loadResource(QTextDocument.ResourceType.ImageResource, url) is None


def test_about_dialog(qtbot):
    from clipboard_manager import __version__
    from clipboard_manager.ui.about import about_dialog

    box = about_dialog()
    qtbot.addWidget(box)
    assert box.windowTitle() == "About DCXI ClipboardManager"
    assert f"Version {__version__}" in box.text()
    assert "Author: Vladimir Skrbic" in box.text()
    assert not box.iconPixmap().isNull()
