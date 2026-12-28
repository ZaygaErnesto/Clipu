"""
ClipU Engine: UI-agnostic, importable core used by the CLI, the Streamlit app and
the FastAPI backend. Keeps all heavy lifting (extraction, analysis, rendering)
in one place so every front-end shares identical behaviour.
"""
import hashlib
import os
import re
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import DEFAULT_CLIP_DURATION, DEFAULT_TARGET_CLIPS, DEFAULT_X264_PRESET, OUTPUT_DIR, TEMP_DIR
from .extractor import VideoExtractor, is_cache_path
from .analyzer import HeatmapAnalyzer
from .aligner import BoundaryAligner
from .processor import VideoProcessor
from .urls import validate_youtube_url
from .errors import JobCancelled
from . import subtitles as subs
from . import transcribe
from . import vision

# Progress callback: (stage: str, percent: float 0-100)
ProgressCallback = Callable[[str, float], None]

RESOLUTIONS: Dict[str, Tuple[int, int]] = {
    "1080x1920": (1080, 1920),
    "720x1280": (720, 1280),
}

# ``download="auto"`` fetches the whole video once (cheaper for bulk renders)
# when the source is at most this long; longer videos fall back to segments.
FULL_DOWNLOAD_MAX_SECONDS = float(os.environ.get("CLIPU_FULL_DOWNLOAD_MAX_SECONDS", "1200"))

# Short, low-res renders used by the Studio "preview result" button.
PREVIEW_SECONDS = float(os.environ.get("CLIPU_PREVIEW_SECONDS", "6"))
PREVIEW_TTL = 30 * 60


def preview_window(start_time: float, end_time: float, seconds: Optional[float] = None) -> Tuple[float, float]:
    """Pick a short window near the middle of a clip for a fast preview render."""
    span = max(end_time - start_time, 0.5)
    length = max(0.5, min(seconds or PREVIEW_SECONDS, span))
    slack = max(span - length, 0.0)
    first = start_time + slack / 2.0
    return round(first, 2), round(first + length, 2)


def purge_previews(max_age: float = PREVIEW_TTL) -> None:
    """Delete preview renders older than ``max_age`` seconds (best effort)."""
    cutoff = time.time() - max_age
    for p in OUTPUT_DIR.glob("preview_*.mp4"):
        try:
            if p.stat().st_mtime < cutoff:
                p.unlink()
        except OSError:
            pass


_FILENAME_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(name: str, max_len: int = 40) -> str:
    """Collapse any title into an ASCII token safe for paths, FFmpeg and query strings."""
    cleaned = _FILENAME_SAFE.sub("_", (name or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("._-")
    return cleaned[:max_len].strip("._-") or "clip"


def _emit(cb: Optional[ProgressCallback], stage: str, percent: float) -> None:
    if cb:
        try:
            cb(stage, float(percent))
        except Exception:
            pass


def _check_cancel(cancel_event: Optional[object]) -> None:
    if cancel_event is not None and getattr(cancel_event, "is_set", lambda: False)():
        raise JobCancelled("render dibatalkan")


def analyze(
    url: str,
    clips: Optional[int] = None,
    duration: float = DEFAULT_CLIP_DURATION,
    align: bool = True,
    on_progress: Optional[ProgressCallback] = None,
) -> Dict[str, Any]:
    """
    Analyze a YouTube video and return metadata, the raw heatmap curve and
    ranked candidate clip windows. Never raises for a missing heatmap; instead
    the result reports ``has_heatmap: False`` and candidates come from fallback.
    """
    _emit(on_progress, "metadata", 5)
    url = validate_youtube_url(url)
    extractor = VideoExtractor(url)
    info = extractor.fetch_metadata()

    video_duration = float(info.get("duration") or 0.0)
    if video_duration <= 0:
        raise ValueError("Could not determine video duration (video may be unavailable or private).")

    _emit(on_progress, "heatmap", 35)
    heatmap = extractor.get_heatmap_data()

    _emit(on_progress, "peaks", 55)
    analyzer = HeatmapAnalyzer(
        heatmap_data=heatmap,
        video_duration=video_duration,
        target_clip_duration=duration,
    )
    candidates = analyzer.find_best_clips(top_k=(None if not clips or clips <= 0 else clips))

    transcripts: List[Dict[str, Any]] = []
    sentence_marks: List[float] = []
    if align:
        _emit(on_progress, "transcript", 75)
        try:
            transcripts = extractor.fetch_transcripts()
        except Exception:
            transcripts = []

        if transcripts:
            marks = set()
            for cue in transcripts:
                marks.add(round(cue["start"], 1))
                marks.add(round(cue["start"] + cue.get("duration", 0.0), 1))
            sentence_marks = sorted(marks)
            aligner = BoundaryAligner(transcripts)
            raw_windows = {id(c): (c["start_time"], c["end_time"]) for c in candidates}
            for c in candidates:
                res = aligner.align_window(c["start_time"], c["end_time"], video_duration)
                if res["aligned"]:
                    c["start_time"] = res["start_time"]
                    c["end_time"] = res["end_time"]
                    c["duration"] = round(res["end_time"] - res["start_time"], 2)
                    c["is_aligned"] = True
                else:
                    c["is_aligned"] = False

            # Snapping can, in rare cases, make a later clip overlap an earlier
            # one. Revert the later clip to its raw window when that happens.
            ordered = sorted(candidates, key=lambda c: c["start_time"])
            for prev, cur in zip(ordered, ordered[1:]):
                if cur["start_time"] < prev["end_time"]:
                    rs, re_ = raw_windows[id(cur)]
                    cur["start_time"], cur["end_time"] = rs, re_
                    cur["duration"] = round(re_ - rs, 2)
                    cur["is_aligned"] = False
        else:
            for c in candidates:
                c["is_aligned"] = False

    _emit(on_progress, "done", 100)

    return {
        "id": info.get("id"),
        "title": info.get("title"),
        "uploader": info.get("uploader"),
        "duration": video_duration,
        "thumbnail": info.get("thumbnail"),
        "view_count": info.get("view_count"),
        "has_heatmap": len(heatmap) > 0,
        "heatmap_points": len(heatmap),
        "heatmap": heatmap,
        "has_transcript": len(transcripts) > 0,
        "sentence_marks": sentence_marks,
        "clips": candidates,
    }


def extract_subtitles(
    url: str,
    start_time: float,
    end_time: float,
    title: str = "",
    word_level: bool = True,
    whisper_model: Optional[str] = None,
    whisper_device: str = "auto",
    language: Optional[str] = "id",
    download: str = "auto",
    free_vram: bool = True,
    cancel_event: Optional[object] = None,
) -> Dict[str, Any]:
    """
    Extract editable subtitle cues for a clip window (relative to clip start).
    Tries Whisper word-level transcription first when ``word_level`` is True,
    falling back to YouTube captions if unavailable or empty.
    """
    _check_cancel(cancel_event)
    url = validate_youtube_url(url)
    download = download if download in ("auto", "segment", "full") else "auto"
    lang = None if not language or language == "auto" else language
    model = whisper_model or transcribe.DEFAULT_MODEL
    clean_title = sanitize_filename(title or "clip", max_len=35)
    temp_name = f"temp_{clean_title}_sub_{int(start_time)}.mp4"

    extractor = VideoExtractor(url)
    processor = VideoProcessor()
    audio_tmp: Optional[str] = None
    cues: List[Dict[str, Any]] = []
    source = "none"

    try:
        if word_level:
            cached_source = extractor.has_cached_source() if download != "segment" else None
            if cached_source:
                media = cached_source
                source_mode = True
            else:
                media = extractor.download_segment(
                    start_time, end_time, temp_name, cancel_event=cancel_event
                )
                source_mode = False

            words_media = media
            if source_mode:
                audio_tmp = str(TEMP_DIR / f"wl_{uuid.uuid4().hex[:8]}.m4a")
                words_media = processor.extract_audio(
                    media, start_time, end_time, audio_tmp, cancel_event=cancel_event
                )

            words = transcribe.transcribe_words(
                words_media,
                model_size=model,
                language=lang,
                cache_key=f"{extractor.get_video_id() or 'video'}:{start_time:.2f}:{end_time:.2f}",
                initial_prompt=transcribe.build_initial_prompt(lang, title),
                device=whisper_device,
                cancel_event=cancel_event,
            )
            if words:
                cues = subs.group_units_to_cues(words)
                source = "whisper"

        if not cues:
            yt_cues = extractor.fetch_transcripts(preferred_lang=lang)
            if yt_cues:
                cues = subs.slice_units(yt_cues, start_time, end_time, offset=start_time)
                if cues:
                    source = "youtube"
    finally:
        if audio_tmp and os.path.exists(audio_tmp):
            try:
                os.remove(audio_tmp)
            except OSError:
                pass
        if free_vram and word_level:
            transcribe.unload_models(cuda_only=True)

    active_dev = "cpu" if whisper_device == "cpu" else transcribe.runtime_info()["device"]
    return {
        "source": source,
        "language": lang or "auto",
        "model": model,
        "device": active_dev,
        "cues": cues,
    }


def render_clip(
    url: str,
    start_time: float,
    end_time: float,
    mode: str = "blur",
    resolution: str = "1080x1920",
    title: str = "clip",
    rank: int = 1,
    crf: int = 22,
    preset: str = DEFAULT_X264_PRESET,
    crop_x: Optional[float] = None,
    subtitles: bool = False,
    subtitle_style: str = "karaoke",
    smart_crop: bool = False,
    word_level: bool = False,
    download: str = "auto",
    subtitle_position: float = 0.10,
    subtitle_align: str = "center",
    subtitle_scale: float = 1.0,
    subtitle_language: Optional[str] = None,
    whisper_model: Optional[str] = None,
    whisper_device: str = "auto",
    custom_subtitles: Optional[List[Dict[str, Any]]] = None,
    preview: bool = False,
    prefer_full: bool = False,
    free_vram: bool = True,
    on_progress: Optional[ProgressCallback] = None,
    cancel_event: Optional[object] = None,
) -> Dict[str, Any]:
    """
    Render one clip window to the requested format.
    Returns {'path': ..., 'filename': ..., 'url': '/api/clips/<filename>', 'rank': rank}.

    :param crop_x: Horizontal crop focus. ``None`` = center (0.5). Ignored unless
                   ``mode == "crop"``.
    :param subtitles: Burn transcript subtitles (ASS) onto the clip.
    :param subtitle_style: ``karaoke``, ``clean``, ``bold``, or ``box``
                          (see ``clipu.subtitles.STYLE_PRESETS``).
    :param smart_crop: In crop mode, detect the speaker and pick ``crop_x``
                       automatically (overrides an explicit ``crop_x``).
    :param word_level: Build subtitles from faster-whisper word timestamps
                       (falls back to YouTube cues when unavailable).
    :param download: ``"auto"`` reuses a cached full source or downloads the full
                     source when ``prefer_full`` is True and video duration is
                     within ``CLIPU_FULL_DOWNLOAD_MAX_SECONDS``; ``"segment"``
                     always fetches just the window; ``"full"`` forces the whole video.
    :param subtitle_position: Vertical subtitle anchor, fraction of the height
                              measured from the bottom (0.10 = near the bottom,
                              0.5 = middle).
    :param preview: Render a short, low-res window for the Studio preview button
                    instead of the full clip.
    :param prefer_full: Hint for ``download="auto"`` (set True for bulk renders).
    """
    _check_cancel(cancel_event)

    if preview:
        start_time, end_time = preview_window(start_time, end_time)
        resolution = "720x1280"
        crf = 26
        preset = "veryfast"
        purge_previews()

    width, height = RESOLUTIONS.get(resolution, RESOLUTIONS["1080x1920"])
    url = validate_youtube_url(url)
    download = download if download in ("auto", "segment", "full") else "auto"
    clean_title = sanitize_filename(title, max_len=35)
    temp_name = f"temp_{clean_title}_{rank}_{int(start_time)}.mp4"

    extractor = VideoExtractor(url)
    processor = VideoProcessor()

    # Decide whether to reuse a cached full source, download the whole video,
    # or fetch just the requested segment.
    cached_source = extractor.has_cached_source() if download != "segment" else None
    use_source = bool(cached_source) or download == "full"
    if not use_source and download == "auto" and not preview and prefer_full:
        try:
            video_duration = float(extractor.fetch_metadata().get("duration") or 0.0)
        except Exception:
            video_duration = 0.0
        window = max(end_time - start_time, 0.0)
        use_source = 0 < video_duration <= FULL_DOWNLOAD_MAX_SECONDS and window < video_duration

    _emit(on_progress, "downloading", 5)
    source_mode = False
    media = ""
    if use_source:
        try:
            media = cached_source or extractor.fetch_source(
                progress_cb=lambda p: _emit(on_progress, "downloading", 5.0 + p * 0.4),
                cancel_event=cancel_event,
            )
            source_mode = True
        except JobCancelled:
            raise
        except Exception:
            # A failed bulk download must not fail the render; use a segment.
            source_mode = False

    if not source_mode:
        media = extractor.download_segment(
            start_time, end_time, temp_name,
            progress_cb=lambda p: _emit(on_progress, "downloading", 5.0 + p * 0.4),
            cancel_event=cancel_event,
        )

    _check_cancel(cancel_event)

    trim_start: Optional[float] = start_time if source_mode else None
    trim_duration: Optional[float] = (end_time - start_time) if source_mode else None

    # Resolve the horizontal crop focus: smart detection > explicit > center.
    cx = 0.5 if crop_x is None else min(max(float(crop_x), 0.0), 1.0)
    if smart_crop and mode == "crop":
        _check_cancel(cancel_event)
        _emit(on_progress, "smart_crop", 45)
        detected = vision.detect_crop_x(
            media,
            target_w=width,
            target_h=height,
            start=trim_start,
            end=end_time if source_mode else None,
        )
        if detected is not None:
            cx = detected

    # Build the optional ASS subtitle file (times relative to the clip start).
    # In ``original`` mode the output keeps the source dimensions, so build the
    # subtitle canvas at that size instead of the 9:16 target.
    sub_path: Optional[str] = None
    audio_tmp: Optional[str] = None
    lang = None if not subtitle_language or subtitle_language == "auto" else subtitle_language
    custom_sig = ""
    if subtitles:
        _check_cancel(cancel_event)
        _emit(on_progress, "subtitles", 52)
        units: List[Dict[str, Any]] = []
        if custom_subtitles:
            cleaned_cues = [
                {
                    "start": float(c.get("start", 0.0)),
                    "end": float(c.get("end", 0.0)),
                    "text": " ".join(str(c.get("text", "")).split()),
                }
                for c in custom_subtitles
                if str(c.get("text", "")).strip() and float(c.get("end", 0.0)) > float(c.get("start", 0.0))
            ]
            cleaned_cues.sort(key=lambda c: c["start"])
            if cleaned_cues:
                custom_sig = hashlib.sha1(repr(cleaned_cues).encode("utf-8")).hexdigest()[:8]
                if subs.STYLE_PRESETS.get(subtitle_style, {}).get("sweep"):
                    units = subs.expand_cues_to_words(cleaned_cues)
                else:
                    units = cleaned_cues
        if not units and word_level:
            # Word-level timestamps relative to the clip window. With the full
            # source we cut audio first; results are cached per (version, range, model, lang).
            words_media = media
            if source_mode:
                audio_tmp = str(TEMP_DIR / f"wl_{uuid.uuid4().hex[:8]}.m4a")
                try:
                    words_media = processor.extract_audio(
                        media, start_time, end_time, audio_tmp, cancel_event=cancel_event
                    )
                except JobCancelled:
                    raise
                except Exception:
                    words_media = ""
            if words_media:
                units = transcribe.transcribe_words(
                    words_media,
                    model_size=whisper_model,
                    language=lang,
                    cache_key=f"{extractor.get_video_id() or 'video'}:{start_time:.2f}:{end_time:.2f}",
                    initial_prompt=transcribe.build_initial_prompt(lang, title),
                    device=whisper_device,
                    cancel_event=cancel_event,
                )
        if not units:
            try:
                cues = extractor.fetch_transcripts(preferred_lang=lang)
            except Exception:
                cues = []
            units = subs.slice_units(cues, start_time, end_time, offset=start_time)
        if units:
            ass_w, ass_h = width, height
            if mode == "original":
                probed = vision.probe_size(media)
                if probed:
                    ass_w, ass_h = probed
            ass_text = subs.build_ass(
                units,
                ass_w,
                ass_h,
                style=subtitle_style,
                position=subtitle_position,
                align=subtitle_align,
                font_scale=subtitle_scale,
            )
            sub_file = TEMP_DIR / f"sub_{clean_title}_{rank}_{int(start_time)}_{uuid.uuid4().hex[:6]}.ass"
            sub_file.write_text(ass_text, encoding="utf-8")
            sub_path = str(sub_file)

    # Deterministic suffix so two different renders never share a filename.
    cx_key = "auto" if smart_crop else round(cx, 4)
    signature = "|".join(str(x) for x in (
        url, round(start_time, 2), round(end_time, 2), mode, resolution,
        cx_key, bool(subtitles), subtitle_style if subtitles else "", bool(smart_crop),
        bool(word_level), round(float(subtitle_position), 3) if subtitles else "",
        subtitle_align if subtitles else "",
        round(float(subtitle_scale), 2) if subtitles else "",
        (lang or "auto") if subtitles else "", (whisper_model or "") if (subtitles and word_level) else "",
        custom_sig,
    ))
    digest = hashlib.sha1(signature.encode("utf-8")).hexdigest()[:8]
    if preview:
        # Unique name per request so the browser never serves a cached preview.
        out_name = f"preview_{digest}_{uuid.uuid4().hex[:8]}.mp4"
    else:
        out_name = f"{clean_title}_clip{rank}_{int(start_time)}s_to_{int(end_time)}s_{mode}_{digest}.mp4"
    out_path = OUTPUT_DIR / out_name

    # Render to a unique temp file then atomically move into place, so a
    # concurrent render of the same window cannot corrupt the output.
    tmp_out = OUTPUT_DIR / f".render_{uuid.uuid4().hex[:8]}.mp4"
    _check_cancel(cancel_event)
    _emit(on_progress, "rendering", 60)
    try:
        processor.convert_to_vertical(
            input_video_path=media,
            output_video_path=str(tmp_out),
            mode=mode,
            width=width,
            height=height,
            crf=crf,
            preset=preset,
            crop_x=cx,
            subtitles_path=sub_path,
            start_time=trim_start,
            duration=trim_duration,
            cancel_event=cancel_event,
            normalize_audio=not preview,
            expected_duration=max(end_time - start_time, 0.1),
            on_progress=lambda p: _emit(on_progress, "rendering", 60.0 + p * 0.38),
        )
        _check_cancel(cancel_event)
        os.replace(str(tmp_out), str(out_path))
    except Exception:
        if tmp_out.exists():
            try:
                tmp_out.unlink()
            except OSError:
                pass
        raise
    finally:
        # Cached media stays on disk for the next render; only subtitle and
        # audio scratch files are always removed.
        for scratch in (sub_path, audio_tmp):
            if scratch and os.path.exists(scratch):
                try:
                    os.remove(scratch)
                except OSError:
                    pass
        if media and not is_cache_path(media) and os.path.exists(media):
            try:
                os.remove(media)
            except OSError:
                pass
        if free_vram and subtitles and word_level:
            transcribe.unload_models(cuda_only=True)

    _emit(on_progress, "done", 100)
    return {
        "path": str(out_path),
        "filename": out_name,
        "url": f"/api/clips/{out_name}",
        "rank": rank,
        "subtitle_applied": bool(sub_path),
    }


def list_clips() -> List[Dict[str, Any]]:
    """List rendered clips in the output directory (newest first)."""
    items = []
    for p in sorted(OUTPUT_DIR.glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.name.startswith("preview_"):
            continue  # previews are scratch renders, not deliverables
        items.append({
            "filename": p.name,
            "size": p.stat().st_size,
            "mtime": p.stat().st_mtime,
            "url": f"/api/clips/{p.name}",
        })
    return items
