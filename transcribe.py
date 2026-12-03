import os
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

import sys
from pathlib import Path
from huggingface_hub import snapshot_download
from faster_whisper import WhisperModel

def fmt(t):
    h, m, s = int(t // 3600), int(t % 3600 // 60), int(t % 60)
    ms = int((t - int(t)) * 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def get_model(name):
    repo = f"Systran/faster-whisper-{name}"
    patterns = ["config.json", "preprocessor_config.json",
                "model.bin", "tokenizer.json", "vocabulary.*"]
    try:
        # Offline: use files already on the PC
        path = snapshot_download(repo, allow_patterns=patterns, local_files_only=True)
        print(f"Model '{name}' found on this PC.")
    except Exception:
        print(f"Downloading model '{name}' (bar shows speed and time left)...")
        path = snapshot_download(repo, allow_patterns=patterns)
    return WhisperModel(path, device="cpu", compute_type="int8")

def main(video, model_name="small.en"):
    model = get_model(model_name)
    english_only = model_name.endswith(".en")
    segments, info = model.transcribe(
        video,
        task="transcribe" if english_only else "translate",
        language="en" if english_only else None,
        vad_filter=True,
        beam_size=1,
        word_timestamps=True,
    )
    print("Detected language:", info.language)
    PAD = 0.3  # seconds to keep the subtitle on screen after the last word
    segments = list(segments)
    out = Path(video).with_suffix(".srt")
    with open(out, "w", encoding="utf-8") as f:
        for i, seg in enumerate(segments, 1):
            end = seg.end + PAD
            if i < len(segments):
                end = min(end, segments[i].start)  # don't overlap the next one
            end = max(end, seg.end)
            f.write(f"{i}\n{fmt(seg.start)} --> {fmt(end)}\n{seg.text.strip()}\n\n")
    print("Saved:", out)

if __name__ == "__main__":
    video = sys.argv[1]
    model_name = sys.argv[2] if len(sys.argv) > 2 else "small.en"
    main(video, model_name)