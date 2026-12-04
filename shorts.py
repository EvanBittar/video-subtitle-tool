import shutil
import subprocess
from pathlib import Path

from transcribe import BASE

SHORTS_DIR = BASE / "shorts"
SHORTS_DIR.mkdir(exist_ok=True)

FILTER = (
    "[0:v]split[a][b];"
    "[a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=10:3,scale=1080:1920[bg];"
    "[b]scale=1080:-2[fg];"
    "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1"
)


def to_seconds(text):
    """Accepts 90, 1:30 or 01:02:03."""
    parts = text.strip().split(":")
    if not 1 <= len(parts) <= 3:
        raise ValueError(f"Bad time: '{text}' (use HH:MM:SS)")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        raise ValueError(f"Bad time: '{text}' (use HH:MM:SS)")
    total = 0.0
    for n in nums:
        total = total * 60 + n
    return total


def make_short(video, start, end):
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found. Install it and reopen the terminal.")
    s, e = to_seconds(start), to_seconds(end)
    if e <= s:
        raise ValueError("End time must be after start time.")

    n = 1
    while True:
        out = SHORTS_DIR / f"{Path(video).stem}_short_{n}.mp4"
        if not out.exists():
            break
        n += 1

    cmd = [
        "ffmpeg", "-y", "-ss", str(s), "-i", str(video), "-t", str(e - s),
        "-filter_complex", FILTER,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", str(out),
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags)
    if result.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n" + result.stderr[-800:])
    return out