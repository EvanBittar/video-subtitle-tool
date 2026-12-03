# Video Subtitle Tool
Creates English .srt subtitles from a video using faster-whisper (offline, CPU).

## Usage
pip install -r requirements.txt
python transcribe.py "video.mp4"            # uses medium.en
python transcribe.py "video.mp4" small.en   # faster, less accurate