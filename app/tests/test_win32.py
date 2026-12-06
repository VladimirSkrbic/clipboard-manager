import uuid

from clipboard_manager.win32.single_instance import SingleInstance


def test_second_mutex_reports_running_instance():
    name = rf"Local\ClipboardManager.Test.{uuid.uuid4()}"
    first = SingleInstance(name)
    try:
        assert not first.already_running
        second = SingleInstance(name)
        assert second.already_running
        second.release()
    finally:
        first.release()
