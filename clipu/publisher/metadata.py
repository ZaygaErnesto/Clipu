"""
YouTube Shorts metadata builder & eligibility validator.
"""
import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

SHORTS_MAX_DURATION = 180.0
TITLE_MAX_LEN = 100
DEFAULT_HASHTAGS = "#Shorts"


def validate_shorts(mode: str, duration: float) -> Dict[str, Any]:
    """Check whether a rendered clip meets YouTube Shorts requirements."""
    warnings: List[str] = []
    is_vertical = (mode or "blur").lower() != "original"
    dur = float(duration or 0.0)
    duration_ok = 0.0 < dur <= SHORTS_MAX_DURATION

    if not is_vertical:
        warnings.append("Mode framing 'original' (16:9) tidak akan terdeteksi sebagai YouTube Shorts (butuh 9:16).")
    if dur <= 0:
        warnings.append("Durasi klip tidak valid.")
    elif dur > SHORTS_MAX_DURATION:
        warnings.append(f"Durasi {dur:.0f} detik melebihi batas YouTube Shorts (maksimal 180 detik).")

    return {
        "eligible": is_vertical and duration_ok,
        "is_vertical": is_vertical,
        "duration_ok": duration_ok,
        "warnings": warnings,
    }


def _clean_tags(raw_tags: List[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for raw in raw_tags:
        tag = re.sub(r"^#+", "", (raw or "").strip())
        if not tag or len(tag) > 40:
            continue
        key = tag.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(tag)
        if len(out) >= 15:
            break
    return out


def _truncate_title(text: str, suffix: str = " #Shorts") -> str:
    clean = " ".join((text or "").split()).strip()
    if not clean:
        clean = "Clip Highlight"
    if "#shorts" in clean.lower():
        suffix = ""
    max_body = TITLE_MAX_LEN - len(suffix)
    if len(clean) > max_body:
        clean = clean[: max(1, max_body - 1)].rstrip(" -|,:;") + "…"
    return f"{clean}{suffix}"[:TITLE_MAX_LEN]


def _format_source_link(source_url: str, start_time: float) -> str:
    url = (source_url or "").strip()
    if not url:
        return ""
    sec = max(0, int(start_time or 0))
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}t={sec}s" if sec > 0 else url


def _ai_polish_metadata(
    source_title: str,
    transcript_excerpt: str,
    hashtags: str,
) -> Optional[Dict[str, Any]]:
    """Optional Gemini API copywriting when GEMINI_API_KEY is configured."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    model = os.environ.get("CLIPU_GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    prompt = (
        "Buat metadata YouTube Shorts bahasa Indonesia yang menarik dan ringkas dalam format JSON murni "
        "dengan key: title (maks 88 karakter, tanpa #Shorts), description (1-2 kalimat singkat), "
        "tags (array 5-8 kata kunci relevan tanpa #).\n"
        f"Judul video asli: {source_title}\n"
        f"Cuplikan transkrip klip: {transcript_excerpt[:600]}\n"
        f"Hashtag tambahan: {hashtags}"
    )
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }).encode("utf-8")
    req = urllib.request.Request(endpoint, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        if isinstance(parsed, dict) and parsed.get("title"):
            return parsed
    except (urllib.error.URLError, KeyError, ValueError, OSError):
        return None
    return None


def build_metadata(
    source_title: str,
    source_url: str = "",
    start_time: float = 0.0,
    rank: int = 1,
    transcript_excerpt: str = "",
    hashtags: str = DEFAULT_HASHTAGS,
    include_source_credit: bool = True,
    use_ai: bool = False,
) -> Dict[str, Any]:
    """Generate ready-to-upload YouTube Shorts title, description, and tags."""
    clean_source = " ".join((source_title or "").split()).strip() or "Highlight Clip"
    clean_excerpt = " ".join((transcript_excerpt or "").split()).strip()

    hash_tokens = [t for t in re.split(r"\s+", (hashtags or "").strip()) if t]
    if not any(t.lower() == "#shorts" for t in hash_tokens):
        hash_tokens.insert(0, "#Shorts")
    hashtag_line = " ".join(t if t.startswith("#") else f"#{t}" for t in hash_tokens)

    ai_result = _ai_polish_metadata(clean_source, clean_excerpt, hashtag_line) if use_ai else None

    if ai_result:
        title = _truncate_title(str(ai_result.get("title", clean_source)))
        summary = " ".join(str(ai_result.get("description", "")).split()).strip()
        ai_tags = ai_result.get("tags") if isinstance(ai_result.get("tags"), list) else []
        tags = _clean_tags(["Shorts", *[str(t) for t in ai_tags], *hash_tokens])
    else:
        hook = clean_excerpt[:65].rstrip(" ,.;:-") if clean_excerpt else ""
        base_title = f"{hook} — {clean_source}" if hook and len(hook) >= 12 else f"{clean_source} (Part #{rank})"
        title = _truncate_title(base_title)
        summary = clean_excerpt[:240] if clean_excerpt else f"Highlight dari {clean_source}."
        words = [w for w in re.findall(r"[A-Za-z0-9]{4,}", clean_source)][:6]
        tags = _clean_tags(["Shorts", "YouTubeShorts", *words, *hash_tokens])

    desc_parts = [summary]
    if include_source_credit and source_url:
        link = _format_source_link(source_url, start_time)
        desc_parts.append(f"Sumber: {link}")
    desc_parts.append(hashtag_line)
    description = "\n\n".join(p for p in desc_parts if p)

    return {
        "title": title,
        "description": description,
        "tags": tags,
        "ai_generated": bool(ai_result),
    }
