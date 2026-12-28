"""
ClipU Transcribe: optional word-level timestamps using faster-whisper.

Used to build karaoke subtitles that light up word by word. The import is
guarded so the app keeps working when faster-whisper is not installed; callers
fall back to YouTube cue subtitles in that case.

Model size is configurable through ``CLIPU_WHISPER_MODEL`` (default: ``small``),
language through ``CLIPU_WHISPER_LANGUAGE`` (default: auto-detect unless passed
by caller), and device through ``CLIPU_WHISPER_DEVICE`` (default: ``auto``).
"""
import ctypes
import gc
import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import TEMP_DIR
from .errors import JobCancelled

DEFAULT_MODEL = os.environ.get("CLIPU_WHISPER_MODEL", "small")
DEFAULT_LANGUAGE = os.environ.get("CLIPU_WHISPER_LANGUAGE") or None

# Bump when decoding quality settings change so older lower-accuracy caches are bypassed.
CACHE_VERSION = "v2"

# Word-level results are expensive, so they persist on disk keyed by
# (cache_version, video range, model, language). Default TTL: 30 days.
WORDS_DIR = TEMP_DIR / "cache" / "words"
WORDS_TTL = float(os.environ.get("CLIPU_WHISPER_CACHE_TTL", str(30 * 24 * 3600)))

_models: Dict[Tuple[str, str], Any] = {}
_model_lock = threading.Lock()
_active_jobs = 0
_nvidia_dirs_registered = False
_dll_handles: List[Any] = []


def is_available() -> bool:
    """True when faster-whisper can be imported."""
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def _register_nvidia_dll_dirs() -> None:
    """Expose pip-installed ``nvidia/*/bin`` directories on Windows."""
    global _nvidia_dirs_registered
    if _nvidia_dirs_registered or sys.platform != "win32":
        return
    _nvidia_dirs_registered = True

    seen = set()
    for entry in sys.path:
        if not entry:
            continue
        nvidia_root = Path(entry) / "nvidia"
        if not nvidia_root.is_dir():
            continue
        for bin_dir in nvidia_root.glob("*/bin"):
            if not bin_dir.is_dir():
                continue
            resolved = str(bin_dir.resolve())
            if resolved in seen:
                continue
            seen.add(resolved)
            try:
                _dll_handles.append(os.add_dll_directory(resolved))
            except OSError:
                pass
            current_path = os.environ.get("PATH", "")
            if resolved not in current_path:
                os.environ["PATH"] = resolved + os.pathsep + current_path


def _check_cuda() -> Tuple[bool, bool]:
    """Return ``(cuda_detected, cuda_ready)`` safely without raising."""
    _register_nvidia_dll_dirs()
    try:
        import ctranslate2
        detected = int(ctranslate2.get_cuda_device_count()) > 0
    except Exception:
        return False, False

    if not detected:
        return False, False

    lib_name = "cublas64_12.dll" if sys.platform == "win32" else "libcublas.so.12"
    loader = ctypes.WinDLL if sys.platform == "win32" else ctypes.CDLL
    try:
        loader(lib_name)
        return True, True
    except OSError:
        return True, False


def _resolve_device_and_compute(preferred_device: Optional[str] = None) -> Tuple[str, str, bool, bool]:
    detected, ready = _check_cuda()
    raw_pref = (preferred_device or "").strip().lower()
    requested = raw_pref or os.environ.get("CLIPU_WHISPER_DEVICE", "auto").strip().lower() or "auto"
    if requested == "cpu":
        device = "cpu"
    elif requested in ("auto", "cuda"):
        device = "cuda" if ready else "cpu"
    else:
        device = requested if (not requested.startswith("cuda") or ready) else "cpu"
    # ``int8_float16`` fits 4GB VRAM GPUs (e.g. RTX 3050) even with large-v3-turbo.
    default_compute = "int8_float16" if device.startswith("cuda") else "int8"
    compute_type = os.environ.get("CLIPU_WHISPER_COMPUTE_TYPE", default_compute).strip() or default_compute
    return device, compute_type, detected, ready


def loaded_models() -> List[str]:
    with _model_lock:
        return [f"{size}:{dev}" for (size, dev) in _models.keys()]


def unload_models(cuda_only: bool = False) -> int:
    """Release cached Whisper models (and free GPU VRAM) when no job is using them."""
    removed = 0
    with _model_lock:
        if _active_jobs > 0:
            return 0
        keys = [k for k in list(_models.keys()) if (not cuda_only or k[1].startswith("cuda"))]
        for k in keys:
            _models.pop(k, None)
            removed += 1
    if removed > 0:
        gc.collect()
    return removed


def runtime_info() -> Dict[str, Any]:
    """Report Whisper availability and active acceleration backend."""
    device, compute_type, detected, ready = _resolve_device_and_compute()
    return {
        "available": is_available(),
        "cuda_detected": detected,
        "cuda_ready": ready,
        "device": device,
        "compute_type": compute_type,
        "default_model": DEFAULT_MODEL,
        "loaded_models": loaded_models(),
    }


def build_initial_prompt(language: Optional[str], title: Optional[str] = None) -> Optional[str]:
    """Build a concise prompt to guide Whisper spelling, slang, and proper nouns."""
    clean_title = " ".join((title or "").split()).strip()
    if language == "id":
        base = (
            "Transkrip percakapan bahasa Indonesia sehari-hari yang natural "
            "(seperti gue, lo, nggak, banget, udah) beserta istilah bahasa Inggris jika ada."
        )
        return f"{base} Judul video: {clean_title}." if clean_title else base
    if clean_title:
        return f"Video title: {clean_title}." if language == "en" else f"Judul video: {clean_title}."
    return None


def _get_model(size: str, preferred_device: Optional[str] = None):
    from faster_whisper import WhisperModel

    device, compute_type, _detected, _ready = _resolve_device_and_compute(preferred_device)
    key = (size, device)
    with _model_lock:
        if key not in _models:
            # Keep at most one model loaded to avoid exhausting 4GB GPU VRAM.
            _models.clear()
            if device.startswith("cuda"):
                try:
                    _models[key] = WhisperModel(size, device=device, compute_type=compute_type)
                    return _models[key]
                except Exception:
                    # Gracefully fall back to CPU if CUDA libs or VRAM fail at load time.
                    key = (size, "cpu")
            _models[key] = WhisperModel(size, device="cpu", compute_type="int8")
        return _models[key]


def _fingerprint(media_path: str) -> str:
    """Stable identity for a media file: path + size + mtime."""
    try:
        stat = Path(media_path).stat()
        raw = f"{Path(media_path).resolve()}|{stat.st_size}|{int(stat.st_mtime)}"
    except OSError:
        raw = str(media_path)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def cache_path(cache_key: str, model: str, language: Optional[str]) -> Path:
    """Cache file for one (version, range, model, language) combination."""
    raw = f"{CACHE_VERSION}|{cache_key}|{model}|{language or 'auto'}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]
    return WORDS_DIR / f"{digest}.json"


def _read_cache(path: Path) -> Optional[List[Dict[str, Any]]]:
    try:
        if not path.exists() or (time.time() - path.stat().st_mtime) >= WORDS_TTL:
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        words = payload.get("words") if isinstance(payload, dict) else None
        if isinstance(words, list):
            return words
    except (OSError, ValueError):
        return None
    return None


def _write_cache(path: Path, key: str, model: str, language: Optional[str],
                 words: List[Dict[str, Any]]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"version": CACHE_VERSION, "key": key, "model": model, "language": language, "words": words},
                       ensure_ascii=False),
            encoding="utf-8",
        )
    except (OSError, TypeError):
        pass


def transcribe_words(
    media_path: str,
    model_size: Optional[str] = None,
    language: Optional[str] = None,
    cache_key: Optional[str] = None,
    initial_prompt: Optional[str] = None,
    beam_size: int = 5,
    device: Optional[str] = None,
    cancel_event: Optional[object] = None,
) -> List[Dict[str, Any]]:
    """
    Transcribe ``media_path`` and return word units relative to its start:

        [{'start': 0.12, 'end': 0.48, 'text': 'halo'}, ...]

    Results are cached on disk for ``WORDS_TTL`` seconds. Pass ``cache_key``
    (for example ``"<video id>:136.04:155.88"``) so a different clip range never
    reuses another range's words; without it the media file fingerprint is used.

    Returns an empty list when faster-whisper is missing or transcription
    fails, so the caller can fall back to another subtitle source.
    """
    global _active_jobs
    if not media_path or not Path(media_path).exists():
        return []

    model = model_size or DEFAULT_MODEL
    lang = language if language is not None else DEFAULT_LANGUAGE
    key = cache_key or _fingerprint(media_path)
    cache = cache_path(key, model, lang)

    cached = _read_cache(cache)
    if cached is not None:
        return cached

    if cancel_event is not None and getattr(cancel_event, "is_set", lambda: False)():
        raise JobCancelled("transkripsi dibatalkan")

    with _model_lock:
        _active_jobs += 1
    try:
        instance = _get_model(model, preferred_device=device)
        if cancel_event is not None and getattr(cancel_event, "is_set", lambda: False)():
            raise JobCancelled("transkripsi dibatalkan")
        kwargs: Dict[str, Any] = {
            "language": lang,
            "word_timestamps": True,
            "vad_filter": True,
            "vad_parameters": {"min_silence_duration_ms": 350, "speech_pad_ms": 250},
            "beam_size": max(1, int(beam_size)),
            "condition_on_previous_text": True,
        }
        if initial_prompt:
            kwargs["initial_prompt"] = initial_prompt
        segments, _info = instance.transcribe(media_path, **kwargs)
        words: List[Dict[str, Any]] = []
        for seg in segments:
            if cancel_event is not None and getattr(cancel_event, "is_set", lambda: False)():
                raise JobCancelled("transkripsi dibatalkan")
            for word in (seg.words or []):
                text = (word.word or "").strip()
                if not text:
                    continue
                words.append({
                    "start": float(word.start),
                    "end": float(word.end),
                    "text": text,
                })
        if words:
            _write_cache(cache, key, model, lang, words)
        return words
    except JobCancelled:
        raise
    except Exception:
        return []
    finally:
        with _model_lock:
            _active_jobs = max(0, _active_jobs - 1)
