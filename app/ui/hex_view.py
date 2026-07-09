from __future__ import annotations

from typing import List, Optional, Tuple

from PyQt6.QtCore import Qt, QEvent, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPaintEvent, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractScrollArea,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app.models.container_element import ContainerElement, Span

Region = Tuple[int, int, str, QColor, Optional[ContainerElement]]

_CHUNK = 16
_TOP = 6
_SIDE = 6
_MAX_DISPLAY = 4 * 1024 * 1024

_KNOWN = {
    "header": "#8d99ae",
    "Timecode": "#ffd166",
    "SimpleBlock": "#06d6a0",
    "Block": "#1b9aaa",
    "BlockGroup": "#118ab2",
    "track": "#ef476f",
    "rel timecode": "#f78c6b",
    "flags": "#c77dff",
    "frame data": "#83c5be",
    "Void": "#cfcfcf",
    "CRC-32": "#e0aaff",
}


def _color_for(label: str) -> QColor:
    if label in _KNOWN:
        return QColor(_KNOWN[label])
    h = 0
    for ch in label:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return QColor.fromHsv(h % 360, 65, 225)


class _HexViewport(QAbstractScrollArea):
    regionActivated = pyqtSignal(object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._data = b""
        self._base = 0
        self._regions: List[Region] = []
        self._font = QFont("Consolas", 12)
        self._font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(self._font)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._recompute()
        self.verticalScrollBar().valueChanged.connect(self.viewport().update)
        self.horizontalScrollBar().valueChanged.connect(self.viewport().update)
        self.viewport().installEventFilter(self)
        self.viewport().setMouseTracking(True)

    def set_data(self, base: int, data: bytes, regions: List[Region]) -> None:
        self._base = base
        self._data = data
        self._regions = regions
        self._recompute()
        self.verticalScrollBar().setValue(0)
        self.horizontalScrollBar().setValue(0)
        self.viewport().update()

    def _recompute(self) -> None:
        self._font_metrics = QFontMetrics(self._font)
        self._char_w = self._font_metrics.horizontalAdvance("0")
        self._line_h = self._font_metrics.height()
        self._off_w = (8 + 2) * self._char_w
        self._x_hex = _SIDE + self._off_w
        self._cell_w = 3 * self._char_w
        self._group_gap = self._char_w
        self._x_ascii = self._x_hex + 16 * self._cell_w + self._group_gap + self._char_w
        self._content_w = self._x_ascii + 16 * self._char_w + _SIDE
        lines = max(1, (len(self._data) + _CHUNK - 1) // _CHUNK)
        self._content_h = _TOP + lines * self._line_h + _TOP

        vbar = self.verticalScrollBar()
        hbar = self.horizontalScrollBar()
        vbar.setRange(0, max(0, self._content_h - self.viewport().height()))
        vbar.setPageStep(self.viewport().height())
        hbar.setRange(0, max(0, self._content_w - self.viewport().width()))
        hbar.setPageStep(self.viewport().width())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._recompute()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.viewport():
            etype = event.type()
            if etype == QEvent.Type.MouseButtonPress or etype == QEvent.Type.MouseMove:
                pos = event.position()
                if etype == QEvent.Type.MouseButtonPress:
                    self._handle_click(pos.x(), pos.y())
                else:
                    self._handle_move(pos.x(), pos.y())
        return super().eventFilter(obj, event)

    def _xy_to_index(self, x: int, y: int) -> Optional[int]:
        cx = x + self.horizontalScrollBar().value()
        cy = y + self.verticalScrollBar().value()
        if cx < self._x_hex or cx >= self._x_ascii:
            return None
        line = (cy - _TOP) // self._line_h
        if line < 0:
            return None
        hx = cx - self._x_hex
        if hx >= 8 * self._cell_w:
            hx -= self._group_gap
        col = hx // self._cell_w
        if col < 0 or col > 15:
            return None
        idx = line * _CHUNK + col
        if idx >= len(self._data):
            return None
        return idx

    def _hit_region(self, idx: Optional[int]) -> Optional[ContainerElement]:
        if idx is None:
            return None
        for rs, re, _label, _color, ref in self._regions:
            if rs <= idx < re and ref is not None:
                return ref
        return None

    def _handle_click(self, x: int, y: int) -> None:
        element = self._hit_region(self._xy_to_index(x, y))
        if element is not None:
            self.regionActivated.emit(element)

    def _handle_move(self, x: int, y: int) -> None:
        over = self._hit_region(self._xy_to_index(x, y)) is not None
        cursor = Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor
        if self.viewport().cursor().shape() != cursor:
            self.viewport().setCursor(cursor)

    def _cell_x(self, idx: int) -> float:
        col = idx % _CHUNK
        return self._x_hex + col * self._cell_w + (self._group_gap if col >= 8 else 0)

    def _cell_y(self, idx: int) -> float:
        return _TOP + (idx // _CHUNK) * self._line_h

    def _fill_region(self, painter, rs: int, re: int, color: QColor,
                     first_line: int, last_line: int) -> None:
        if re <= 0 or rs >= len(self._data):
            return
        fl = rs // _CHUNK
        ll = (re - 1) // _CHUNK
        if ll < first_line or fl > last_line:
            return
        fill = QColor(color.red(), color.green(), color.blue(), 45)
        for line in range(max(fl, first_line), min(ll, last_line) + 1):
            lo = rs if line == fl else line * _CHUNK
            hi = (re - 1) if line == ll else line * _CHUNK + _CHUNK - 1
            if hi < lo:
                continue
            x0 = self._cell_x(lo)
            x1 = self._cell_x(hi) + 2 * self._char_w
            y = _TOP + line * self._line_h
            painter.fillRect(x0, y, x1 - x0, self._line_h, fill)

    def _frame_region(self, painter, rs: int, re: int,
                      first_line: int, last_line: int) -> None:
        if re <= 0 or rs >= len(self._data):
            return
        fl = rs // _CHUNK
        ll = (re - 1) // _CHUNK
        if ll < first_line or fl > last_line:
            return
        line_h = self._line_h
        for line in range(max(fl, first_line), min(ll, last_line) + 1):
            lo = rs if line == fl else line * _CHUNK
            hi = (re - 1) if line == ll else line * _CHUNK + _CHUNK - 1
            if hi < lo:
                continue
            x0 = self._cell_x(lo)
            x1 = self._cell_x(hi) + 2 * self._char_w
            y = _TOP + line * line_h
            painter.drawRect(x0, y, x1 - x0, line_h)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self.viewport())
        painter.setFont(self._font)

        dx = -self.horizontalScrollBar().value()
        dy = -self.verticalScrollBar().value()
        painter.translate(dx, dy)

        vh = self.viewport().height()
        first_line = max(0, (-dy) // self._line_h)
        last_line = (vh - dy) // self._line_h

        fm = self._font_metrics
        data = self._data

        for rs, re, _label, color, _ref in self._regions:
            self._fill_region(painter, rs, re, color, first_line, last_line)

        for line in range(first_line, last_line + 1):
            start = line * _CHUNK
            if start >= len(data):
                break
            chunk = data[start : start + _CHUNK]
            y = _TOP + line * self._line_h
            painter.setPen(QColor("#888888"))
            painter.drawText(_SIDE, y + fm.ascent(), f"{self._base + start:08x}")
            for j, b in enumerate(chunk):
                cx = self._x_hex + j * self._cell_w + (self._group_gap if j >= 8 else 0)
                painter.setPen(QColor("#e6e6e6"))
                painter.drawText(cx, y + fm.ascent(), f"{b:02x}")
            ax = self._x_ascii
            painter.setPen(QColor("#9ad"))
            painter.drawText(
                ax, y + fm.ascent(),
                "".join(chr(b) if 32 <= b < 127 else "." for b in chunk),
            )

        pen = QPen()
        pen.setWidth(2)
        for rs, re, _label, color, _ref in self._regions:
            pen.setColor(color)
            painter.setPen(pen)
            self._frame_region(painter, rs, re, first_line, last_line)

        painter.end()


class HexView(QWidget):
    regionActivated = pyqtSignal(object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.title = QLabel("Hex view")
        self.title.setStyleSheet("font-weight: bold; padding: 2px 6px;")
        layout.addWidget(self.title)

        self.legend = QLabel("")
        self.legend.setWordWrap(True)
        self.legend.setStyleSheet("padding: 0px 6px 2px 6px;")
        self.legend.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.legend)

        self._viewport = _HexViewport()
        layout.addWidget(self._viewport, 1)
        self._viewport.regionActivated.connect(self.regionActivated.emit)

    def set_element(self, element: ContainerElement, data: bytes) -> None:
        if len(data) > _MAX_DISPLAY:
            shown = data[:_MAX_DISPLAY]
            trunc = f" (showing first {_MAX_DISPLAY} bytes)"
        else:
            shown = data
            trunc = ""
        self.title.setText(
            f"Hex view — {element.name} "
            f"(offset 0x{element.byte_offset:x}, {len(shown)} bytes){trunc}"
        )

        regions: List[Region] = []
        # Element's own EBML header (ID + size field) as a service region.
        if element.children:
            header_len = element.children[0].byte_offset - element.byte_offset
            if 0 < header_len <= len(shown):
                regions.append((0, header_len, "header", _color_for("header"), element))
        elif not element.spans and element.size > 0:
            regions.append((0, min(element.size, len(shown)), "header", _color_for("header"), element))
        for child in element.children:
            rs = child.byte_offset - element.byte_offset
            re = rs + (child.size or 0)
            if re <= 0 or rs >= len(shown):
                continue
            regions.append((rs, re, child.name, _color_for(child.name), child))
        for sp in element.spans:
            rs = sp.byte_offset - element.byte_offset
            re = rs + (sp.size or 0)
            if re <= 0 or rs >= len(shown):
                continue
            regions.append((rs, re, sp.label, _color_for(sp.label), element))

        legend_items = []
        seen = set()
        for _rs, _re, label, color, _ref in regions:
            if label in seen:
                continue
            seen.add(label)
            legend_items.append(
                f'<span style="color:{color.name()};">&#9632;</span>&nbsp;{label}'
            )
        self.legend.setText(" &nbsp; ".join(legend_items) if legend_items else "")

        self._viewport.set_data(element.byte_offset, shown, regions)

    def set_error(self, message: str) -> None:
        self.title.setText("Hex view")
        self.legend.setText("")
        self._viewport.set_data(0, b"", [])

    def clear(self) -> None:
        self.title.setText("Hex view")
        self.legend.setText("")
        self._viewport.set_data(0, b"", [])
