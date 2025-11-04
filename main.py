#!/usr/bin/env python3
import os
import sys
import json
import threading
from typing import Dict, Any, Optional, List

from PySide6.QtCore import Qt, QObject, Signal, Slot, QRunnable, QThreadPool, QSize, QUrl, QTimer, QPointF
from PySide6.QtGui import QIcon, QPixmap, QDesktopServices, QAction, QPainter, QColor, QPen, QBrush, QPainterPath, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QVBoxLayout,
    QFormLayout,
    QProgressBar,
    QPlainTextEdit,
    QScrollArea,
    QFrame,
    QMessageBox,
    QDialog,
    QDialogButtonBox,
    QSpacerItem,
    QSizePolicy,
)

import requests

# Local downloader backend
import downloader
from downloader import DownloadOptions


APP_TITLE = "Social Downloader"
DEFAULT_DEST_DIR = os.path.join(os.path.expanduser("~"), "Downloads", "SocialDownloader")
STYLE_FILE = "style.qss"
APP_ICON_PATH = None  # set to asset path if available later

# Settings persistence
SETTINGS_FILE = "settings.json"
DEFAULT_SETTINGS: Dict[str, Any] = {
    "dest_dir": DEFAULT_DEST_DIR,
    "mode": "video",  # "video" | "audio"
    "video_quality": "best",  # best|1080p|720p|480p|360p (lowercase)
    "audio_format": "mp3",    # mp3|m4a
    "audio_bitrate_kbps": 192,
    "embed_thumbnail": True,
}

def load_settings() -> Dict[str, Any]:
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            # Merge with defaults
            merged = {**DEFAULT_SETTINGS, **data}
            # Normalize some fields
            merged["mode"] = (merged.get("mode") or "video").lower()
            merged["video_quality"] = (merged.get("video_quality") or "best").lower()
            merged["audio_format"] = (merged.get("audio_format") or "mp3").lower()
            try:
                merged["audio_bitrate_kbps"] = int(merged.get("audio_bitrate_kbps") or 192)
            except Exception:
                merged["audio_bitrate_kbps"] = 192
            merged["embed_thumbnail"] = bool(merged.get("embed_thumbnail", True))
            if not merged.get("dest_dir"):
                merged["dest_dir"] = DEFAULT_DEST_DIR
            return merged
    except Exception:
        pass
    return DEFAULT_SETTINGS.copy()

def save_settings(settings: Dict[str, Any]) -> None:
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
    except Exception:
        # Non-fatal; log will capture on close if needed
        pass


def ensure_dir(path: str):
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        pass


def make_icon(name: str, size: int = 24) -> QIcon:
    """Generate a simple vector icon for common actions."""
    # Palette
    fg = QColor("#dfe7ef")
    accent = QColor("#7c5cff")

    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(fg)
    pen.setWidthF(max(1.8, size / 14.0))
    p.setPen(pen)
    brush = QBrush(fg)
    p.setBrush(brush)

    m = int(size * 0.18)  # margin
    w = size
    h = size

    def draw_play():
        pts = [
            (m, m),
            (w - m, h / 2),
            (m, h - m),
        ]
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(accent))
        poly = [QPointF(x, y) for x, y in pts]
        p.drawPolygon(QPolygonF(poly))

    def draw_pause():
        bar_w = (w - 3 * m) / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(accent))
        p.drawRoundedRect(int(m), int(m), int(bar_w), int(h - 2 * m), 3, 3)
        p.drawRoundedRect(int(2 * m + bar_w), int(m), int(bar_w), int(h - 2 * m), 3, 3)

    def draw_cancel():
        pen2 = QPen(QColor("#ef4444"))
        pen2.setWidthF(max(2.0, size / 12.0))
        p.setPen(pen2)
        p.setBrush(Qt.NoBrush)
        p.drawLine(m, m, w - m, h - m)
        p.drawLine(w - m, m, m, h - m)

    def draw_trash():
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(accent))
        # body
        p.drawRoundedRect(int(m), int(m + h * 0.25), int(w - 2 * m), int(h * 0.55), 4, 4)
        # lid
        p.setBrush(QBrush(fg))
        p.drawRoundedRect(int(m + w * 0.15), int(m), int(w - 2 * (m + w * 0.15)), int(h * 0.16), 3, 3)

    def draw_folder():
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(accent))
        tab_w = int(w * 0.35)
        p.drawRoundedRect(int(m), int(h * 0.28), int(w - 2 * m), int(h - h * 0.35), 6, 6)
        p.setBrush(QBrush(fg))
        p.drawRoundedRect(int(m + 4), int(h * 0.22), int(tab_w), int(h * 0.12), 3, 3)

    def draw_plus():
        pen2 = QPen(accent)
        pen2.setWidthF(max(2.2, size / 12.0))
        p.setPen(pen2)
        p.setBrush(Qt.NoBrush)
        p.drawLine(w / 2, m, w / 2, h - m)
        p.drawLine(m, h / 2, w - m, h / 2)

    def draw_info():
        # circle
        pen2 = QPen(accent)
        pen2.setWidthF(max(2.0, size / 14.0))
        p.setPen(pen2)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(int(m), int(m), int(w - 2 * m), int(h - 2 * m))
        # "i"
        p.setPen(QPen(fg))
        p.setBrush(QBrush(fg))
        p.drawRect(int(w / 2 - 1), int(h / 2 - 4), 2, 8)
        p.drawEllipse(int(w / 2 - 1.5), int(h / 2 - 8.5), 3, 3)

    def draw_play_circle():
        # circle outline
        pen2 = QPen(accent)
        pen2.setWidthF(max(2.0, size / 14.0))
        p.setPen(pen2)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(int(m), int(m), int(w - 2 * m), int(h - 2 * m))
        # play
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(accent))
        pts = [
            (m + w * 0.28, m + h * 0.22),
            (m + w * 0.70, h / 2),
            (m + w * 0.28, h - h * 0.22 - m),
        ]
        poly = [QPointF(x, y) for x, y in pts]
        p.drawPolygon(QPolygonF(poly))

    def draw_download():
        # arrow
        pen2 = QPen(accent)
        pen2.setWidthF(max(2.0, size / 13.0))
        p.setPen(pen2)
        p.setBrush(Qt.NoBrush)
        p.drawLine(w / 2, m, w / 2, h * 0.65)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(accent))
        pts = [
            (w / 2 - h * 0.12, h * 0.55),
            (w / 2, h * 0.75),
            (w / 2 + h * 0.12, h * 0.55),
        ]
        poly = [QPointF(x, y) for x, y in pts]
        p.drawPolygon(QPolygonF(poly))
        # tray
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(fg))
        p.drawRoundedRect(int(m), int(h * 0.78), int(w - 2 * m), int(h * 0.16), 3, 3)

    if name in ("play", "resume"):
        draw_play()
    elif name == "pause":
        draw_pause()
    elif name in ("cancel", "close", "x"):
        draw_cancel()
    elif name in ("trash", "remove", "delete"):
        draw_trash()
    elif name in ("folder", "open", "browse"):
        draw_folder()
    elif name in ("plus", "add"):
        draw_plus()
    elif name in ("info", "about"):
        draw_info()
    elif name in ("play-circle",):
        draw_play_circle()
    elif name in ("app", "download"):
        draw_download()
    else:
        draw_info()

    p.end()
    icon = QIcon(pm)
    return icon

class WorkerSignals(QObject):
    meta = Signal(dict)  # metadata like title/thumbnail
    progress = Signal(dict)  # percent, speed, eta, etc.
    finished = Signal(dict)  # result dict
    error = Signal(str)
    cancelled = Signal()
    log = Signal(str)


class DownloadWorker(QRunnable):
    def __init__(self, url: str, options: DownloadOptions):
        super().__init__()
        self.url = url
        self.options = options
        self.signals = WorkerSignals()
        self._cancel_lock = threading.Lock()
        self._cancelled = False

    def request_cancel(self):
        with self._cancel_lock:
            self._cancelled = True

    def is_cancelled(self) -> bool:
        with self._cancel_lock:
            return self._cancelled

    def _progress_cb(self, payload: Dict[str, Any]):
        if self.is_cancelled():
            raise RuntimeError("USER_CANCELLED")
        self.signals.progress.emit(payload)

    def run(self):
        try:
            # Prefetch metadata for UI
            self.signals.log.emit("Fetching metadata...")
            meta = downloader.fetch_metadata(self.url)
            self.signals.meta.emit(meta)

            self.signals.log.emit("Starting download...")
            res = downloader.download(self.options, progress_callback=self._progress_cb)
            if self.is_cancelled():
                self.signals.cancelled.emit()
                return
            if res.get("success"):
                self.signals.finished.emit(res)
            else:
                self.signals.error.emit(res.get("error") or "Unknown error")
        except Exception as e:
            if "USER_CANCELLED" in str(e):
                self.signals.cancelled.emit()
            else:
                self.signals.error.emit(str(e))


class DownloadItemWidget(QFrame):
    start_clicked = Signal(object)   # emits self
    pause_clicked = Signal(object)   # emits self
    resume_clicked = Signal(object)  # emits self
    cancel_clicked = Signal(object)  # emits self
    remove_clicked = Signal(object)  # emits self
    open_file_clicked = Signal(object)  # emits self
    open_folder_clicked = Signal(object)  # emits self
    copy_url_clicked = Signal(object)  # emits self

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.setObjectName("DownloadItem")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFrameShadow(QFrame.Shadow.Raised)

        self.url = url
        self.title: str = "Fetching..."
        self.thumbnail_url: Optional[str] = None
        self.final_path: Optional[str] = None
        self.running: bool = False
        self.paused: bool = False
        self.completed: bool = False
        self.failed: bool = False

        # UI
        self.thumb_label = QLabel()
        self.thumb_label.setFixedSize(80, 80)
        self.thumb_label.setScaledContents(True)
        self.thumb_label.setPixmap(QPixmap())

        self.title_label = QLabel(self.title)
        self.title_label.setObjectName("ItemTitle")
        self.url_label = QLabel(url)
        self.url_label.setObjectName("ItemUrl")
        self.url_label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        self.status_label = QLabel("Queued")
        self.status_label.setObjectName("ItemStatus")

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)

        # Buttons
        self.btn_start = QToolButton()
        self.btn_start.setText("Start")
        self.btn_start.setObjectName("StartButton")
        self.btn_pause = QToolButton()
        self.btn_pause.setText("Pause")
        self.btn_pause.setObjectName("PauseButton")
        self.btn_pause.setEnabled(False)
        self.btn_resume = QToolButton()
        self.btn_resume.setText("Resume")
        self.btn_resume.setObjectName("ResumeButton")
        self.btn_resume.setEnabled(False)
        self.btn_cancel = QToolButton()
        self.btn_cancel.setText("Cancel")
        self.btn_cancel.setObjectName("CancelButton")
        self.btn_cancel.setEnabled(False)
        self.btn_open = QToolButton()
        self.btn_open.setText("Open")
        self.btn_open.setObjectName("OpenButton")
        self.btn_open.setEnabled(False)
        self.btn_open_folder = QToolButton()
        self.btn_open_folder.setText("Open Folder")
        self.btn_open_folder.setObjectName("OpenFolderButton")
        self.btn_copy = QToolButton()
        self.btn_copy.setText("Copy URL")
        self.btn_copy.setObjectName("CopyUrlButton")
        self.btn_remove = QToolButton()
        self.btn_remove.setText("Remove")
        self.btn_remove.setObjectName("RemoveButton")

        # Icons
        icon_size = QSize(20, 20)
        for b in (
            self.btn_start,
            self.btn_pause,
            self.btn_resume,
            self.btn_cancel,
            self.btn_open,
            self.btn_open_folder,
            self.btn_copy,
            self.btn_remove,
        ):
            b.setIconSize(icon_size)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setAutoRaise(False)
            b.setMinimumHeight(28)

        self.btn_start.setIcon(make_icon("play", 24))
        self.btn_pause.setIcon(make_icon("pause", 24))
        self.btn_resume.setIcon(make_icon("resume", 24))
        self.btn_cancel.setIcon(make_icon("cancel", 24))
        self.btn_open.setIcon(make_icon("open", 24))
        self.btn_open_folder.setIcon(make_icon("folder", 24))
        self.btn_copy.setIcon(make_icon("info", 24))
        self.btn_remove.setIcon(make_icon("trash", 24))
        # Tooltips for clarity
        self.btn_start.setToolTip("Start download for this item")
        self.btn_pause.setToolTip("Pause the current download")
        self.btn_resume.setToolTip("Resume the paused download")
        self.btn_cancel.setToolTip("Cancel the current download")
        self.btn_open.setToolTip("Open the downloaded file")
        self.btn_open_folder.setToolTip("Open the folder containing the file")
        self.btn_copy.setToolTip("Copy the original URL to clipboard")
        self.btn_remove.setToolTip("Remove this item from the queue")
        # Layout
        meta_layout = QVBoxLayout()
        meta_layout.addWidget(self.title_label)
        meta_layout.addWidget(self.url_label)
        meta_layout.addWidget(self.status_label)
        self.detail_label = QLabel("")
        self.detail_label.setObjectName("ItemDetail")
        meta_layout.addWidget(self.detail_label)

        top_layout = QHBoxLayout()
        top_layout.addWidget(self.thumb_label)
        top_layout.addLayout(meta_layout)
        top_layout.addStretch()

        btn_layout = QHBoxLayout()
        btn_layout.addWidget(self.btn_start)
        btn_layout.addWidget(self.btn_pause)
        btn_layout.addWidget(self.btn_resume)
        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addWidget(self.btn_open)
        btn_layout.addWidget(self.btn_open_folder)
        btn_layout.addWidget(self.btn_copy)
        btn_layout.addWidget(self.btn_remove)
        btn_layout.addStretch()

        root = QVBoxLayout(self)
        root.addLayout(top_layout)
        root.addWidget(self.progress)
        root.addLayout(btn_layout)

        # Signals
        self.btn_start.clicked.connect(lambda: self.start_clicked.emit(self))
        self.btn_pause.clicked.connect(lambda: self.pause_clicked.emit(self))
        self.btn_resume.clicked.connect(lambda: self.resume_clicked.emit(self))
        self.btn_cancel.clicked.connect(lambda: self.cancel_clicked.emit(self))
        self.btn_open.clicked.connect(lambda: self.open_file_clicked.emit(self))
        self.btn_open_folder.clicked.connect(lambda: self.open_folder_clicked.emit(self))
        self.btn_copy.clicked.connect(lambda: self.copy_url_clicked.emit(self))
        self.btn_remove.clicked.connect(lambda: self.remove_clicked.emit(self))

    def set_metadata(self, title: str, thumb_url: Optional[str]):
        self.title = title or self.title
        self.thumbnail_url = thumb_url
        self.title_label.setText(self.title)
        if thumb_url:
            try:
                # Fetch thumbnail in UI thread for simplicity; small images
                r = requests.get(thumb_url, timeout=10)
                if r.ok:
                    pix = QPixmap()
                    pix.loadFromData(r.content)
                    self.thumb_label.setPixmap(pix)
            except Exception:
                pass

    def set_status(self, txt: str):
        self.status_label.setText(txt)
        state = "idle"
        low = (txt or "").lower()
        if low.startswith("error") or "error" in low or "failed" in low:
            state = "error"
            self.failed = True
        elif "completed" in low or low.startswith("completed"):
            state = "done"
        elif "paused" in low:
            state = "paused"
        elif "cancel" in low:
            state = "cancelled"
        elif "starting" in low or "running" in low or "converting" in low:
            state = "running"
        else:
            state = "info"
        self.status_label.setProperty("state", state)
        try:
            self.status_label.style().unpolish(self.status_label)
            self.status_label.style().polish(self.status_label)
        except Exception:
            pass

    def set_progress(self, percent: float):
        self.progress.setValue(int(max(0, min(100, percent))))

    def set_running_state(self, running: bool):
        self.running = running
        self.btn_start.setEnabled(not running and not self.completed)
        self.btn_pause.setEnabled(running)
        self.btn_resume.setEnabled(False)
        self.btn_cancel.setEnabled(running)
        self.btn_open.setEnabled(self.completed)

    def set_paused_state(self):
        self.running = False
        self.paused = True
        self.btn_start.setEnabled(False)
        self.btn_pause.setEnabled(False)
        self.btn_resume.setEnabled(True)
        self.btn_cancel.setEnabled(False)

    def set_completed(self, path: str):
        self.completed = True
        self.final_path = path
        self.set_status("Completed")
        self.set_progress(100)
        self.set_running_state(False)
        self.btn_open.setEnabled(True)
        self.btn_start.setEnabled(False)
        self.btn_pause.setEnabled(False)
        self.btn_resume.setEnabled(False)
        self.btn_cancel.setEnabled(False)


class SettingsDialog(QDialog):
    def __init__(self, parent=None, current: Optional[Dict[str, Any]] = None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setModal(True)
        self._values = (current or {}).copy()

        self.dest_edit = QLineEdit(self._values.get("dest_dir") or "")
        self.btn_browse = QPushButton("Browse")

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Video", "Audio"])
        mode = (self._values.get("mode") or "video").lower()
        self.mode_combo.setCurrentText("Audio" if mode == "audio" else "Video")

        self.quality_combo = QComboBox()
        self.quality_combo.addItems(["Best", "1080p", "720p", "480p", "360p"])
        vq = (self._values.get("video_quality") or "best").lower()
        self.quality_combo.setCurrentText("Best" if vq == "best" else vq.upper())

        self.audio_fmt_combo = QComboBox()
        self.audio_fmt_combo.addItems(["mp3", "m4a"])
        self.audio_fmt_combo.setCurrentText((self._values.get("audio_format") or "mp3").lower())

        self.bitrate_combo = QComboBox()
        self.bitrate_combo.addItems(["128", "160", "192", "256", "320"])
        self.bitrate_combo.setCurrentText(str(self._values.get("audio_bitrate_kbps") or 192))

        self.embed_chk = QCheckBox("Embed thumbnail")
        self.embed_chk.setChecked(bool(self._values.get("embed_thumbnail", True)))

        self.btn_browse.clicked.connect(self._on_browse)

        form = QFormLayout()
        dest_row = QHBoxLayout()
        dest_row.addWidget(self.dest_edit, 1)
        dest_row.addWidget(self.btn_browse)
        dest_w = QWidget()
        dest_w.setLayout(dest_row)
        form.addRow("Save to:", dest_w)
        form.addRow("Mode:", self.mode_combo)
        form.addRow("Quality:", self.quality_combo)
        form.addRow("Audio format:", self.audio_fmt_combo)
        form.addRow("Bitrate (kbps):", self.bitrate_combo)
        form.addRow("", self.embed_chk)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.addLayout(form)
        root.addWidget(buttons)

    def _on_browse(self):
        d = QFileDialog.getExistingDirectory(self, "Select download directory", self.dest_edit.text() or "")
        if d:
            self.dest_edit.setText(d)

    def values(self) -> Dict[str, Any]:
        return {
            "dest_dir": self.dest_edit.text().strip(),
            "mode": "audio" if self.mode_combo.currentText().lower() == "audio" else "video",
            "video_quality": self.quality_combo.currentText().lower(),
            "audio_format": self.audio_fmt_combo.currentText().lower(),
            "audio_bitrate_kbps": int(self.bitrate_combo.currentText()),
            "embed_thumbnail": self.embed_chk.isChecked(),
        }

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        if APP_ICON_PATH and os.path.exists(APP_ICON_PATH):
            self.setWindowIcon(QIcon(APP_ICON_PATH))
        else:
            # Fallback programmatic app icon
            self.setWindowIcon(make_icon("app", 24))

        self.thread_pool = QThreadPool.globalInstance()
        self.items: List[DownloadItemWidget] = []
        self.workers: Dict[DownloadItemWidget, DownloadWorker] = {}

        # Top controls
        self.input_url = QLineEdit()
        self.input_url.setPlaceholderText("Paste a video URL (YouTube, TikTok, Instagram Reels, Twitter, etc.)")
        self.btn_add = QPushButton("Add to Queue")
        self.btn_start_all = QPushButton("Start All")
        self.btn_test = QPushButton("Test")
        self.btn_settings = QPushButton("Settings")

        self.combo_quality = QComboBox()
        self.combo_quality.addItems(["Best", "1080p", "720p", "480p", "360p"])

        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["Video", "Audio"])

        self.combo_audio_format = QComboBox()
        self.combo_audio_format.addItems(["mp3", "m4a"])
        self.combo_bitrate = QComboBox()
        self.combo_bitrate.addItems(["128", "160", "192", "256", "320"])
        self.chk_embed_thumb = QCheckBox("Embed thumbnail")
        self.chk_embed_thumb.setChecked(True)

        self.dest_edit = QLineEdit(DEFAULT_DEST_DIR)
        self.btn_browse = QPushButton("Browse")
 
        self.ffmpeg_status = QLabel()
        self.ffmpeg_status.setObjectName("FfmpegBadge")
        # Visible link to download FFmpeg when missing
        self.btn_ffmpeg = QToolButton()
        self.btn_ffmpeg.setText("Get FFmpeg")
        self.btn_ffmpeg.setObjectName("FfmpegLink")
        self.btn_ffmpeg.setToolTip("Open ffmpeg.org to download FFmpeg")
        self.btn_ffmpeg.setVisible(False)

        # Icons for top-level buttons
        _top_icon_size = QSize(20, 20)
        self.btn_browse.setIcon(make_icon("folder", 24))
        self.btn_browse.setIconSize(_top_icon_size)
        self.btn_add.setIcon(make_icon("plus", 24))
        self.btn_add.setIconSize(_top_icon_size)
        self.btn_start_all.setIcon(make_icon("play-circle", 24))
        self.btn_start_all.setIconSize(_top_icon_size)
        self.btn_test.setIcon(make_icon("info", 24))
        self.btn_test.setIconSize(_top_icon_size)
        self.btn_settings.setIcon(make_icon("about", 24))
        self.btn_settings.setIconSize(_top_icon_size)
        # Icon for FFmpeg link button
        self.btn_ffmpeg.setIcon(make_icon("download", 24))
        self.btn_ffmpeg.setIconSize(_top_icon_size)

        # Queue area
        self.queue_container = QWidget()
        self.queue_layout = QVBoxLayout(self.queue_container)
        self.queue_layout.setContentsMargins(0, 0, 0, 0)
        self.queue_layout.setSpacing(12)
        self.queue_layout.addStretch()

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.queue_container)

        # Log
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Logs...")

        # Compose layouts
        top_row1 = QHBoxLayout()
        top_row1.addWidget(QLabel("URL:"))
        top_row1.addWidget(self.input_url)
        top_row1.addWidget(self.btn_add)
        top_row1.addWidget(self.btn_start_all)
        top_row1.addWidget(self.btn_test)
        top_row1.addWidget(self.btn_settings)

        top_row2 = QHBoxLayout()
        top_row2.addWidget(QLabel("Mode:"))
        top_row2.addWidget(self.combo_mode)
        top_row2.addWidget(QLabel("Quality:"))
        top_row2.addWidget(self.combo_quality)
        top_row2.addWidget(QLabel("Audio:"))
        top_row2.addWidget(self.combo_audio_format)
        top_row2.addWidget(QLabel("Bitrate:"))
        top_row2.addWidget(self.combo_bitrate)
        top_row2.addWidget(self.chk_embed_thumb)
        top_row2.addStretch()

        top_row3 = QHBoxLayout()
        top_row3.addWidget(QLabel("Save to:"))
        top_row3.addWidget(self.dest_edit)
        top_row3.addWidget(self.btn_browse)
        top_row3.addWidget(self.ffmpeg_status)
        top_row3.addWidget(self.btn_ffmpeg)

        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.addLayout(top_row1)
        central_layout.addLayout(top_row2)
        central_layout.addLayout(top_row3)
        central_layout.addWidget(self.scroll, 1)
        central_layout.addWidget(self.log, 1)
        self.footer_summary = QLabel("Active: 0 | Queued: 0 | Completed: 0 | Failed: 0")
        central_layout.addWidget(self.footer_summary)
        # Credits
        self.credits_label = QLabel("Made by Maamar • Thanks to FFmpeg software")
        self.credits_label.setObjectName("Muted")
        central_layout.addWidget(self.credits_label)

        self.setCentralWidget(central)

        self._wire_signals()
        self._apply_initial_state()
        self._load_style()

        QTimer.singleShot(0, self._check_ffmpeg_and_notify)

        # Enable drag & drop URLs (basic)
        self.setAcceptDrops(True)

        # Menu - About
        about_action = QAction("About", self)
        about_action.setIcon(make_icon("info", 24))
        about_action.triggered.connect(self._show_about)
        self.menuBar().addAction(about_action)

    def _show_about(self):
        QMessageBox.information(
            self,
            "About",
            "Social Downloader\nModern GUI for downloading videos and audio from social platforms.\nBuilt with PySide6 + yt-dlp.\n\nMade by Maamar\nThanks to FFmpeg software",
        )

    def on_test_clicked(self):
        url = (self.input_url.text() or "").strip()
        if not url:
            QMessageBox.warning(self, "Input required", "Please paste a valid URL to test.")
            return
        opts = self._make_options(url)
        rep = downloader.preflight(opts)
        self._show_preflight_report(rep)

    def _show_preflight_report(self, rep: Dict[str, Any]):
        checks = rep.get("checks", {})
        ok = rep.get("ok", False)
        lines = []
        lines.append(f"URL valid: {'Yes' if checks.get('url_valid') else 'No'}")
        lines.append(f"Extractor supported: {'Yes' if checks.get('extractor_supported') else 'No'}")
        lines.append(f"Destination writable: {'Yes' if checks.get('dest_writable') else 'No'}")
        lines.append(f"FFmpeg available: {'Yes' if checks.get('ffmpeg_ok') else 'No'}")
        if checks.get("ffmpeg_version"):
            lines.append(f"FFmpeg: {checks.get('ffmpeg_version')}")
        if checks.get("ffprobe_version"):
            lines.append(f"FFprobe: {checks.get('ffprobe_version')}")
        if not ok:
            msg = checks.get("message") or "Preflight failed."
            lines.append("")
            lines.append(f"Reason: {msg}")
            if "extractor_error" in checks.get("details", {}):
                lines.append(f"Extractor error: {checks['details']['extractor_error']}")
            if "dest_error" in checks.get("details", {}):
                lines.append(f"Destination error: {checks['details']['dest_error']}")
        text = "\n".join(lines)
        mb = QMessageBox(self)
        mb.setWindowTitle("Preflight Test")
        mb.setIcon(QMessageBox.Information if ok else QMessageBox.Warning)
        mb.setText("Preflight " + ("passed" if ok else "failed"))
        mb.setInformativeText(text)
        mb.setStandardButtons(QMessageBox.Ok)
        mb.exec()

    def on_settings_clicked(self):
        cur = {
            "dest_dir": self.dest_edit.text() or DEFAULT_DEST_DIR,
            "mode": "audio" if self.combo_mode.currentText().lower() == "audio" else "video",
            "video_quality": self.combo_quality.currentText().lower(),
            "audio_format": self.combo_audio_format.currentText().lower(),
            "audio_bitrate_kbps": int(self.combo_bitrate.currentText()),
            "embed_thumbnail": self.chk_embed_thumb.isChecked(),
        }
        dlg = SettingsDialog(self, cur)
        if dlg.exec() == QDialog.Accepted:
            vals = dlg.values()
            # Apply to UI
            self.dest_edit.setText(vals["dest_dir"])
            self.combo_mode.setCurrentText("Audio" if vals["mode"] == "audio" else "Video")
            self.combo_quality.setCurrentText("Best" if vals["video_quality"] == "best" else vals["video_quality"].upper())
            self.combo_audio_format.setCurrentText(vals["audio_format"])
            self.combo_bitrate.setCurrentText(str(vals["audio_bitrate_kbps"]))
            self.chk_embed_thumb.setChecked(vals["embed_thumbnail"])
            # Persist
            self.settings.update(vals)
            save_settings(self.settings)
            # Update mode-dependent UI and ffmpeg badge
            self._on_mode_changed(self.combo_mode.currentText())
            self._check_ffmpeg_and_notify()

    def _load_style(self):
        try:
            if os.path.exists(STYLE_FILE):
                with open(STYLE_FILE, "r", encoding="utf-8") as f:
                    self.setStyleSheet(f.read())
        except Exception:
            pass

    def _wire_signals(self):
        self.btn_add.clicked.connect(self.on_add_clicked)
        self.btn_browse.clicked.connect(self.on_browse_clicked)
        self.btn_start_all.clicked.connect(self.on_start_all_clicked)
        self.combo_mode.currentTextChanged.connect(self._on_mode_changed)
        self.btn_test.clicked.connect(self.on_test_clicked)
        self.btn_settings.clicked.connect(self.on_settings_clicked)
        # Allow pressing Enter in URL field to add to queue
        self.input_url.returnPressed.connect(self.on_add_clicked)
        # Open ffmpeg.org when the link button is clicked
        self.btn_ffmpeg.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://www.ffmpeg.org/")))

    def _apply_initial_state(self):
        # Load and apply persisted settings
        self.settings = load_settings()
        dest = self.settings.get("dest_dir", DEFAULT_DEST_DIR) or DEFAULT_DEST_DIR
        ensure_dir(dest)
        self.dest_edit.setText(dest)

        mode = self.settings.get("mode", "video")
        self.combo_mode.setCurrentText("Audio" if mode.lower() == "audio" else "Video")

        vq = self.settings.get("video_quality", "best")
        # Map lowercase value to UI text casing
        vq_text = "Best" if vq.lower() == "best" else vq.upper()
        # Ensure value exists in combo
        if vq_text in [self.combo_quality.itemText(i) for i in range(self.combo_quality.count())]:
            self.combo_quality.setCurrentText(vq_text)

        af = self.settings.get("audio_format", "mp3").lower()
        if af in [self.combo_audio_format.itemText(i) for i in range(self.combo_audio_format.count())]:
            self.combo_audio_format.setCurrentText(af)

        br = str(self.settings.get("audio_bitrate_kbps", 192))
        if br in [self.combo_bitrate.itemText(i) for i in range(self.combo_bitrate.count())]:
            self.combo_bitrate.setCurrentText(br)

        self.chk_embed_thumb.setChecked(bool(self.settings.get("embed_thumbnail", True)))

        # Reflect mode-dependent enablement
        self._on_mode_changed(self.combo_mode.currentText())
        self._update_footer_summary()

    def _check_ffmpeg_and_notify(self):
        info = downloader.check_ffmpeg()
        if info.get("ffmpeg") and info.get("ffprobe"):
            self.ffmpeg_status.setText("FFmpeg: OK")
            self.ffmpeg_status.setProperty("status", "ok")
            self.btn_ffmpeg.setVisible(False)
        else:
            self.ffmpeg_status.setText("FFmpeg missing")
            self.ffmpeg_status.setProperty("status", "warn")
            self.btn_ffmpeg.setVisible(True)
            self.append_log(
                "Warning: FFmpeg is not detected on PATH. Audio conversion and thumbnail embedding may not work.\n"
                "Download FFmpeg: https://www.ffmpeg.org/ and ensure ffmpeg and ffprobe are available in PATH."
            )
 
        # Re-apply style to reflect dynamic property
        self.style().unpolish(self.ffmpeg_status)
        self.style().polish(self.ffmpeg_status)

    def append_log(self, text: str):
        self.log.appendPlainText(text)

    def _update_footer_summary(self):
        active = sum(1 for i in self.items if i.running)
        completed = sum(1 for i in self.items if i.completed)
        failed = sum(1 for i in self.items if getattr(i, "failed", False))
        queued = sum(1 for i in self.items if (not i.running and not i.completed and not getattr(i, "failed", False)))
        self.footer_summary.setText(f"Active: {active} | Queued: {queued} | Completed: {completed} | Failed: {failed}")

    def _on_mode_changed(self, mode: str):
        is_audio = mode.lower() == "audio"
        self.combo_quality.setEnabled(not is_audio)
        self.combo_audio_format.setEnabled(is_audio)
        self.combo_bitrate.setEnabled(is_audio)

    @Slot()
    def on_browse_clicked(self):
        d = QFileDialog.getExistingDirectory(self, "Select download directory", self.dest_edit.text() or DEFAULT_DEST_DIR)
        if d:
            self.dest_edit.setText(d)

    @Slot()
    def on_add_clicked(self):
        text = (self.input_url.text() or "").strip()
        if not text:
            QMessageBox.warning(self, "Input required", "Please paste a valid URL.")
            return
        # Support multi-line paste
        urls = [u.strip() for u in text.splitlines() if u.strip()]
        for url in urls:
            self._add_item(url)
        self.input_url.clear()

    def _add_item(self, url: str):
        # Insert above the stretch
        item = DownloadItemWidget(url)
        # Insert before stretch (last item)
        self.queue_layout.insertWidget(self.queue_layout.count() - 1, item)
        self.items.append(item)
        self.append_log(f"Queued: {url}")

        # Connect item signals
        item.start_clicked.connect(self._start_item)
        item.pause_clicked.connect(self._pause_item)
        item.resume_clicked.connect(self._resume_item)
        item.cancel_clicked.connect(self._cancel_item)
        item.open_file_clicked.connect(self._open_item_file)
        item.open_folder_clicked.connect(self._open_item_folder)
        item.copy_url_clicked.connect(self._copy_item_url)
        item.remove_clicked.connect(self._remove_item)
        # Focus the Start button so it's obvious what to press
        try:
            item.btn_start.setFocus()
        except Exception:
            pass

        # Auto-fetch metadata quickly
        worker = DownloadWorker(url, self._make_options(url))
        # we won't start full download yet, only metadata: run a short headless thread?
        # Instead, give it an immediate start when pressing "Start" or "Start All".
        # We can still fetch metadata by running lightweight fetch on the main thread:
        try:
            meta = downloader.fetch_metadata(url)
            item.set_metadata(meta.get("title"), meta.get("thumbnail"))
            item.set_status("Ready")
        except Exception:
            pass
        self._update_footer_summary()

    def _make_options(self, url: str) -> DownloadOptions:
        mode = "audio" if self.combo_mode.currentText().lower() == "audio" else "video"
        opt = DownloadOptions(
            url=url,
            dest_dir=self.dest_edit.text() or DEFAULT_DEST_DIR,
            mode=mode,
            video_quality=self.combo_quality.currentText().lower(),
            audio_format=self.combo_audio_format.currentText().lower(),
            audio_bitrate_kbps=int(self.combo_bitrate.currentText()),
            embed_thumbnail=self.chk_embed_thumb.isChecked(),
        )
        return opt

    def _start_item(self, item: DownloadItemWidget):
        if item in self.workers and item.running:
            return
        url = item.url
        opts = self._make_options(url)
        ensure_dir(opts.dest_dir)

        # Guard for MP3 conversion when FFmpeg is missing: provide immediate user feedback
        if opts.mode.lower() == "audio" and opts.audio_format.lower() == "mp3":
            ff = downloader.check_ffmpeg()
            if not (ff.get("ffmpeg") and ff.get("ffprobe")):
                item.set_status("Error: FFmpeg missing")
                self.append_log("FFmpeg is required for MP3 conversion. Download: https://www.ffmpeg.org/")
                mb = QMessageBox(self)
                mb.setIcon(QMessageBox.Warning)
                mb.setWindowTitle("FFmpeg required")
                mb.setText("FFmpeg is required for MP3 conversion.")
                mb.setInformativeText("Open ffmpeg.org to download FFmpeg now?")
                mb.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
                if mb.exec() == QMessageBox.Yes:
                    QDesktopServices.openUrl(QUrl("https://www.ffmpeg.org/"))
                return

        # Full preflight validation before starting
        rep = downloader.preflight(opts)
        if not rep.get("ok", False):
            item.set_status("Failed preflight")
            self._show_preflight_report(rep)
            return

        worker = DownloadWorker(url, opts)
        self.workers[item] = worker

        worker.signals.meta.connect(lambda m, it=item: self._on_item_meta(it, m))
        worker.signals.progress.connect(lambda p, it=item: self._on_item_progress(it, p))
        worker.signals.finished.connect(lambda r, it=item: self._on_item_done(it, r))
        worker.signals.error.connect(lambda e, it=item: self._on_item_error(it, e))
        worker.signals.cancelled.connect(lambda it=item: self._on_item_cancelled(it))
        worker.signals.log.connect(lambda msg, it=item: self._on_item_log(it, msg))

        item.paused = False
        item.set_status("Starting...")
        item.set_running_state(True)
        self.thread_pool.start(worker)
        self.append_log(f"Started: {url}")
        self._update_footer_summary()

    def _pause_item(self, item: DownloadItemWidget):
        worker = self.workers.get(item)
        item.paused = True
        if worker:
            worker.request_cancel()
        item.set_status("Pausing...")
        # Once hook raises and worker exits, we'll mark paused in cancelled handler.

    def _resume_item(self, item: DownloadItemWidget):
        # Resume by starting a new worker; yt-dlp will resume from partial .part if present
        item.set_status("Resuming...")
        self._start_item(item)
        item.paused = False

    def _cancel_item(self, item: DownloadItemWidget):
        worker = self.workers.get(item)
        if worker:
            worker.request_cancel()
        item.set_status("Cancelling...")

    def _remove_item(self, item: DownloadItemWidget):
        if item in self.workers:
            # best-effort cancel
            self.workers[item].request_cancel()
            self.workers.pop(item, None)
        self.items = [i for i in self.items if i is not item]
        item.setParent(None)
        item.deleteLater()
        self._update_footer_summary()

    def _open_item_file(self, item: DownloadItemWidget):
        if item.final_path and os.path.exists(item.final_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(item.final_path))
        elif item.final_path:
            # open folder if file missing
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(item.final_path)))

    def _open_item_folder(self, item: DownloadItemWidget):
        target = None
        if item.final_path:
            target = os.path.dirname(item.final_path)
        else:
            target = self.dest_edit.text() or DEFAULT_DEST_DIR
        if target:
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))

    def _prompt_open_choice(self, item: DownloadItemWidget, res: Dict[str, Any]):
        """Offer a post-download choice to open the file or its folder."""
        path = res.get("path") or item.final_path
        title = res.get("title") or (os.path.basename(path) if path else item.title or "Download")
        mb = QMessageBox(self)
        mb.setWindowTitle("Download finished")
        mb.setIcon(QMessageBox.Information)
        mb.setText(f"Finished: {title}")
        mb.setInformativeText("What would you like to do?")
        btn_open_file = mb.addButton("Open File", QMessageBox.AcceptRole)
        btn_open_folder = mb.addButton("Open Folder", QMessageBox.ActionRole)
        mb.addButton(QMessageBox.Close)
        mb.exec()
        clicked = mb.clickedButton()
        if clicked == btn_open_file and path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        elif clicked == btn_open_folder:
            self._open_item_folder(item)

    def _copy_item_url(self, item: DownloadItemWidget):
        cb = QApplication.clipboard()
        cb.setText(item.url or "")
        self.append_log(f"Copied URL: {item.url}")

    def _on_item_meta(self, item: DownloadItemWidget, meta: Dict[str, Any]):
        item.set_metadata(meta.get("title"), meta.get("thumbnail"))

    def _on_item_progress(self, item: DownloadItemWidget, p: Dict[str, Any]):
        percent = p.get("percent", 0.0)
        item.set_progress(percent)
        downloaded = p.get("downloaded_bytes") or 0
        total = p.get("total_bytes") or 0
        spd = p.get("speed")
        eta = p.get("eta")
        status = (p.get("status") or "").lower()
        # Badge mapping
        if status == "downloading":
            badge = "Running"
        elif status == "finished":
            badge = "Converting"
        else:
            badge = status.title() if status else "Running"
        text = f"{badge}  {percent:.1f}%"
        if spd:
            text += f"  |  {self._human_speed(spd)}/s"
        if eta:
            text += f"  |  ETA {int(eta)}s"
        if total:
            text += f"  |  {self._human_speed(downloaded)} of {self._human_speed(total)}"
        item.set_status(text)
        item.detail_label.setText(text)

    def _on_item_done(self, item: DownloadItemWidget, res: Dict[str, Any]):
        item.set_completed(res.get("path") or "")
        self.append_log(f"Completed: {res.get('title')} -> {res.get('path')}")
        # Detail summary
        codec_parts = []
        if res.get("vcodec"):
            codec_parts.append(res.get("vcodec"))
        if res.get("acodec"):
            codec_parts.append(res.get("acodec"))
        reso = f"{res.get('width')}x{res.get('height')}" if res.get("width") and res.get("height") else ""
        abr = res.get("abr_kbps")
        container = res.get("container")
        pp = ", ".join(res.get("postprocessors_ran") or [])
        details = []
        if container:
            details.append(f"Container: {container}")
        if reso:
            details.append(f"Resolution: {reso}")
        if abr:
            details.append(f"Audio bitrate: {abr} kbps")
        if codec_parts:
            details.append("Codecs: " + " + ".join(codec_parts))
        if pp:
            details.append("Postprocessors: " + pp)
        item.detail_label.setText(" | ".join(details))
        if item in self.workers:
            self.workers.pop(item, None)
        self._update_footer_summary()
        # Offer to open file or folder for convenience
        try:
            self._prompt_open_choice(item, res)
        except Exception:
            pass

    def _on_item_error(self, item: DownloadItemWidget, err: str):
        item.set_running_state(False)
        item.set_status(f"Error: {err}")
        item.failed = True
        self.append_log(f"Error for {item.url}: {err}")
        # Surface error prominently
        try:
            QMessageBox.critical(self, "Download error", err)
        except Exception:
            pass
        if item in self.workers:
            self.workers.pop(item, None)
        self._update_footer_summary()

    def _on_item_cancelled(self, item: DownloadItemWidget):
        if item.paused:
            item.set_status("Paused")
            item.set_paused_state()
        else:
            item.set_running_state(False)
            item.set_status("Cancelled")
        if item in self.workers:
            self.workers.pop(item, None)
        self._update_footer_summary()

    def _on_item_log(self, item: DownloadItemWidget, msg: str):
        self.append_log(f"[{item.url}] {msg}")

    def _human_speed(self, bps: float) -> str:
        try:
            bps = float(bps)
            units = ["B", "KB", "MB", "GB"]
            i = 0
            while bps >= 1024 and i < len(units) - 1:
                bps /= 1024.0
                i += 1
            return f"{bps:.1f} {units[i]}"
        except Exception:
            return "-"

    @Slot()
    def on_start_all_clicked(self):
        for it in self.items:
            if not it.running and not it.completed:
                self._start_item(it)
        self._update_footer_summary()

    # Basic drag & drop URL support
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        urls = []
        if event.mimeData().hasUrls():
            for u in event.mimeData().urls():
                urls.append(u.toString())
        elif event.mimeData().hasText():
            urls.extend([x.strip() for x in event.mimeData().text().splitlines() if x.strip()])
        for u in urls:
            # normalize file URLs to plain paths not supported; only http(s)
            if u.startswith("http://") or u.startswith("https://"):
                self._add_item(u)

    # Simple clipboard URL auto-detect (polling)
    def showEvent(self, e):
        super().showEvent(e)
        self._clip_last = ""
        self._clip_timer = QTimer(self)
        self._clip_timer.timeout.connect(self._check_clipboard)
        self._clip_timer.start(1500)

    def _check_clipboard(self):
        cb = QApplication.clipboard()
        text = cb.text().strip()
        if text and text != self._clip_last and (text.startswith("http://") or text.startswith("https://")):
            self._clip_last = text
            self.input_url.setText(text)
            self.append_log("Detected URL in clipboard.")

    def closeEvent(self, event):
        # Persist current UI selections to settings.json
        try:
            settings = {
                "dest_dir": self.dest_edit.text() or DEFAULT_DEST_DIR,
                "mode": "audio" if self.combo_mode.currentText().lower() == "audio" else "video",
                "video_quality": self.combo_quality.currentText().lower(),
                "audio_format": self.combo_audio_format.currentText().lower(),
                "audio_bitrate_kbps": int(self.combo_bitrate.currentText()),
                "embed_thumbnail": self.chk_embed_thumb.isChecked(),
            }
            save_settings(settings)
        except Exception as e:
            self.append_log(f"Failed to save settings: {e}")
        super().closeEvent(event)

def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.resize(1100, 720)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()