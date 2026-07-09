from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QSplitter,
    QStatusBar,
    QToolBar,
    QWidget,
    QTextEdit,
)

from app.parsers import parser_for_path
from app.ui.player_widget import PlayerWidget
from app.ui.structure_tree import StructureTree
from app.ui.timeline import Timeline
from app.ui.structure_tree import ContainerItem
from app.ui.hex_view import HexView


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Video Container Viewer")
        self.resize(1200, 800)
        self._root = None
        self._parser = None
        self._element_map: dict = {}
        self._duration: float = 0.0
        self._last_pos: float = 0.0

        self._setup_ui()
        self._setup_actions()
        self._connect_signals()

    def _setup_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Orientation.Vertical, self)
        layout.addWidget(splitter)

        self.player = PlayerWidget()
        splitter.addWidget(self.player)

        controls = QWidget()
        controls.setFixedHeight(36)
        ctrl_layout = QHBoxLayout(controls)
        ctrl_layout.setContentsMargins(8, 4, 8, 4)
        self.play_button = QPushButton("Play / Pause")
        self.play_button.setFixedWidth(120)
        self.play_button.clicked.connect(self._on_toggle_play)
        self.time_label = QLabel("00:00.000 / 00:00.000")
        self.time_label.setStyleSheet("font-family: Consolas, 'Courier New', monospace; padding-left: 8px;")
        ctrl_layout.addWidget(self.play_button)
        ctrl_layout.addWidget(self.time_label)
        ctrl_layout.addStretch()
        splitter.addWidget(controls)

        self.timeline = Timeline()
        splitter.addWidget(self.timeline)

        self.tree = StructureTree()
        splitter.addWidget(self.tree)

        self.hex_view = HexView()
        splitter.addWidget(self.hex_view)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 0)
        splitter.setStretchFactor(2, 0)
        splitter.setStretchFactor(3, 3)
        splitter.setStretchFactor(4, 2)

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setFixedWidth(200)
        self.status.addPermanentWidget(self.progress)

    def _setup_actions(self) -> None:
        toolbar = QToolBar("Main")
        self.addToolBar(toolbar)

        open_action = QAction("Open", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.open_file)
        toolbar.addAction(open_action)

        self.close_action = QAction("Close", self)
        self.close_action.setShortcut(QKeySequence.StandardKey.Close)
        self.close_action.triggered.connect(self.close_file)
        toolbar.addAction(self.close_action)

        toolbar.addSeparator()

        self.mode_action = QAction("Cluster-only mode", self)
        self.mode_action.setCheckable(True)
        self.mode_action.setChecked(False)
        toolbar.addAction(self.mode_action)

        self.reload_action = QAction("Reopen", self)
        self.reload_action.setShortcut(QKeySequence.StandardKey.Refresh)
        self.reload_action.triggered.connect(self.reload_file)
        toolbar.addAction(self.reload_action)

    def _connect_signals(self) -> None:
        self.player.positionChanged.connect(self._on_player_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.playbackError.connect(self._on_playback_error)
        self.player.playbackStateChanged.connect(self._on_playback_state)
        self.timeline.seekRequested.connect(self._on_seek_requested)
        self.tree.elementActivated.connect(self._on_element_activated)
        self.tree.elementSelected.connect(self._on_element_selected)
        self.tree.hexRequested.connect(self._on_hex_requested)
        self.hex_view.regionActivated.connect(self._on_hex_region_activated)
        self.mode_action.toggled.connect(self._on_mode_changed)

    def _on_mode_changed(self, checked: bool) -> None:
        if self._parser:
            self._parser.set_detailed_mode(not checked)
        if self._root:
            self._rebuild_tree()

    def _rebuild_tree(self) -> None:
        if not self._parser or not self._last_path:
            return
        self.progress.setVisible(True)
        QApplication.processEvents()
        try:
            self._root = self._parser.parse(self._last_path)
            self._build_index(self._root)
            self.tree.set_root(self._root)
        except Exception as exc:
            QMessageBox.critical(self, "Parse error", str(exc))
        finally:
            self.progress.setVisible(False)

    def _build_index(self, element) -> None:
        self._element_map.clear()
        for elem in self._walk(element):
            if elem.time_ns:
                self._element_map.setdefault(elem.time_ns, []).append(elem)

    def _walk(self, element):
        yield element
        for ch in element.children:
            yield from self._walk(ch)

    def open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open video file",
            "",
            "Video files (*.webm *.mp4 *.m4v *.mov);;All files (*.*)",
        )
        if not path:
            return
        self.load_file(Path(path))

    def load_file(self, path: Path) -> None:
        self._last_path = path
        parser = parser_for_path(path)
        if parser is None:
            QMessageBox.warning(self, "Unsupported format", f"No parser for {path.suffix}")
            return
        self._parser = parser
        if self.mode_action.isChecked():
            parser.set_detailed_mode(False)
        else:
            parser.set_detailed_mode(True)

        self.player.stop()
        self.player.load_file(path)

        self.progress.setVisible(True)
        self.status.showMessage(f"Parsing: {path.name}")
        QApplication.processEvents()

        try:
            self._root = parser.parse(path)
            self._build_index(self._root)
        except Exception as exc:
            QMessageBox.critical(self, "Parse error", str(exc))
            self._root = None
            self._element_map.clear()
        finally:
            self.progress.setVisible(False)
            self.status.showMessage(f"Loaded: {path.name}")

        self._duration = 0.0
        self._last_pos = 0.0
        self._update_time_label()

        self.tree.set_root(self._root)
        if self._root is None or len(self._root.children) == 0:
            self.tree.details.setText(
                "No structure parsed. The file may be too corrupt or in an unsupported format."
            )
        else:
            self.tree.details.clear()
        self.timeline.set_duration(self._compute_duration_ns() / 1_000_000_000)
        self.timeline.set_markers(self._keyframe_markers())

    def reload_file(self) -> None:
        if hasattr(self, "_last_path") and self._last_path:
            self.load_file(self._last_path)
        else:
            self.open_file()

    def close_file(self) -> None:
        self.player.stop()
        self._root = None
        self._parser = None
        self._element_map.clear()
        self.tree.set_root(None)
        self.tree.details.clear()
        self.hex_view.clear()
        self.timeline.set_duration(0.0)
        self._duration = 0.0
        self._last_pos = 0.0
        self._update_time_label()
        self.tree.title.setText("Container structure")

    def _on_player_position(self, seconds: float) -> None:
        self._last_pos = seconds
        self._update_time_label()
        if self._parser and self._root:
            ts_ns = int(seconds * 1_000_000_000)
            elem = self._parser.get_element_at_time(self._root, ts_ns)
            if elem:
                self.tree.highlight_element(elem)
                self.tree.details.setText(elem.format_details())
        self.timeline.set_position(seconds)

    def _on_duration(self, seconds: float) -> None:
        self._duration = seconds
        self._update_time_label()
        self.timeline.set_duration(seconds)

    def _on_playback_state(self, playing: bool) -> None:
        self.play_button.setText("Pause" if playing else "Play")

    def _on_toggle_play(self) -> None:
        self.player.toggle()

    def _update_time_label(self) -> None:
        self.time_label.setText(f"{self._fmt(self._last_pos)} / {self._fmt(self._duration)}")

    @staticmethod
    def _fmt(seconds: float) -> str:
        if seconds is None or seconds < 0:
            seconds = 0.0
        total = int(seconds * 1000)
        ms = total % 1000
        total //= 1000
        s = total % 60
        m = total // 60
        return f"{m:02d}:{s:02d}.{ms:03d}"

    def _on_playback_error(self, message: str) -> None:
        self.status.showMessage(f"Player unavailable: {message} (structure view still active)")

    def _on_seek_requested(self, seconds: float) -> None:
        self.player.seek(seconds)
        if self._parser and self._root:
            ts_ns = int(seconds * 1_000_000_000)
            elem = self._parser.get_element_at_time(self._root, ts_ns)
            if elem:
                self.tree.highlight_element(elem)
                self.tree.details.setText(elem.format_details())

    def _compute_duration_ns(self) -> int:
        if self._root is None:
            return 0
        best = 0
        for elem in self._walk(self._root):
            if elem.duration_ns:
                return elem.duration_ns
            if elem.time_ns and elem.time_ns > best:
                best = elem.time_ns
        return best

    def _keyframe_markers(self) -> list:
        if self._root is None:
            return []
        markers = []
        for elem in self._walk(self._root):
            if elem.keyframe and elem.time_ns:
                markers.append(elem.time_ns / 1_000_000_000)
        return markers

    def _on_element_activated(self, element) -> None:
        if element is None:
            return
        self.tree.details.setText(element.format_details())
        if self.player.is_loaded() and element.time_ns:
            try:
                ts = element.time_ns / 1_000_000_000
                self.player.seek(ts)
            except Exception:
                pass

    def _on_element_selected(self, element) -> None:
        if element is None:
            return
        self.tree.details.setText(element.format_details())

    def _on_hex_requested(self, element) -> None:
        if element is None or not getattr(self, "_last_path", None):
            self.hex_view.set_error("No element or file selected.")
            return
        end = element.byte_offset + (element.size or 0)
        # Expand the read range to cover all descendants. Elements with an
        # "unknown" EBML size (e.g. Cluster) have a recorded size of only their
        # header, while their children extend much further.
        def _extend(e: object) -> None:
            nonlocal end
            e_end = e.byte_offset + (e.size or 0)
            if e_end > end:
                end = e_end
            for c in e.children:
                _extend(c)

        _extend(element)
        try:
            with open(self._last_path, "rb") as fh:
                fh.seek(element.byte_offset)
                data = fh.read(end - element.byte_offset)
        except OSError as exc:
            self.hex_view.set_error(str(exc))
            return
        if not data:
            self.hex_view.set_error("Segment is empty (size 0).")
            return
        self.hex_view.set_element(element, data)

    def _on_hex_region_activated(self, element) -> None:
        if element is None:
            return
        self.tree.highlight_element(element)
        self.tree.details.setText(element.format_details())


if __name__ == "__main__":
    import sys
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())
