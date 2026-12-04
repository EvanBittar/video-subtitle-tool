import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QComboBox, QProgressBar, QPlainTextEdit, QFileDialog, QMessageBox,
)

from transcribe import transcribe_video, VIDEOS_DIR

VIDEO_FILTER = "Video / audio (*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.mp3 *.wav *.m4a);;All files (*.*)"
MODELS = ["medium.en", "small.en", "base.en", "medium", "small"]


def mmss(seconds):
    seconds = int(max(seconds, 0))
    return f"{seconds // 60}:{seconds % 60:02d}"


class Worker(QThread):
    log = Signal(str)
    progress = Signal(int, str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, video, model):
        super().__init__()
        self.video = video
        self.model = model

    def run(self):
        t0 = [None]

        def on_progress(f):
            if t0[0] is None or f == 0:
                t0[0] = time.time()
            elapsed = time.time() - t0[0]
            text = f"{int(f * 100)}%   |   elapsed {mmss(elapsed)}"
            if 0.03 < f < 1:
                text += f"   |   about {mmss(elapsed / f - elapsed)} left"
            self.progress.emit(int(f * 100), text)

        try:
            out = transcribe_video(self.video, self.model,
                                   log=self.log.emit, progress=on_progress)
            self.done.emit(str(out))
        except Exception as e:
            self.failed.emit(str(e))


class App(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Video Subtitle Tool")
        self.resize(600, 480)
        self.video = None
        self.out_file = None
        self.worker = None

        layout = QVBoxLayout(self)

        self.import_btn = QPushButton("Import video...")
        self.import_btn.clicked.connect(self.pick_video)
        layout.addWidget(self.import_btn)

        self.path_label = QLabel("No video selected")
        self.path_label.setWordWrap(True)
        layout.addWidget(self.path_label)

        row = QHBoxLayout()
        row.addWidget(QLabel("Model:"))
        self.model = QComboBox()
        self.model.addItems(MODELS)
        row.addWidget(self.model)
        row.addWidget(QLabel(".en = English speech; others translate to English"))
        row.addStretch()
        layout.addLayout(row)

        self.start_btn = QPushButton("Create subtitles")
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self.start)
        layout.addWidget(self.start_btn)

        self.bar = QProgressBar()
        layout.addWidget(self.bar)
        self.status = QLabel("")
        layout.addWidget(self.status)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        layout.addWidget(self.log_box)

        bottom = QHBoxLayout()
        self.open_btn = QPushButton("Open subtitle folder")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self.open_folder)
        bottom.addWidget(self.open_btn)
        self.videos_btn = QPushButton("Open videos folder")
        self.videos_btn.clicked.connect(lambda: os.startfile(VIDEOS_DIR))
        bottom.addWidget(self.videos_btn)
        layout.addLayout(bottom)

    def pick_video(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a video", str(VIDEOS_DIR), VIDEO_FILTER)
        if path:
            self.video = path
            self.path_label.setText(path)
            self.start_btn.setEnabled(True)
            self.open_btn.setEnabled(False)
            self.bar.setValue(0)
            self.status.setText("")

    def start(self):
        if not self.video:
            return
        self.start_btn.setEnabled(False)
        self.open_btn.setEnabled(False)
        self.bar.setValue(0)
        self.status.setText("Preparing...")
        self.worker = Worker(self.video, self.model.currentText())
        self.worker.log.connect(self.log_box.appendPlainText)
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

    def on_progress(self, value, text):
        self.bar.setValue(value)
        self.status.setText(text)

    def on_done(self, out):
        self.out_file = out
        self.start_btn.setEnabled(True)
        self.open_btn.setEnabled(True)
        QMessageBox.information(self, "Done", f"Saved:\n{out}")

    def on_failed(self, msg):
        self.log_box.appendPlainText(f"Error: {msg}")
        self.start_btn.setEnabled(True)
        QMessageBox.critical(self, "Error", msg)

    def open_folder(self):
        if self.out_file:
            os.startfile(Path(self.out_file).parent)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(app.exec())