"""DCXI ClipboardManager: a portable Windows tray app that keeps a local clipboard history."""

__version__ = "0.1.11"

APP_NAME = "DCXI ClipboardManager"
APP_AUTHOR = "Vladimir Skrbic"
# Internal identifiers (mutex, window messages, clipboard marker, key entropy) keep the
# original "ClipboardManager" names, so existing data and running instances still match.
APP_ID = "ClipboardManager"
LEGACY_APP_NAME = "Clipboard Manager"  # data folder and autostart name before 0.1.6
