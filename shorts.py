import re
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

LINE = re.compile(r"^\s*([0-9:.]+)\s*(?:-|–|—|to|\s)\s*([0-9:.]+)\s*(?:\|\s*(.*))?$", re.I)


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


def clean_name(name):
    name = re.sub(r'[<>:"/\\|?*]', "", name or "").strip().strip(".")
    return name[:80]


def parse_list(text):
    """Returns [(start, end, name_or_None), ...]. Raises ValueError with the line number."""
    items = []
    for number, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        m = LINE.match(raw)
        if not m:
            raise ValueError(f"Line {number} is not understood:\n{raw}\n\nUse: 00:12:30-00:13:20 | Name")
        start, end, name = m.group(1), m.group(2), (m.group(3) or "").strip()
        try:
            if to_seconds(end) <= to_seconds(start):
                raise ValueError("End time must be after start time.")
        except ValueError as e:
            raise ValueError(f"Line {number}: {e}")
        items.append((start, end, name or None))
    return items


def unique_path(base_name):
    out = SHORTS_DIR / f"{base_name}.mp4"
    n = 2
    while out.exists():
        out = SHORTS_DIR / f"{base_name}_{n}.mp4"
        n += 1
    return out


def make_short(video, start, end, name=None, index=1):
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found. Install it and reopen the terminal.")
    s, e = to_seconds(start), to_seconds(end)
    if e <= s:
        raise ValueError("End time must be after start time.")

    base_name = clean_name(name) or f"{Path(video).stem}_short_{index}"
    out = unique_path(base_name)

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