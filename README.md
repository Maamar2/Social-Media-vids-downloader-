# Social Downloader (PySide6 + yt-dlp)

Modern desktop app to download social media videos and audio with quality selection, MP3/M4A extraction, progress bars, metadata previews, drag-and-drop, and clipboard detection.

- Backend engine: `yt-dlp` with FFmpeg post-processing
- GUI: PySide6 with a modern dark theme in `style.qss`
- Concurrency: QThreadPool + QRunnable per queued item
- Settings: persisted in `settings.json`

## Features

- Paste, drag-and-drop, or auto-detect URLs from clipboard
- Queue multiple downloads with individual progress bars
- Choose mode: Video or Audio
- Video quality presets: Best, 1080p, 720p, 480p, 360p
- Audio formats: MP3 or M4A, with bitrate selection (128–320 kbps)
- Thumbnail embedding and metadata tagging (title, uploader when available)
- Resume support: yt-dlp resumes from `.part` files automatically
- Destination folder picker with persistence across sessions
- Modern dark UI via `style.qss`

## Supported platforms

Powered by yt-dlp. Common sites:
- YouTube
- TikTok
- Instagram Reels
- Twitter/X
- Facebook
- Many others supported by yt-dlp extractors

Note: Some sites may require login or cookies to access certain content. This app uses yt-dlp defaults; advanced cookie/login flows are not included by default.

## Requirements

- Python 3.10+
- FFmpeg installed and available on PATH (recommended for audio conversion and thumbnail embedding)
- Pip packages from [requirements.txt](requirements.txt)

### Install FFmpeg

Windows:
- Using winget:
  ```
  winget install --id Gyan.FFmpeg -e
  ```
- Or download build from https://www.gyan.dev/ffmpeg/builds/ and add `bin` folder to PATH

Linux (Debian/Ubuntu):
```
sudo apt update
sudo apt install ffmpeg
```

macOS (Homebrew):
```
brew install ffmpeg
```

The app will show a badge "FFmpeg: OK" if both `ffmpeg` and `ffprobe` are detected on PATH, otherwise it will warn.

## Setup

1) Create a virtual environment (optional but recommended):
```
python -m venv .venv
.\.venv\Scripts\activate  # Windows
source .venv/bin/activate # macOS/Linux
```

2) Install dependencies:
```
pip install -r requirements.txt
```

3) Run the app:
```
python main.py
```

## Usage

1) Paste a video URL into the URL field, or drag a URL from your browser and drop it into the window.
2) Choose Video or Audio. 
   - Video: pick a quality preset.
   - Audio: choose MP3 or M4A, and bitrate.
3) Pick a destination folder.
4) Click "Add to Queue", then "Start" on each item or "Start All".

Each item shows:
- Title, URL
- Thumbnail (when available)
- Status: progress %, speed, ETA
- Controls: Start, Pause, Resume, Cancel, Open, Remove

Resume:
- Pausing cancels the current worker. Resuming starts a new worker; yt-dlp resumes from partial files when possible.

Open:
- Opens the final file on completion, or opens the parent folder if the file was moved.

## Settings

Settings are stored in `settings.json` at project root. They are updated on app close and applied on next launch:
- `dest_dir`
- `mode` ("video" or "audio")
- `video_quality` ("best", "1080p", "720p", "480p", "360p")
- `audio_format` ("mp3", "m4a")
- `audio_bitrate_kbps` (int)
- `embed_thumbnail` (bool)

## Theming and Icons

- The modern dark UI is defined in [style.qss](style.qss).
- Buttons and badges use colors defined in the stylesheet.
- Icons can be placed in `assets/icons/` and wired in the UI; see `APP_ICON_PATH` and button icon wiring in [main.py](main.py). 

## Files Overview

- [requirements.txt](requirements.txt): Python dependencies
- [downloader.py](downloader.py): Core download engine built on yt-dlp
- [main.py](main.py): GUI application entry point, queue, workers, and settings persistence
- [style.qss](style.qss): Modern dark theme stylesheet
- `settings.json`: Created at runtime to persist UI selections

Key GUI entry point: [main()](main.py:609)

## Troubleshooting

- "FFmpeg missing" badge:
  - Install FFmpeg and ensure both `ffmpeg` and `ffprobe` are available on PATH.
- Slow downloads:
  - Network limitations or rate limiting from the platform. Try later or reduce concurrent downloads.
- Site not supported:
  - Update `yt-dlp` or check the specific extractor support:
    ```
    pip install --upgrade yt-dlp
    ```

## Legal

Download content only if you have the right to do so. Respect platform terms of service and copyright laws. This tool is for personal use only.

## License

MIT
## Credits

- Made by Maamar
- Thanks to FFmpeg software for the powerful media processing tools used by this app. Visit https://ffmpeg.org/