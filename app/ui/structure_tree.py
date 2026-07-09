from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QLabel,
    QTextEdit,
    QSplitter,
    QPushButton,
)


class StructureTree(QWidget):
    elementActivated = pyqtSignal(object)
    elementSelected = pyqtSignal(object)
    hexRequested = pyqtSignal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        top = QWidget()
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(4, 4, 4, 0)
        self.title = QLabel("Container structure")
        self.title.setStyleSheet("font-weight: bold;")
        top_layout.addWidget(self.title)
        top_layout.addStretch()

        self.hex_button = QPushButton("Open in hex")
        self.hex_button.setFixedWidth(110)
        self.hex_button.clicked.connect(self._on_hex_clicked)
        top_layout.addWidget(self.hex_button)
        outer.addWidget(top)

        splitter = QSplitter(Qt.Orientation.Vertical, self)
        outer.addWidget(splitter, 1)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Name", "Offset", "Size", "Type"])
        self.tree.setColumnWidth(0, 260)
        self.tree.setColumnWidth(1, 110)
        self.tree.setColumnWidth(2, 90)
        self.tree.setColumnWidth(3, 80)
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        splitter.addWidget(self.tree)

        self.details = QTextEdit()
        self.details.setReadOnly(True)
        self.details.setStyleSheet("font-family: Consolas, 'Courier New', monospace; font-size: 12px; padding: 6px;")
        splitter.addWidget(self.details)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

    def _on_hex_clicked(self) -> None:
        items = self.tree.selectedItems()
        if items:
            self.hexRequested.emit(getattr(items[0], "element", None))

    def set_root(self, element) -> None:
        self.tree.clear()
        self.details.clear()
        if element is None:
            return
        item = ContainerItem(element)
        self.tree.addTopLevelItem(item)
        self._expand(item, 0)

    def _expand(self, item, depth: int) -> None:
        item.setExpanded(depth < 2)
        for i in range(item.childCount()):
            self._expand(item.child(i), depth + 1)

    def _on_item_clicked(self, item, column) -> None:
        self.elementActivated.emit(item.element if item else None)

    def _on_selection_changed(self) -> None:
        items = self.tree.selectedItems()
        if items:
            elem = items[0].element
            self.elementSelected.emit(elem)
            self.details.setText(elem.format_details() if elem else "")
            self.elementActivated.emit(elem)

    def highlight_element(self, element) -> None:
        if element is None:
            return
        candidates: list = []
        self._find(self.tree.invisibleRootItem(), element, candidates)
        if candidates:
            self.tree.clearSelection()
            cand = candidates[0]
            cand.setSelected(True)
            self.tree.setCurrentItem(cand)

    def _find(self, root_item, element, results: list) -> None:
        for i in range(root_item.childCount()):
            item = root_item.child(i)
            if getattr(item, "element", None) is element:
                results.append(item)
            self._find(item, element, results)


class ContainerItem(QTreeWidgetItem):
    def __init__(self, element) -> None:
        super().__init__()
        self.element = element
        self.setText(0, element.name)
        self.setText(1, f"0x{element.byte_offset:x}")
        self.setText(2, _size_str(element.size))
        self.setText(3, element.data_type)
        if element.is_error:
            self.setForeground(0, QColor("red"))
        if getattr(element, "keyframe", False):
            self.setForeground(0, QColor("orange"))
        for child in element.children:
            self.addChild(ContainerItem(child))


def _size_str(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"
