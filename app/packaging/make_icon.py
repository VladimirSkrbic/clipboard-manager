"""Generate app.ico from the icon drawn in code. Usage: python make_icon.py <output.ico>"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402

from clipboard_manager.icons import build_ico  # noqa: E402


def main() -> int:
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    _app = QGuiApplication([])
    target.write_bytes(build_ico())
    print(f"Icon written: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
