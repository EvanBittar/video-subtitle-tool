import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QComboBox, QProgressBar, QPlainTextEdit, QFileDialog, QMessageBox,
    QGroupBox, QLineEdit, QCheckBox,
)

from transcribe import transcribe_video, VIDEOS_DIR
from shorts import make_short, SHORTS_DIR

VIDEO_FILTER = "Video / audio (*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.mp3 *.wav *.m4a);;All files (*.*)"
MODELS = ["medium.en", "small.en", "base.en", "medium", "small"]


def mmss(seconds):
    seconds = int(max(seconds, 0))
    return f"{seconds // 60}:{seconds % 60:02d}"


class Worker(QThread):
    log = Signal(str)
    progress = Signal(int, str)
    done = Signal(str, str)      # message, folder to open
    failed = Signal(str)

    def __init__(self, job):
        super().__init__()
        self.job = job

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
            msg, folder = self.job(self.log.emit, on_progress)
            self.done.emit(msg, str(folder))
        except Exception as e:
            self.failed.emit(str(e))


class App(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Video Subtitle Tool")
        self.resize(620, 640)
        self.video = None
        self.out_folder = None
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

        self.start_btn = QPushButton("Create subtitles for the whole video")
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self.start_subtitles)
        layout.addWidget(self.start_btn)

        # ---------- Shorts box ----------
        box = QGroupBox("Make a Short (vertical 9:16, blurred background)")
        box_layout = QVBoxLayout(box)
        times = QHBoxLayout()
        times.addWidget(QLabel("Start:"))
        self.start_edit = QLineEdit("00:00:00")
        self.start_edit.setFixedWidth(90)
        times.addWidget(self.start_edit)
        times.addWidget(QLabel("End:"))
        self.end_edit = QLineEdit("00:01:00")
        self.end_edit.setFixedWidth(90)
        times.addWidget(self.end_edit)
        times.addWidget(QLabel("(HH:MM:SS)"))
        times.addStretch()
        box_layout.addLayout(times)
        self.subs_check = QCheckBox("Also create subtitles for the short")
        self.subs_check.setChecked(True)
        box_layout.addWidget(self.subs_check)
        self.short_btn = QPushButton("Create short")
        self.short_btn.setEnabled(False)
        self.short_btn.clicked.connect(self.start_short)
        box_layout.addWidget(self.short_btn)
        layout.addWidget(box)

        self.bar = QProgressBar()
        layout.addWidget(self.bar)
        self.status = QLabel("")
        layout.addWidget(self.status)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        layout.addWidget(self.log_box)

        bottom = QHBoxLayout()
        self.open_btn = QPushButton("Open result folder")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self.open_folder)
        bottom.addWidget(self.open_btn)
        self.videos_btn = QPushButton("Open videos folder")
        self.videos_btn.clicked.connect(lambda: os.startfile(VIDEOS_DIR))
        bottom.addWidget(self.videos_btn)
        self.shorts_btn = QPushButton("Open shorts folder")
        self.shorts_btn.clicked.connect(lambda: os.startfile(SHORTS_DIR))
        bottom.addWidget(self.shorts_btn)
        layout.addLayout(bottom)

    # ---------- helpers ----------
    def set_busy(self, busy):
        self.import_btn.setEnabled(not busy)
        can_run = (not busy) and self.video is not None
        self.start_btn.setEnabled(can_run)
        self.short_btn.setEnabled(can_run)
        if busy:
            self.open_btn.setEnabled(False)

    def run_job(self, job, indeterminate=False):
        self.set_busy(True)
        self.status.setText("Working...")
        if indeterminate:
            self.bar.setRange(0, 0)      # moving bar while ffmpeg cuts
        else:
            self.bar.setRange(0, 100)
            self.bar.setValue(0)
        self.worker = Worker(job)
        self.worker.log.connect(self.log_box.appendPlainText)
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

    # ---------- actions ----------
    def pick_video(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a video", str(VIDEOS_DIR), VIDEO_FILTER)
        if path:
            self.video = path
            self.path_label.setText(path)
            self.set_busy(False)
            self.bar.setRange(0, 100)
            self.bar.setValue(0)
            self.status.setText("")

    def start_subtitles(self):
        video, model = self.video, self.model.currentText()

        def job(log, progress):
            out = transcribe_video(video, model, log=log, progress=progress)
            return f"Saved:\n{out}", Path(out).parent

        self.run_job(job)

    def start_short(self):
        video, model = self.video, self.model.currentText()
        start, end = self.start_edit.text(), self.end_edit.text()
        with_subs = self.subs_check.isChecked()

        def job(log, progress):
            log("Cutting the short with ffmpeg...")
            short = make_short(video, start, end)
            log(f"Short saved: {short}")
            msg = f"Short saved:\n{short}"
            if with_subs:
                srt = transcribe_video(short, model, log=log, progress=progress)
                msg += f"\n\nSubtitles:\n{srt}"
            return msg, SHORTS_DIR

        self.run_job(job, indeterminate=True)

    def on_progress(self, value, text):
        if self.bar.maximum() == 0:
            self.bar.setRange(0, 100)
        self.bar.setValue(value)
        self.status.setText(text)

    def on_done(self, msg, folder):
        self.out_folder = folder
        self.bar.setRange(0, 100)
        self.bar.setValue(100)
        self.status.setText("Done")
        self.set_busy(False)
        self.open_btn.setEnabled(True)
        QMessageBox.information(self, "Done", msg)

    def on_failed(self, msg):
        self.log_box.appendPlainText(f"Error: {msg}")
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.status.setText("Failed")
        self.set_busy(False)
        QMessageBox.critical(self, "Error", msg)

    def open_folder(self):
        if self.out_folder:
            os.startfile(self.out_folder)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(app.exec())