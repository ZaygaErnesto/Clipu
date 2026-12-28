"""
Resumable YouTube Shorts uploader using YouTube Data API v3.
"""
import os
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..errors import JobCancelled
from . import youtube_auth

CHUNK_SIZE = 4 * 1024 * 1024  # 4 MB per resumable chunk
MAX_CHUNK_RETRIES = 3

ProgressCallback = Callable[[str, float], None]


def _emit(cb: Optional[ProgressCallback], stage: str, percent: float) -> None:
    if cb:
        try:
            cb(stage, float(percent))
        except Exception:
            pass


def _check_cancel(cancel_event: Optional[object]) -> None:
    if cancel_event is not None and getattr(cancel_event, "is_set", lambda: False)():
        raise JobCancelled("upload YouTube dibatalkan")


def upload_video(
    file_path: str,
    title: str,
    description: str,
    tags: Optional[List[str]] = None,
    privacy_status: str = "private",
    category_id: str = "22",
    publish_at: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    cancel_event: Optional[object] = None,
    youtube_client: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Upload an MP4 file to YouTube via resumable upload.
    Returns ``{'video_id', 'youtube_url', 'studio_url', 'privacy_status'}``.
    """
    _check_cancel(cancel_event)
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"File video tidak ditemukan: {file_path}")

    _emit(on_progress, "uploading", 2.0)

    yt = youtube_client if youtube_client is not None else youtube_auth.build_youtube_client()

    privacy = privacy_status if privacy_status in ("private", "unlisted", "public") else "private"
    status_body: Dict[str, Any] = {
        "privacyStatus": "private" if publish_at else privacy,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at:
        status_body["publishAt"] = publish_at

    body: Dict[str, Any] = {
        "snippet": {
            "title": (title or "Clip Highlight")[:100],
            "description": description or "#Shorts",
            "tags": [t for t in (tags or []) if t][:15],
            "categoryId": category_id or "22",
        },
        "status": status_body,
    }

    if youtube_client is None:
        from googleapiclient.http import MediaFileUpload
        media = MediaFileUpload(str(path), mimetype="video/mp4", chunksize=CHUNK_SIZE, resumable=True)
    else:
        media = str(path)

    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    retries = 0
    while response is None:
        _check_cancel(cancel_event)
        try:
            status, response = request.next_chunk()
            retries = 0
            if status is not None:
                pct = min(98.0, max(2.0, float(status.progress()) * 100.0))
                _emit(on_progress, "uploading", pct)
        except JobCancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            retries += 1
            if retries > MAX_CHUNK_RETRIES:
                raise RuntimeError(f"Upload YouTube gagal: {exc}") from exc
            delay = min(2.0 * retries, 6.0)
            if cancel_event is not None and hasattr(cancel_event, "wait"):
                if cancel_event.wait(delay):
                    raise JobCancelled("upload YouTube dibatalkan")
            else:
                time.sleep(delay)

    video_id = response.get("id") if isinstance(response, dict) else None
    if not video_id:
        raise RuntimeError("YouTube API tidak mengembalikan video_id setelah upload.")

    _emit(on_progress, "done", 100.0)
    return {
        "video_id": video_id,
        "youtube_url": f"https://www.youtube.com/shorts/{video_id}",
        "studio_url": f"https://studio.youtube.com/video/{video_id}/edit",
        "privacy_status": status_body["privacyStatus"],
        "file_size": os.path.getsize(path),
    }
