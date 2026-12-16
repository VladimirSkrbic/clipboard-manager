"""Short feedback message ("Copied") shown over a window without taking the focus."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QWidget

BACKGROUND = QColor(20, 20, 20, 220)
FOREGROUND = QColor(255, 255, 255)


class Toast(QWidget):
    DURATION_MS = 1600
    PADDING_X = 16
    PADDING_Y = 9

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._text = ""
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def text(self) -> str:
        return self._text

    def show_message(self, text: str, anchor: QWidget) -> None:
        """Show `text` centred near the bottom of `anchor` (a visible window)."""
        self._text = text
        fm = QFontMetrics(self.font())
        self.resize(
            fm.horizontalAdvance(text) + 2 * self.PADDING_X, fm.height() + 2 * self.PADDING_Y
        )
        window = anchor.window()
        bottom_center = window.mapToGlobal(QPoint(window.width() // 2, window.height() - 32))
        self.move(bottom_center.x() - self.width() // 2, bottom_center.y() - self.height())
        self.show()
        self.raise_()
        self.update()
        self._timer.start(self.DURATION_MS)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        self._timer.stop()
        self.hide()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(BACKGROUND)
        radius = self.height() / 2
        p.drawRoundedRect(QRectF(self.rect()), radius, radius)
        p.setPen(FOREGROUND)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._text)
        p.end()
