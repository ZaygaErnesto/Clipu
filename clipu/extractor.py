"""
ClipU Extractor: Extracts YouTube metadata, heatmap, transcripts, and video segments using yt-dlp.
"""
import json
import os
import re
import shutil
import threading
import time
from typing import Dict, Any, List, Optional
from pathlib import Path
import yt_dlp
from .config import get_ffmpeg_path, BIN_DIR, TEMP_DIR
from .errors import JobCancelled

CACHE_ROOT = TEMP_DIR / "cache"
META_TTL = 24 * 3600      # metadata / transcripts
SEGMENT_TTL = 6 * 3600    # downloaded segments
SOURCE_TTL = 6 * 3600     # full source video used by bulk renders
SOURCE_MAX_HEIGHT = int(os.environ.get("CLIPU_SOURCE_MAX_HEIGHT", "720"))
SEGMENT_MAX_HEIGHT = int(os.environ.get("CLIPU_SEGMENT_MAX_HEIGHT", "1080"))
SOCKET_TIMEOUT = int(os.environ.get("CLIPU_SOCKET_TIMEOUT", "20"))

# One download per key even when several renders ask for it at once.
_locks: Dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(key: str) -> threading.Lock:
    with _locks_guard:
        lock = _locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _locks[key] = lock
        return lock


def _cookie_opts() -> Dict[str, Any]:
    """Optional YouTube cookies configured via environment variables."""
    opts: Dict[str, Any] = {}
    cookies_file = os.environ.get("CLIPU_COOKIES_FILE", "").strip()
    if cookies_file:
        opts["cookiefile"] = cookies_file
    cookies_browser = os.environ.get("CLIPU_COOKIES_FROM_BROWSER", "").strip()
    if cookies_browser:
        opts["cookiesfrombrowser"] = (cookies_browser,)
    return opts


def _js_runtime_opts() -> Dict[str, Any]:
    """Enable an installed JS runtime (Node/Deno/Bun) for yt-dlp YouTube EJS."""
    runtimes: Dict[str, Dict[str, Any]] = {}
    for name in ("deno", "node", "bun"):
        if shutil.which(name):
            runtimes[name] = {}
    return {"js_runtimes": runtimes} if runtimes else {}


def _cleanup_partial_outputs(base: Path) -> None:
    """Remove partial/temp downloads for ``base`` (with or without extension)."""
    candidates = [base, *base.parent.glob(f"{base.name}.*")]
    for partial in candidates:
        try:
            if partial.is_file():
                partial.unlink()
        except OSError:
            pass


def _sleep_interruptible(delay: float, cancel_event: Optional[Any] = None) -> None:
    if cancel_event is not None and hasattr(cancel_event, "wait"):
        if cancel_event.wait(delay):
            raise JobCancelled("unduhan dibatalkan")
    else:
        time.sleep(delay)


def _find_output(base: Path) -> Optional[Path]:
    """Return the media file yt-dlp produced for ``base`` (any container)."""
    for ext in ('.mp4', '.mkv', '.webm'):
        candidate = base.with_suffix(ext)
        try:
            if candidate.exists() and candidate.stat().st_size > 0:
                return candidate
        except OSError:
            continue
    return None


def is_cache_path(path: str) -> bool:
    """True when ``path`` lives in the persistent cache directory."""
    try:
        Path(path).resolve().relative_to(CACHE_ROOT.resolve())
        return True
    except (ValueError, OSError):
        return False


def purge_stale_cache(ttl_seconds: float = SEGMENT_TTL) -> None:
    """Delete cached media older than the matching TTL (best effort)."""
    for subdir, ttl in (("segments", ttl_seconds), ("source", SOURCE_TTL)):
        directory = CACHE_ROOT / subdir
        if not directory.exists():
            continue
        cutoff = time.time() - ttl
        for p in directory.iterdir():
            try:
                if p.is_file() and p.stat().st_mtime < cutoff:
                    p.unlink()
            except OSError:
                pass



class VideoExtractor:
    def __init__(self, url: str):
        self.url = url
        self.ffmpeg_path = get_ffmpeg_path()
        self.info: Optional[Dict[str, Any]] = None

    def get_video_id(self) -> Optional[str]:
        """Extract YouTube 11-char video ID from URL."""
        if self.info and self.info.get('id'):
            return self.info['id']
        match = re.search(r'(?:v=|\/|youtu\.be\/)([0-9A-Za-z_-]{11})', self.url)
        return match.group(1) if match else None

    def _cache_file(self, kind: str, ext: str) -> Path:
        vid = self.get_video_id() or "unknown"
        directory = CACHE_ROOT / kind
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{vid}.{ext}"

    @staticmethod
    def _fresh(path: Path, ttl: float) -> bool:
        try:
            return path.exists() and (time.time() - path.stat().st_mtime) < ttl
        except OSError:
            return False

    def has_cached_source(self) -> Optional[str]:
        """Return the fresh cached full-source path if present, else None."""
        vid = self.get_video_id() or "video"
        base = CACHE_ROOT / "source" / vid
        cached = _find_output(base)
        if cached is not None and self._fresh(cached, SOURCE_TTL):
            return str(cached)
        return None

    def fetch_metadata(self, force: bool = False) -> Dict[str, Any]:
        """
        Fetches metadata without downloading the video.
        Results are cached on disk (per video id) for ``META_TTL`` seconds.
        """
        if self.info is not None and not force:
            return self.info

        cache = self._cache_file("meta", "json")
        if not force and self._fresh(cache, META_TTL):
            try:
                self.info = json.loads(cache.read_text(encoding="utf-8"))
                return self.info
            except (OSError, ValueError):
                pass

        ydl_opts = {
            'skip_download': True,
            'quiet': True,
            'no_warnings': True,
            'ignore_no_formats_error': True,
            'socket_timeout': SOCKET_TIMEOUT,
            'ffmpeg_location': str(BIN_DIR),
            **_js_runtime_opts(),
            **_cookie_opts(),
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            self.info = ydl.extract_info(self.url, download=False)

        # Persist only the fields the app actually consumes.
        keep = ('id', 'title', 'uploader', 'duration', 'thumbnail',
                'view_count', 'upload_date', 'heatmap')
        try:
            slim = {k: self.info.get(k) for k in keep}
            cache.write_text(json.dumps(slim), encoding="utf-8")
        except (OSError, TypeError):
            pass
        return self.info

    def get_heatmap_data(self) -> List[Dict[str, float]]:
        """
        Returns heatmap data: list of dicts with start_time, end_time, and value.
        Invalid / null entries are dropped. Returns an empty list when YouTube
        does not expose "Most Replayed" data for the video.

        NOTE: Heatmap availability on YouTube is *not* guaranteed. As of 2026 a
        large share of videos (even multi-million-view uploads) return no heatmap.
        Callers MUST handle an empty list and use a fallback strategy.
        """
        if self.info is None:
            self.fetch_metadata()

        heatmap = self.info.get("heatmap")
        if not heatmap:
            return []

        cleaned: List[Dict[str, float]] = []
        for p in heatmap:
            if not isinstance(p, dict):
                continue
            start = p.get("start_time")
            end = p.get("end_time")
            value = p.get("value")
            if start is None or end is None or value is None:
                continue
            try:
                cleaned.append({
                    "start_time": float(start),
                    "end_time": float(end),
                    "value": float(value),
                })
            except (TypeError, ValueError):
                continue
        return cleaned

    def has_heatmap(self) -> bool:
        """True when usable 'Most Replayed' data is available for this video."""
        return len(self.get_heatmap_data()) > 0

    def probe(self) -> Dict[str, Any]:
        """
        Lightweight availability report used for validation / UI status.
        """
        info = self.fetch_metadata()
        heatmap = self.get_heatmap_data()
        return {
            "id": info.get("id"),
            "title": info.get("title"),
            "uploader": info.get("uploader"),
            "duration": info.get("duration") or 0,
            "view_count": info.get("view_count"),
            "upload_date": info.get("upload_date"),
            "has_heatmap": len(heatmap) > 0,
            "heatmap_points": len(heatmap),
        }

    def fetch_transcripts(self, preferred_lang: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Retrieves video transcripts/subtitles (YouTube captions or automatic captions).
        Returns a list of dicts: [{'start': ..., 'duration': ..., 'text': ...}]

        Supports both the legacy `youtube-transcript-api` (<1.0) and the new
        instance-based API (>=1.0) so the tool keeps working across versions.
        """
        vid_id = self.get_video_id()
        if not vid_id:
            return []

        langs = ['en', 'id'] if preferred_lang == 'en' else ['id', 'en']
        cache = self._cache_file("transcripts", "json")
        if preferred_lang != 'en' and self._fresh(cache, META_TTL):
            try:
                cached = json.loads(cache.read_text(encoding="utf-8"))
                if isinstance(cached, list):
                    return cached
            except (OSError, ValueError):
                pass

        try:
            from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore
        except Exception:
            return []

        data = None

        # --- New API (youtube-transcript-api >= 1.x) ---
        try:
            api = YouTubeTranscriptApi()
            if hasattr(api, "list") and hasattr(api, "fetch"):
                transcript_list = api.list(vid_id)
                transcript = self._pick_transcript(transcript_list, preferred_langs=langs)
                if transcript is not None:
                    fetched = transcript.fetch()
                    data = self._normalize_transcript(fetched)
        except Exception:
            data = None

        # --- Legacy API (< 1.x) ---
        if data is None:
            try:
                transcript_list = YouTubeTranscriptApi.list_transcripts(vid_id)
                transcript = self._pick_transcript(transcript_list, preferred_langs=langs)
                if transcript is not None:
                    fetched = transcript.fetch()
                    data = self._normalize_transcript(fetched)
            except Exception:
                data = None

        if data and preferred_lang != 'en':
            try:
                cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            except (OSError, TypeError):
                pass
        return data or []

    @staticmethod
    def _pick_transcript(transcript_list, preferred_langs: Optional[List[str]] = None):
        """Prefer manual captions over auto-generated captions in preferred languages."""
        langs = preferred_langs or ['id', 'en']
        try:
            return transcript_list.find_manually_created_transcript(langs)
        except Exception:
            pass
        try:
            return transcript_list.find_transcript(langs)
        except Exception:
            pass
        try:
            return next(iter(transcript_list))
        except Exception:
            return None

    @staticmethod
    def _normalize_transcript(fetched) -> List[Dict[str, Any]]:
        """Normalize transcript objects (v1.x dataclasses or legacy dicts) to plain dicts."""
        out: List[Dict[str, Any]] = []
        for item in fetched:
            if isinstance(item, dict):
                start = item.get("start")
                duration = item.get("duration")
                text = item.get("text", "")
            else:  # dataclass (v1.x)
                start = getattr(item, "start", None)
                duration = getattr(item, "duration", None)
                text = getattr(item, "text", "")
            if start is None:
                continue
            out.append({
                "start": float(start),
                "duration": float(duration or 0.0),
                "text": (text or "").strip(),
            })
        return out

    def download_segment(
        self,
        start_time: float,
        end_time: float,
        output_filename: str,
        retries: int = 3,
        progress_cb: Optional[Any] = None,
        cancel_event: Optional[Any] = None,
    ) -> str:
        """
        Downloads a specific segment of the video [start_time, end_time] in seconds.
        Returns the path to the downloaded file.

        Segments are cached in ``.temp/cache/segments`` keyed by video id and
        the requested range, so re-rendering the same window does not download
        it again. Cache files are persistent; callers must NOT delete them.

        YouTube segment downloads can intermittently fail inside yt-dlp's ffmpeg
        merge step, so we retry and progressively relax options.
        """
        vid = self.get_video_id() or "video"
        segment_dir = CACHE_ROOT / "segments"
        segment_dir.mkdir(parents=True, exist_ok=True)
        key = f"{vid}_{int(round(start_time * 10))}_{int(round(end_time * 10))}"
        base = segment_dir / key

        cached = _find_output(base)
        if cached is not None and self._fresh(cached, SEGMENT_TTL):
            return str(cached)

        purge_stale_cache()

        def range_callback(info_dict, ydl):
            return [{'start_time': start_time, 'end_time': end_time}]

        def progress_hook(d):
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelled("unduhan dibatalkan")
            if progress_cb is None or d.get('status') != 'downloading':
                return
            total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
            done = d.get('downloaded_bytes') or 0
            if total:
                try:
                    progress_cb(min(100.0, max(0.0, done * 100.0 / total)))
                except Exception:
                    pass

        # Use fast stream-copy (force_keyframes_at_cuts=False) since VideoProcessor
        # re-encodes the clip anyway; prefer HTTPS DASH over untested m3u8 and
        # always keep a bestvideo+bestaudio fallback for videos without muxed streams.
        attempts = [
            {
                'force_keyframes_at_cuts': False,
                'format': (
                    f'bestvideo[height<={SEGMENT_MAX_HEIGHT}][protocol^=https][vcodec^=avc1][ext=mp4]+bestaudio[protocol^=https][ext=m4a]'
                    f'/bestvideo[height<={SEGMENT_MAX_HEIGHT}][protocol^=https][ext=mp4]+bestaudio[protocol^=https][ext=m4a]'
                    f'/bestvideo[height<={SEGMENT_MAX_HEIGHT}]+bestaudio'
                    f'/best[height<={SEGMENT_MAX_HEIGHT}]/best'
                ),
            },
            {
                'force_keyframes_at_cuts': False,
                'format': (
                    'bestvideo[height<=720][protocol^=https]+bestaudio[protocol^=https]'
                    '/bestvideo[height<=720]+bestaudio/bestvideo+bestaudio/best'
                ),
            },
            {
                'force_keyframes_at_cuts': False,
                'format': 'bestvideo+bestaudio/best',
            },
        ]

        ffmpeg_net_args = [
            '-rw_timeout', str(SOCKET_TIMEOUT * 1_000_000),
            '-reconnect', '1',
            '-reconnect_streamed', '1',
            '-reconnect_delay_max', '5',
        ]

        with _lock_for(f"segment:{key}"):
            # Two renders may want the same window at once; the first one
            # downloads while the others wait and then reuse the cache.
            cached = _find_output(base)
            if cached is not None and self._fresh(cached, SEGMENT_TTL):
                if progress_cb is not None:
                    try:
                        progress_cb(100.0)
                    except Exception:
                        pass
                return str(cached)

            last_error: Optional[Exception] = None
            for i in range(max(retries, len(attempts))):
                if cancel_event is not None and cancel_event.is_set():
                    raise JobCancelled("unduhan dibatalkan")
                variant = attempts[min(i, len(attempts) - 1)]
                ydl_opts = {
                    'format': variant['format'],
                    'outtmpl': f"{base}.%(ext)s",
                    'download_ranges': range_callback,
                    'force_keyframes_at_cuts': variant['force_keyframes_at_cuts'],
                    'ffmpeg_location': str(BIN_DIR),
                    'external_downloader_args': {'ffmpeg_i': ffmpeg_net_args},
                    'socket_timeout': SOCKET_TIMEOUT,
                    'concurrent_fragment_downloads': 4,
                    'quiet': True,
                    'no_warnings': True,
                    'retries': 3,
                    'fragment_retries': 3,
                    'progress_hooks': [progress_hook],
                    **_js_runtime_opts(),
                    **_cookie_opts(),
                }
                try:
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        ydl.download([self.url])

                    found = _find_output(base)
                    if found is not None:
                        if progress_cb is not None:
                            try:
                                progress_cb(100.0)
                            except Exception:
                                pass
                        return str(found)
                    raise FileNotFoundError(f"No output file produced for {output_filename}")

                except JobCancelled:
                    raise
                except Exception as e:  # noqa: BLE001 - retry across heterogeneous yt-dlp errors
                    last_error = e
                    # Clean partial outputs before retrying.
                    _cleanup_partial_outputs(base)
                    if i + 1 < max(retries, len(attempts)):
                        _sleep_interruptible(min(1.0 * (i + 1), 3.0), cancel_event)

            raise RuntimeError(f"Segment download failed after {retries} attempts: {last_error}")

    def fetch_source(
        self,
        progress_cb: Optional[Any] = None,
        cancel_event: Optional[Any] = None,
    ) -> str:
        """
        Download the whole video once into ``.temp/cache/source`` and return its
        path. Used by bulk renders so N clips cost one download instead of N.

        A per-video lock makes concurrent renders share a single download. The
        file is capped at ``CLIPU_SOURCE_MAX_HEIGHT`` (default 720p) to keep the
        cache small, and expires after ``SOURCE_TTL``.
        """
        vid = self.get_video_id() or "video"
        source_dir = CACHE_ROOT / "source"
        source_dir.mkdir(parents=True, exist_ok=True)
        base = source_dir / vid

        cached = _find_output(base)
        if cached is not None and self._fresh(cached, SOURCE_TTL):
            return str(cached)

        def progress_hook(d):
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelled("unduhan dibatalkan")
            if progress_cb is None or d.get('status') != 'downloading':
                return
            total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
            done = d.get('downloaded_bytes') or 0
            if total:
                try:
                    progress_cb(min(100.0, max(0.0, done * 100.0 / total)))
                except Exception:
                    pass

        formats = (
            f"bestvideo[height<={SOURCE_MAX_HEIGHT}][protocol^=https][vcodec^=avc1][ext=mp4]+bestaudio[protocol^=https][ext=m4a]"
            f"/bestvideo[height<={SOURCE_MAX_HEIGHT}][ext=mp4]+bestaudio[ext=m4a]"
            f"/best[height<={SOURCE_MAX_HEIGHT}][ext=mp4]"
            f"/bestvideo[height<={SOURCE_MAX_HEIGHT}]+bestaudio/bestvideo+bestaudio/best",
            "bestvideo+bestaudio/best",
        )

        with _lock_for(f"source:{vid}"):
            # Another render may have finished the download while we waited.
            cached = _find_output(base)
            if cached is not None and self._fresh(cached, SOURCE_TTL):
                return str(cached)

            purge_stale_cache()
            last_error: Optional[Exception] = None
            for idx, fmt in enumerate(formats):
                if cancel_event is not None and cancel_event.is_set():
                    raise JobCancelled("unduhan dibatalkan")
                ydl_opts = {
                    'format': fmt,
                    'outtmpl': f"{base}.%(ext)s",
                    'ffmpeg_location': str(BIN_DIR),
                    'socket_timeout': SOCKET_TIMEOUT,
                    'concurrent_fragment_downloads': 4,
                    'quiet': True,
                    'no_warnings': True,
                    'retries': 3,
                    'fragment_retries': 3,
                    'progress_hooks': [progress_hook],
                    **_js_runtime_opts(),
                    **_cookie_opts(),
                }
                try:
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        ydl.download([self.url])
                    found = _find_output(base)
                    if found is not None:
                        return str(found)
                    raise FileNotFoundError("No output file produced for source download")
                except JobCancelled:
                    raise
                except Exception as e:  # noqa: BLE001 - retry with a simpler format
                    last_error = e
                    _cleanup_partial_outputs(base)
                    if idx + 1 < len(formats):
                        _sleep_interruptible(min(1.0 * (idx + 1), 3.0), cancel_event)

        raise RuntimeError(f"Source download failed: {last_error}")
