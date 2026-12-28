"""
ClipU URL guard: only allow URLs that point at a YouTube video.

The backend feeds user-supplied URLs to yt-dlp, so an unrestricted URL is an
SSRF / local-file risk. Every entry point validates here before extraction.
"""
import re
from urllib.parse import urlparse

VIDEO_ID_RE = re.compile(r"(?:v=|/)([0-9A-Za-z_-]{11})(?:[?&#/]|$)")

ALLOWED_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
    "youtu.be",
}


def validate_youtube_url(url: str) -> str:
    """Return the URL unchanged or raise ``ValueError`` when it is not YouTube."""
    raw = (url or "").strip()
    if not raw:
        raise ValueError("URL kosong. Masukkan URL video YouTube.")

    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL harus memakai http:// atau https://.")

    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise ValueError("Hanya URL YouTube yang didukung (youtube.com / youtu.be).")

    # Require a plausible 11-character video id somewhere in the URL.
    if host == "youtu.be":
        video_id = parsed.path.strip("/").split("/")[0]
        if not re.fullmatch(r"[0-9A-Za-z_-]{11}", video_id):
            raise ValueError("URL youtu.be tidak memuat ID video yang valid.")
    elif not VIDEO_ID_RE.search(raw):
        raise ValueError("URL YouTube tidak memuat ID video yang valid.")

    return raw
