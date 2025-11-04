#!/usr/bin/env python3

from dataclasses import dataclass
from typing import Optional, Callable, Dict, Any
import os
import shutil
from datetime import datetime
import subprocess

import yt_dlp


def _seconds_to_hms(seconds: Optional[int]) -> str:
    if seconds is None:
        return ""
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


@dataclass
class DownloadOptions:
    url: str
    dest_dir: str = "./downloads"
    mode: str = "video"  # "video" or "audio"
    video_quality: str = "best"  # "best", "1080p", "720p", "480p", "360p"
    audio_format: str = "mp3"  # "mp3" or "m4a"
    audio_bitrate_kbps: int = 192
    filename_template: str = "%(title)s.%(ext)s"
    embed_thumbnail: bool = True


def check_ffmpeg() -> Dict[str, Any]:
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    return {
        "ffmpeg": bool(ffmpeg_path),
        "ffprobe": bool(ffprobe_path),
        "ffmpeg_path": ffmpeg_path,
        "ffprobe_path": ffprobe_path,
    }


def _build_format_string(opts: DownloadOptions) -> str:
    if opts.mode.lower() == "audio":
        if opts.audio_format.lower() == "m4a":
            return "bestaudio[ext=m4a]/bestaudio/best"
        # generic audio; we'll convert to mp3 via postprocessor
        return "bestaudio/best"

    # Video mode
    q = opts.video_quality.lower()
    if q == "best":
        return "bestvideo+bestaudio/best"
    heights = {
        "1080p": 1080,
        "720p": 720,
        "480p": 480,
        "360p": 360,
    }
    h = heights.get(q, None)
    if h:
        # prefer mp4/m4a when possible to improve compatibility
        return (
            f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={h}]+bestaudio/"
            f"best[height<={h}]"
        )
    return "bestvideo+bestaudio/best"


def _build_postprocessors(opts: DownloadOptions) -> list:
    if opts.mode.lower() == "audio":
        pp = []
        if opts.audio_format.lower() == "mp3":
            pp.append(
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": str(opts.audio_bitrate_kbps),
                }
            )
            pp.append({"key": "FFmpegMetadata"})
            if opts.embed_thumbnail:
                pp.append({"key": "EmbedThumbnail"})
            return pp
        # Convert/extract to m4a to honor bitrate when FFmpeg is available
        pp.append(
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "m4a",
                "preferredquality": str(opts.audio_bitrate_kbps),
            }
        )
        pp.append({"key": "FFmpegMetadata"})
        if opts.embed_thumbnail:
            pp.append({"key": "EmbedThumbnail"})
        return pp

    # Video mode: ensure metadata and thumbnail embedding where supported
    pp = [{"key": "FFmpegMetadata"}]
    if opts.embed_thumbnail:
        pp.append({"key": "EmbedThumbnail"})
    return pp


def _progress_hook_wrapper(cb: Optional[Callable[[Dict[str, Any]], None]]):
    def hook(d: Dict[str, Any]):
        if cb is None:
            return
        # Normalize payload
        status = d.get("status")
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        downloaded = d.get("downloaded_bytes") or 0
        speed = d.get("speed") or 0
        eta = d.get("eta") or 0
        percent = float(downloaded) / float(total) * 100.0 if total else 0.0
        cb(
            {
                "status": status,
                "percent": percent,
                "downloaded_bytes": downloaded,
                "total_bytes": total,
                "speed": speed,
                "eta": eta,
                "filename": d.get("filename"),
                "tmpfilename": d.get("tmpfilename"),
            }
        )

    return hook


def fetch_metadata(url: str) -> Dict[str, Any]:
    ydl_opts = {
        "quiet": True,
        "skip_download": True,
        "noplaylist": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    thumb = info.get("thumbnail")
    if not thumb:
        thumbs = info.get("thumbnails") or []
        if thumbs:
            # pick the highest resolution
            thumb = sorted(thumbs, key=lambda t: t.get("height", 0), reverse=True)[0].get("url")

    return {
        "id": info.get("id"),
        "title": info.get("title"),
        "duration": info.get("duration"),
        "duration_str": _seconds_to_hms(info.get("duration")),
        "uploader": info.get("uploader") or info.get("channel"),
        "webpage_url": info.get("webpage_url") or info.get("original_url") or url,
        "thumbnail": thumb,
    }

def preflight(options: DownloadOptions) -> Dict[str, Any]:
    """Validate URL, extractor support, destination permissions, and FFmpeg availability/version."""
    checks: Dict[str, Any] = {
        "url_valid": False,
        "extractor_supported": False,
        "dest_writable": False,
        "ffmpeg_ok": True,
        "ffmpeg_version": None,
        "ffprobe_version": None,
        "audio_requirements_ok": True,
        "message": "",
        "details": {},
    }

    # URL validity (basic)
    url = options.url or ""
    if url.startswith("http://") or url.startswith("https://"):
        checks["url_valid"] = True
    else:
        checks["message"] = "Invalid URL format"
        checks["details"]["url"] = url

    # Extractor support
    try:
        ydl_opts = {"quiet": True, "skip_download": True, "noplaylist": True}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.extract_info(url, download=False)
        checks["extractor_supported"] = True
    except Exception as e:
        checks["extractor_supported"] = False
        checks["details"]["extractor_error"] = str(e)
        if not checks["message"]:
            checks["message"] = "Site/extractor may not be supported"

    # Destination writable
    try:
        os.makedirs(options.dest_dir, exist_ok=True)
        test_path = os.path.join(options.dest_dir, ".__write_test__")
        with open(test_path, "wb") as f:
            f.write(b"ok")
        os.remove(test_path)
        checks["dest_writable"] = True
    except Exception as e:
        checks["dest_writable"] = False
        checks["details"]["dest_error"] = str(e)
        if not checks["message"]:
            checks["message"] = "Destination folder is not writable"

    # FFmpeg requirements for audio conversion
    ff = check_ffmpeg()
    checks["ffmpeg_ok"] = bool(ff.get("ffmpeg") and ff.get("ffprobe"))
    if options.mode.lower() == "audio" and options.audio_format.lower() in ("mp3", "m4a"):
        # FFmpeg is required to enforce codec/bitrate conversion
        checks["audio_requirements_ok"] = checks["ffmpeg_ok"]
        if not checks["ffmpeg_ok"]:
            checks["message"] = "FFmpeg required for audio conversion"

    # Version info (if available)
    try:
        if ff.get("ffmpeg_path"):
            proc = subprocess.run([ff["ffmpeg_path"], "-version"], capture_output=True, text=True)
            if proc.stdout:
                checks["ffmpeg_version"] = proc.stdout.splitlines()[0].strip()
        if ff.get("ffprobe_path"):
            proc2 = subprocess.run([ff["ffprobe_path"], "-version"], capture_output=True, text=True)
            if proc2.stdout:
                checks["ffprobe_version"] = proc2.stdout.splitlines()[0].strip()
    except Exception as e:
        checks["details"]["ffmpeg_version_error"] = str(e)

    ok = (
        checks["url_valid"]
        and checks["extractor_supported"]
        and checks["dest_writable"]
        and checks.get("audio_requirements_ok", True)
    )
    return {
        "ok": ok,
        "checks": checks,
        "ffmpeg": ff,
    }



def download(options: DownloadOptions, progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None) -> Dict[str, Any]:
    os.makedirs(options.dest_dir, exist_ok=True)

    ff = check_ffmpeg()
    fmt = _build_format_string(options)
    postprocessors = _build_postprocessors(options)

    # Guard: FFmpeg is required for MP3 conversion
    if options.mode.lower() == "audio" and options.audio_format.lower() == "mp3" and not (ff.get("ffmpeg") and ff.get("ffprobe")):
        return {
            "success": False,
            "error": "FFmpeg is required for MP3 conversion. Download: https://www.ffmpeg.org/",
            "ffmpeg": ff,
            "path": None,
            "title": None,
            "thumbnail": None,
            "duration": None,
            "duration_str": None,
            "webpage_url": options.url,
            "ext": None,
            "completed_at": None,
        }

    # If FFmpeg is not available, disable postprocessors and thumbnail writing to allow raw download
    if not (ff.get("ffmpeg") and ff.get("ffprobe")):
        postprocessors = []
        writethumb = False
    else:
        writethumb = options.embed_thumbnail

    ydl_opts: Dict[str, Any] = {
        "outtmpl": os.path.join(options.dest_dir, options.filename_template),
        "progress_hooks": [_progress_hook_wrapper(progress_callback)],
        "postprocessors": postprocessors,
        "writethumbnail": writethumb,
        "noplaylist": True,
        "quiet": True,
        "ignoreerrors": True,
        "retries": 3,
        "concurrent_fragment_downloads": 4,
        "format": fmt,
        # Ensure FFmpeg sets target audio bitrate for extraction when applicable
        "postprocessor_args": {
            "FFmpegExtractAudio": ["-b:a", f"{options.audio_bitrate_kbps}k"]
        },
        # If merging is required, prefer mp4 for compatibility
        "merge_output_format": "mp4",
    }

    result: Dict[str, Any] = {
        "success": False,
        "error": None,
        "ffmpeg": ff,
        "path": None,
        "title": None,
        "thumbnail": None,
        "duration": None,
        "duration_str": None,
        "webpage_url": None,
        "ext": None,
        "completed_at": None,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(options.url, download=True)
            # prepare filename before postprocessing ext changes
            prepared = ydl.prepare_filename(info)

        # Derive final path from actual output on disk
        base, ext = os.path.splitext(prepared)
        preferred_ext = None
        if options.mode.lower() == "audio":
            if options.audio_format.lower() == "mp3":
                preferred_ext = "mp3"
            elif options.audio_format.lower() == "m4a":
                preferred_ext = "m4a"
        exts_to_try = []
        if preferred_ext:
            exts_to_try.append(preferred_ext)
        # Common candidates produced by yt-dlp
        exts_to_try += ["mp4", "m4a", "webm", "mkv", "m4v", "mov", "opus", "ogg", "mp3", "wav", "flac"]
        final_path = None
        final_ext = None
        for e in exts_to_try:
            p = f"{base}.{e}"
            if os.path.exists(p):
                final_path = p
                final_ext = e
                break
        if not final_path:
            # Fallback to prepared filename extension
            final_path = f"{base}{ext}"
            final_ext = ext.lstrip(".") if ext else ""

        meta = fetch_metadata(options.url)

        # Enrich with codecs/bitrate/resolution/format and postprocessors ran
        vcodec = None
        acodec = None
        abr = None
        width = None
        height = None
        fmt_str = None
        try:
            vcodec = info.get("vcodec")
            acodec = info.get("acodec")
            abr = info.get("abr")
            width = info.get("width")
            height = info.get("height")
            fmt_str = info.get("format")
        except Exception:
            pass

        result.update(
            {
                "success": True,
                "path": final_path,
                "title": meta.get("title"),
                "thumbnail": meta.get("thumbnail"),
                "duration": meta.get("duration"),
                "duration_str": meta.get("duration_str"),
                "webpage_url": meta.get("webpage_url"),
                "ext": final_ext,
                "container": final_ext,
                "vcodec": vcodec,
                "acodec": acodec,
                "abr_kbps": abr,
                "width": width,
                "height": height,
                "format_note": fmt_str,
                "postprocessors_ran": [pp.get("key") for pp in postprocessors] if postprocessors else [],
                "completed_at": datetime.utcnow().isoformat() + "Z",
            }
        )
    except Exception as e:
        result["error"] = str(e)

    return result


if __name__ == "__main__":
    import json

    # Simple manual test runner
    test_url = os.environ.get("TEST_URL", "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    opts = DownloadOptions(url=test_url, mode="audio", audio_format="mp3", audio_bitrate_kbps=192)

    def print_progress(p):
        pct = f"{p.get('percent', 0):.1f}%"
        status = p.get("status")
        speed = p.get("speed")
        eta = p.get("eta")
        print(f"[{status}] {pct} | {speed or 0} B/s | ETA {eta or 0}s")

    res = download(opts, progress_callback=print_progress)
    print(json.dumps(res, indent=2, ensure_ascii=False))