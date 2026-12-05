import os
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

import shutil
import sys
from pathlib import Path
from huggingface_hub import snapshot_download
from faster_whisper import WhisperModel

BASE = Path(__file__).resolve().parent
MODELS_DIR = BASE / "models"
VIDEOS_DIR = BASE / "videos"
MODELS_DIR.mkdir(exist_ok=True)
VIDEOS_DIR.mkdir(exist_ok=True)
SUBTITLES_DIR = BASE / "subtitles"
SUBTITLES_DIR.mkdir(exist_ok=True)

PAD = 0.3  # seconds to keep each subtitle after the last word
PATTERNS = ["config.json", "preprocessor_config.json",
            "model.bin", "tokenizer.json", "vocabulary.*"]


def fmt(t):
    h, m, s = int(t // 3600), int(t % 3600 // 60), int(t % 60)
    ms = int((t - int(t)) * 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

_MODEL_CACHE = {}


def get_model(name, log=print):
    if name in _MODEL_CACHE:
        return _MODEL_CACHE[name]
    _MODEL_CACHE[name] = _load_model(name, log)
    return _MODEL_CACHE[name]


def _load_model(name, log=print):
    target = MODELS_DIR / name
    if (target / "model.bin").exists():
        log(f"Model '{name}' found in models folder.")
    else:
        repo = f"Systran/faster-whisper-{name}"
        try:
            cache_path = snapshot_download(repo, allow_patterns=PATTERNS, local_files_only=True)
            log(f"Copying model '{name}' from cache into models folder...")
            target.mkdir(parents=True, exist_ok=True)
            for f in Path(cache_path).iterdir():
                if f.is_file():
                    shutil.copy2(f, target / f.name)
        except Exception:
            log(f"Downloading model '{name}' (progress bar is in the terminal)...")
            snapshot_download(repo, allow_patterns=PATTERNS, local_dir=str(target))
    return WhisperModel(str(target), device="cpu", compute_type="int8")


def transcribe_video(video, model_name="medium.en", log=print, progress=None):
    model = get_model(model_name, log)
    english_only = model_name.endswith(".en")
    log("Loading audio and starting...")
    segments, info = model.transcribe(
        str(video),
        task="transcribe" if english_only else "translate",
        language="en" if english_only else None,
        vad_filter=True,
        beam_size=1,
        word_timestamps=True,
    )
    log(f"Detected language: {info.language}")

    if progress:
        progress(0.0)
    segs = []
    for seg in segments:
        segs.append(seg)
        log(f"[{fmt(seg.start)[:8]}] {seg.text.strip()}")
        if progress and info.duration:
            progress(min(seg.end / info.duration, 1.0))

    out_dir = SUBTITLES_DIR / model_name
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / (Path(video).stem + ".srt")
    with open(out, "w", encoding="utf-8") as f:
        for i, seg in enumerate(segs, 1):
            end = seg.end + PAD
            if i < len(segs):
                end = min(end, segs[i].start)
            end = max(end, seg.end)
            f.write(f"{i}\n{fmt(seg.start)} --> {fmt(end)}\n{seg.text.strip()}\n\n")
    if progress:
        progress(1.0)
    log(f"Saved: {out}")
    return out


if __name__ == "__main__":
    video = sys.argv[1]
    model_name = sys.argv[2] if len(sys.argv) > 2 else "medium.en"
    transcribe_video(video, model_name)