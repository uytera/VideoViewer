from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

from PyQt6.QtCore import QUrl, pyqtSignal
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import QWidget, QVBoxLayout


class PlayerWidget(QWidget):
    positionChanged = pyqtSignal(float)
    durationChanged = pyqtSignal(float)
    playbackError = pyqtSignal(str)
    playbackStateChanged = pyqtSignal(bool)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(220)
        self.setStyleSheet("background: black;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._video = QVideoWidget()
        layout.addWidget(self._video)

        self._player = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        self._player.setVideoOutput(self._video)

        self._player.positionChanged.connect(lambda ms: self.positionChanged.emit(ms / 1000.0))
        self._player.durationChanged.connect(lambda ms: self.durationChanged.emit(ms / 1000.0))
        self._player.mediaStatusChanged.connect(self._on_status)
        self._player.errorOccurred.connect(self._on_error)
        self._player.playbackStateChanged.connect(
            lambda s: self.playbackStateChanged.emit(s == QMediaPlayer.PlaybackState.PlayingState)
        )

        self._file: Optional[str] = None
        self._ready = False

    def _on_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status in (
            QMediaPlayer.MediaStatus.LoadedMedia,
            QMediaPlayer.MediaStatus.BufferingMedia,
            QMediaPlayer.MediaStatus.StalledMedia,
            QMediaPlayer.MediaStatus.BufferedMedia,
        ):
            self._ready = True
        elif status in (
            QMediaPlayer.MediaStatus.NoMedia,
            QMediaPlayer.MediaStatus.InvalidMedia,
        ):
            self._ready = False

    def _on_error(self, error: QMediaPlayer.Error, message: str) -> None:
        self._ready = False
        self.playbackError.emit(message or str(error))

    def load_file(self, path: Union[str, Path]) -> None:
        self._file = str(path)
        self._ready = False
        self._player.setSource(QUrl.fromLocalFile(str(path)))
        self._player.play()

    def play(self) -> None:
        self._player.play()

    def pause(self) -> None:
        self._player.pause()

    def toggle(self) -> None:
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def seek(self, seconds: float) -> None:
        if self._ready:
            self._player.setPosition(int(seconds * 1000))

    def stop(self) -> None:
        self._player.stop()
        self._ready = False
        self._file = None

    def is_loaded(self) -> bool:
        return self._ready and self._file is not None
