"""
ClipU Web Studio - FastAPI backend.

Run (from project root):
    uvicorn backend.main:app --reload --port 8000

Endpoints
---------
POST /api/analyze              -> metadata + heatmap + candidate clips
POST /api/render               -> start a render job, returns {task_id}
POST /api/render-all           -> start a sequential render of all clips
GET  /api/progress/{task_id}   -> Server-Sent Events stream of job progress
GET  /api/clips                -> list rendered clips
GET  /api/clips/{filename}     -> stream a rendered clip (preview / download)
GET  /api/health               -> liveness + ffmpeg availability
"""
import asyncio
import json
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field, model_validator

# Make the project root importable when run via `uvicorn backend.main:app`
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from clipu import engine, transcribe  # noqa: E402
from clipu.config import OUTPUT_DIR, get_ffmpeg_path  # noqa: E402
from clipu.errors import JobCancelled  # noqa: E402
from clipu.extractor import CACHE_ROOT  # noqa: E402
from clipu.publisher import metadata as pub_meta  # noqa: E402
from clipu.publisher import youtube_auth, youtube_upload  # noqa: E402
from clipu.publisher.queue_store import PublishQueueStore, UPLOAD_QUOTA_COST  # noqa: E402
from backend.task_manager import TaskManager  # noqa: E402

app = FastAPI(title="ClipU Web Studio API", version="2.0.0")
manager = TaskManager()
publish_queue = PublishQueueStore()
# Bound concurrent render jobs so parallel requests cannot spawn unlimited
# yt-dlp/FFmpeg processes. Override with CLIPU_RENDER_CONCURRENCY.
render_sem = asyncio.Semaphore(int(os.environ.get("CLIPU_RENDER_CONCURRENCY", "2")))
upload_sem = asyncio.Semaphore(1)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173", "http://127.0.0.1:5173",
        "http://localhost:4173", "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------------------------------- #
# Schemas
# --------------------------------------------------------------------------- #
class AnalyzeRequest(BaseModel):
    url: str
    clips: Optional[int] = Field(default=None, ge=0)
    duration: float = Field(default=45, ge=10, le=180)
    align: bool = True


class ClipConfig(BaseModel):
    start_time: float = Field(ge=0.0)
    end_time: float = Field(gt=0.0)
    rank: int = 1

    @model_validator(mode="after")
    def validate_range(self) -> "ClipConfig":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be greater than start_time")
        return self


class SubtitleCue(BaseModel):
    start: float = Field(ge=0.0)
    end: float = Field(gt=0.0)
    text: str

    @model_validator(mode="after")
    def validate_cue_range(self) -> "SubtitleCue":
        if self.end <= self.start:
            raise ValueError("cue end must be greater than start")
        return self


class ExtractSubtitlesRequest(BaseModel):
    url: str
    clip: ClipConfig
    title: str = ""
    word_level: bool = True
    whisper_model: Optional[str] = "small"
    whisper_device: str = "auto"
    subtitle_language: Optional[str] = "id"
    download: str = "auto"


class RenderRequest(BaseModel):
    url: str
    clip: ClipConfig
    mode: str = "blur"            # blur | crop | split | original
    resolution: str = "1080x1920"  # 1080x1920 | 720x1280
    title: str = "clip"
    crop_x: Optional[float] = None  # None = auto (center, or detect if smart_crop)
    subtitles: bool = False
    subtitle_style: str = "karaoke"  # karaoke | clean | bold | box
    smart_crop: bool = False
    word_level: bool = False          # faster-whisper word timestamps
    download: str = "auto"            # auto | segment | full
    subtitle_position: float = 0.10   # fraction of height from the bottom
    subtitle_align: str = "center"    # left | center | right
    subtitle_scale: float = Field(default=1.0, ge=0.6, le=1.6)
    subtitle_language: Optional[str] = "id"
    whisper_model: Optional[str] = "small"
    whisper_device: str = "auto"      # auto (GPU if ready) | cpu
    custom_subtitles: Optional[List[SubtitleCue]] = None
    auto_prepare: bool = False
    auto_upload: bool = False
    publish_privacy: str = "private"  # private | unlisted | public
    publish_hashtags: str = "#Shorts"
    publish_credit: bool = True
    publish_use_ai: bool = False


class PreviewRequest(RenderRequest):
    pass


class RenderAllRequest(BaseModel):
    url: str
    clips: List[ClipConfig]
    mode: str = "blur"
    resolution: str = "1080x1920"
    title: str = "clip"
    crop_x: Optional[float] = None
    subtitles: bool = False
    subtitle_style: str = "karaoke"
    smart_crop: bool = False
    word_level: bool = False
    download: str = "auto"            # auto | segment | full
    subtitle_position: float = 0.10   # fraction of height from the bottom
    subtitle_align: str = "center"
    subtitle_scale: float = Field(default=1.0, ge=0.6, le=1.6)
    subtitle_language: Optional[str] = "id"
    whisper_model: Optional[str] = "small"
    whisper_device: str = "auto"
    custom_subtitles_by_rank: Optional[Dict[int, List[SubtitleCue]]] = None
    auto_prepare: bool = False
    auto_upload: bool = False
    publish_privacy: str = "private"
    publish_hashtags: str = "#Shorts"
    publish_credit: bool = True
    publish_use_ai: bool = False


class PreparePublishRequest(BaseModel):
    filename: str
    source_url: str = ""
    source_title: str = ""
    start_time: float = 0.0
    duration: float = 0.0
    rank: int = 1
    mode: str = "blur"
    transcript_excerpt: str = ""
    privacy_status: str = "private"
    hashtags: str = "#Shorts"
    include_source_credit: bool = True
    use_ai: bool = False
    publish_at: Optional[str] = None


class UpdatePublishItemRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    tags: Optional[List[str]] = None
    privacy_status: Optional[str] = None
    publish_at: Optional[str] = None
    category_id: Optional[str] = None
    status: Optional[str] = None


class UploadQueueRequest(BaseModel):
    item_ids: List[str] = Field(default_factory=list)
    schedule_interval_hours: float = Field(default=0.0, ge=0.0, le=168.0)


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #
@app.get("/api/health")
def health() -> Dict[str, Any]:
    try:
        ffmpeg = get_ffmpeg_path()
        ffmpeg_ok = True
    except Exception as exc:  # noqa: BLE001
        ffmpeg, ffmpeg_ok = str(exc), False
    return {
        "status": "ok",
        "ffmpeg_ok": ffmpeg_ok,
        "ffmpeg": ffmpeg,
        "output_dir": str(OUTPUT_DIR),
        "whisper": transcribe.runtime_info(),
    }


def _dir_stats(directory: Path) -> tuple[int, int]:
    if not directory.exists():
        return 0, 0
    total_bytes = 0
    file_count = 0
    for p in directory.rglob("*"):
        try:
            if p.is_file():
                total_bytes += p.stat().st_size
                file_count += 1
        except OSError:
            continue
    return total_bytes, file_count


@app.get("/api/storage")
def storage() -> Dict[str, int]:
    cache_bytes, cache_files = _dir_stats(CACHE_ROOT)
    output_bytes, output_files = _dir_stats(OUTPUT_DIR)
    return {
        "cache_bytes": cache_bytes,
        "cache_files": cache_files,
        "output_bytes": output_bytes,
        "output_files": output_files,
    }


@app.post("/api/cache/clear")
def clear_cache() -> Dict[str, Any]:
    freed = 0
    deleted = 0
    if CACHE_ROOT.exists():
        for p in list(CACHE_ROOT.rglob("*")):
            try:
                if p.is_file():
                    size = p.stat().st_size
                    p.unlink()
                    freed += size
                    deleted += 1
            except OSError:
                continue
    return {
        "freed_bytes": freed,
        "deleted_files": deleted,
        "storage": storage(),
    }


@app.post("/api/subtitles/extract")
async def extract_subtitles(req: ExtractSubtitlesRequest) -> Dict[str, Any]:
    """Extract editable subtitle cues for a clip window (Whisper or YouTube)."""
    loop = asyncio.get_event_loop()
    try:
        result = await loop.run_in_executor(
            None,
            lambda: engine.extract_subtitles(
                req.url,
                req.clip.start_time,
                req.clip.end_time,
                title=req.title,
                word_level=req.word_level,
                whisper_model=req.whisper_model,
                whisper_device=req.whisper_device,
                language=req.subtitle_language,
                download=req.download,
            ),
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"{type(exc).__name__}: {exc}")
    return result


@app.post("/api/analyze")
async def analyze(req: AnalyzeRequest) -> Dict[str, Any]:
    """Run the analysis pipeline off the event loop and return the full result."""
    loop = asyncio.get_event_loop()
    try:
        result = await loop.run_in_executor(
            None,
            lambda: engine.analyze(req.url, clips=req.clips, duration=req.duration, align=req.align),
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"{type(exc).__name__}: {exc}")
    return result


def _prepare_item_for_render(
    *,
    filename: str,
    file_path: str,
    source_url: str,
    source_title: str,
    start_time: float,
    duration: float,
    rank: int,
    mode: str,
    privacy_status: str = "private",
    hashtags: str = "#Shorts",
    include_source_credit: bool = True,
    use_ai: bool = False,
    transcript_excerpt: str = "",
    publish_at: Optional[str] = None,
) -> Dict[str, Any]:
    check = pub_meta.validate_shorts(mode, duration)
    meta = pub_meta.build_metadata(
        source_title=source_title,
        source_url=source_url,
        start_time=start_time,
        rank=rank,
        transcript_excerpt=transcript_excerpt,
        hashtags=hashtags,
        include_source_credit=include_source_credit,
        use_ai=use_ai,
    )
    return publish_queue.create_item(
        filename=filename,
        file_path=file_path,
        title=meta["title"],
        description=meta["description"],
        tags=meta["tags"],
        source_url=source_url,
        source_title=source_title,
        rank=rank,
        mode=mode,
        duration=duration,
        shorts_eligible=check["eligible"],
        shorts_warnings=check["warnings"],
        privacy_status=privacy_status,
        publish_at=publish_at,
        status="draft",
    )


def _upload_queue_item_sync(
    item_id: str,
    on_progress: Optional[Any] = None,
    cancel_event: Optional[object] = None,
) -> Dict[str, Any]:
    item = publish_queue.get_item(item_id)
    if item is None:
        raise ValueError("Item antrean tidak ditemukan.")
    publish_queue.update_item(item_id, status="uploading", error=None)
    try:
        res = youtube_upload.upload_video(
            file_path=item["file_path"],
            title=item["title"],
            description=item["description"],
            tags=item.get("tags") or [],
            privacy_status=item.get("privacy_status") or "private",
            category_id=item.get("category_id") or "22",
            publish_at=item.get("publish_at"),
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
        publish_queue.record_quota(UPLOAD_QUOTA_COST, "videos.insert")
        updated = publish_queue.update_item(
            item_id,
            status="uploaded",
            youtube_video_id=res["video_id"],
            youtube_url=res["youtube_url"],
            studio_url=res["studio_url"],
            error=None,
        )
        return updated or item
    except JobCancelled:
        publish_queue.update_item(item_id, status="draft", error="Upload dibatalkan")
        raise
    except Exception as exc:  # noqa: BLE001
        publish_queue.update_item(item_id, status="failed", error=str(exc))
        raise


@app.post("/api/render")
async def render(req: RenderRequest) -> Dict[str, str]:
    task = manager.create()
    custom_cues = [c.model_dump() for c in req.custom_subtitles] if req.custom_subtitles else None

    def _run_render_and_publish(on_progress=None, cancel_event=None) -> Dict[str, Any]:
        res = engine.render_clip(
            req.url,
            req.clip.start_time,
            req.clip.end_time,
            mode=req.mode,
            resolution=req.resolution,
            title=req.title,
            rank=req.clip.rank,
            crop_x=req.crop_x,
            subtitles=req.subtitles,
            subtitle_style=req.subtitle_style,
            smart_crop=req.smart_crop,
            word_level=req.word_level,
            download=req.download,
            subtitle_position=req.subtitle_position,
            subtitle_align=req.subtitle_align,
            subtitle_scale=req.subtitle_scale,
            subtitle_language=req.subtitle_language,
            whisper_model=req.whisper_model,
            whisper_device=req.whisper_device,
            custom_subtitles=custom_cues,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
        if req.auto_prepare or req.auto_upload:
            excerpt = " ".join(c["text"] for c in (custom_cues or [])[:4])
            item = _prepare_item_for_render(
                filename=res["filename"],
                file_path=res["path"],
                source_url=req.url,
                source_title=req.title,
                start_time=req.clip.start_time,
                duration=req.clip.end_time - req.clip.start_time,
                rank=req.clip.rank,
                mode=req.mode,
                privacy_status=req.publish_privacy,
                hashtags=req.publish_hashtags,
                include_source_credit=req.publish_credit,
                use_ai=req.publish_use_ai,
                transcript_excerpt=excerpt,
            )
            if req.auto_upload and youtube_auth.get_status().get("connected"):
                try:
                    item = _upload_queue_item_sync(item["id"], on_progress=on_progress, cancel_event=cancel_event)
                except JobCancelled:
                    raise
                except Exception:
                    item = publish_queue.get_item(item["id"]) or item
            res["publish_item"] = item
        return res

    async def _job() -> None:
        async with render_sem:
            await manager.run(_run_render_and_publish, task_id=task.id)

    asyncio.create_task(_job())
    return {"task_id": task.id}


@app.post("/api/preview")
async def preview(req: PreviewRequest) -> Dict[str, str]:
    """Render a short, low-res sample so the Studio can show the real result."""
    task = manager.create()
    custom_cues = [c.model_dump() for c in req.custom_subtitles] if req.custom_subtitles else None

    async def _job() -> None:
        async with render_sem:
            await manager.run(
                engine.render_clip,
                req.url,
                req.clip.start_time,
                req.clip.end_time,
                mode=req.mode,
                resolution="720x1280",
                title=req.title,
                rank=req.clip.rank,
                crop_x=req.crop_x,
                subtitles=req.subtitles,
                subtitle_style=req.subtitle_style,
                smart_crop=req.smart_crop,
                word_level=req.word_level,
                download=req.download,
                subtitle_position=req.subtitle_position,
                subtitle_align=req.subtitle_align,
                subtitle_scale=req.subtitle_scale,
                subtitle_language=req.subtitle_language,
                whisper_model=req.whisper_model,
                whisper_device=req.whisper_device,
                custom_subtitles=custom_cues,
                preview=True,
                task_id=task.id,
            )

    asyncio.create_task(_job())
    return {"task_id": task.id}


@app.post("/api/render-all")
async def render_all(req: RenderAllRequest) -> Dict[str, str]:
    custom_by_rank = req.custom_subtitles_by_rank or {}

    async def _job(task_id: str) -> None:
        task = manager.get(task_id)
        if task is None:
            return
        results: List[Dict[str, Any]] = []
        total = max(len(req.clips), 1)
        prefer_full = len(req.clips) > 1
        try:
            for i, clip in enumerate(req.clips):
                if task.cancel_event.is_set():
                    manager.cancel(task_id)
                    return
                base = (i / total) * 100.0
                span = 100.0 / total
                cues_raw = custom_by_rank.get(clip.rank)
                custom_cues = [c.model_dump() for c in cues_raw] if cues_raw else None

                def scoped(stage: str, percent: float, base: float = base, span: float = span) -> None:
                    manager.update(task_id, stage, min(100.0, base + percent * span / 100.0))

                try:
                    async with render_sem:
                        if task.cancel_event.is_set():
                            manager.cancel(task_id)
                            return
                        res = await asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda c=clip, s=scoped, cc=custom_cues: engine.render_clip(
                                req.url, c.start_time, c.end_time,
                                mode=req.mode, resolution=req.resolution,
                                title=req.title, rank=c.rank, crop_x=req.crop_x,
                                subtitles=req.subtitles, subtitle_style=req.subtitle_style,
                                smart_crop=req.smart_crop, word_level=req.word_level,
                                download=req.download,
                                subtitle_position=req.subtitle_position,
                                subtitle_align=req.subtitle_align,
                                subtitle_scale=req.subtitle_scale,
                                subtitle_language=req.subtitle_language,
                                whisper_model=req.whisper_model,
                                whisper_device=req.whisper_device,
                                custom_subtitles=cc,
                                prefer_full=prefer_full,
                                free_vram=False,
                                on_progress=s,
                                cancel_event=task.cancel_event,
                            ),
                        )
                    res.setdefault("rank", clip.rank)
                    if req.auto_prepare or req.auto_upload:
                        excerpt = " ".join(c["text"] for c in (custom_cues or [])[:4])
                        item = _prepare_item_for_render(
                            filename=res["filename"],
                            file_path=res["path"],
                            source_url=req.url,
                            source_title=req.title,
                            start_time=clip.start_time,
                            duration=clip.end_time - clip.start_time,
                            rank=clip.rank,
                            mode=req.mode,
                            privacy_status=req.publish_privacy,
                            hashtags=req.publish_hashtags,
                            include_source_credit=req.publish_credit,
                            use_ai=req.publish_use_ai,
                            transcript_excerpt=excerpt,
                        )
                        if req.auto_upload and youtube_auth.get_status().get("connected"):
                            try:
                                async with upload_sem:
                                    item = await asyncio.get_event_loop().run_in_executor(
                                        None,
                                        lambda iid=item["id"]: _upload_queue_item_sync(
                                            iid, cancel_event=task.cancel_event
                                        ),
                                    )
                            except JobCancelled:
                                manager.cancel(task_id)
                                return
                            except Exception:
                                item = publish_queue.get_item(item["id"]) or item
                        res["publish_item"] = item
                    results.append(res)
                    manager.update_result(task_id, {"clips": list(results)})
                except JobCancelled:
                    manager.cancel(task_id)
                    return
                except Exception as exc:  # noqa: BLE001
                    results.append({"error": f"clip #{clip.rank}: {exc}", "rank": clip.rank})
                    manager.update_result(task_id, {"clips": list(results)})
            manager.finish(task_id, {"clips": results})
        finally:
            if req.subtitles and req.word_level:
                transcribe.unload_models(cuda_only=True)

    task = manager.create()
    asyncio.create_task(_job(task.id))
    return {"task_id": task.id}


@app.post("/api/tasks/{task_id}/cancel")
def cancel_task(task_id: str) -> Dict[str, Any]:
    task = manager.cancel(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="unknown task_id")
    return task.to_dict()


@app.get("/api/progress/{task_id}")
async def progress(task_id: str) -> StreamingResponse:
    """Server-Sent Events stream of a task's progress until it finishes."""
    async def event_stream():
        for _ in range(3600):  # hard cap (~30 min at 0.5s) to avoid infinite streams
            task = manager.get(task_id)
            if task is None:
                yield f"data: {json.dumps({'status': 'error', 'error': 'unknown task_id'})}\n\n"
                return
            yield f"data: {json.dumps(task.to_dict())}\n\n"
            if task.status in ("done", "error", "cancelled"):
                return
            await asyncio.sleep(0.5)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@app.get("/api/clips")
def clips() -> Dict[str, Any]:
    return {"clips": engine.list_clips()}


@app.get("/api/clips/zip")
def clips_zip(names: List[str] = Query(default=[])) -> StreamingResponse:
    """Download rendered clips as one zip. Repeat ``names`` for each filename."""
    files: List[Path] = []
    if names:
        seen: set = set()
        for raw in names:
            safe = Path(raw).name
            if safe in seen:
                continue
            path = OUTPUT_DIR / safe
            if path.exists() and path.suffix == ".mp4":
                files.append(path)
                seen.add(safe)
    else:
        files = [
            p for p in sorted(OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not p.name.startswith("preview_")
        ]

    if not files:
        raise HTTPException(status_code=404, detail="belum ada klip untuk diunduh")

    spool = tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024)
    try:
        with zipfile.ZipFile(spool, "w", zipfile.ZIP_STORED) as zf:
            for path in files:
                zf.write(path, arcname=path.name)
        spool.seek(0)
    except Exception:
        spool.close()
        raise

    def _iter_zip():
        try:
            while True:
                chunk = spool.read(1024 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            spool.close()

    stamp = time.strftime("%Y%m%d_%H%M%S")
    return StreamingResponse(
        _iter_zip(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="clipu_{stamp}.zip"'},
    )


@app.get("/api/clips/{filename}")
def get_clip(filename: str) -> FileResponse:
    # Prevent path traversal: only allow a bare filename inside OUTPUT_DIR.
    safe = Path(filename).name
    path = OUTPUT_DIR / safe
    if not path.exists() or path.suffix != ".mp4":
        raise HTTPException(status_code=404, detail="clip not found")
    return FileResponse(str(path), media_type="video/mp4", filename=safe)


@app.delete("/api/clips/{filename}")
def delete_clip(filename: str) -> Dict[str, Any]:
    """Delete a rendered clip from the output directory."""
    safe = Path(filename).name
    path = OUTPUT_DIR / safe
    if not path.exists() or path.suffix != ".mp4":
        raise HTTPException(status_code=404, detail="clip not found")
    try:
        path.unlink()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"gagal menghapus: {exc}")
    return {"deleted": safe}


# --------------------------------------------------------------------------- #
# YouTube Shorts Automation & Publish Queue
# --------------------------------------------------------------------------- #
@app.get("/api/youtube/status")
def youtube_status() -> Dict[str, Any]:
    return {
        **youtube_auth.get_status(),
        "quota": publish_queue.quota_status(),
    }


@app.get("/api/youtube/auth-url")
def youtube_auth_url() -> Dict[str, str]:
    try:
        return youtube_auth.create_auth_url()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/youtube/callback")
def youtube_callback(code: str = Query(...), state: str = Query(default="")) -> HTMLResponse:
    frontend_url = os.environ.get("CLIPU_FRONTEND_URL", "http://localhost:5173")
    try:
        status = youtube_auth.handle_callback(code=code, state=state)
        channel = status.get("channel_title") or "Channel YouTube"
        html = f"""<!doctype html><html><body style="font-family:sans-serif;background:#0b0d0f;color:#e6e8e6;padding:32px">
        <h2>YouTube Terhubung ({channel})</h2>
        <p>Kamu bisa menutup tab ini atau kembali ke ClipU Studio.</p>
        <p><a href="{frontend_url}" style="color:#10b981">Kembali ke ClipU Studio</a></p>
        <script>setTimeout(() => {{ window.location.href = {json.dumps(frontend_url)}; }}, 1200);</script>
        </body></html>"""
        return HTMLResponse(html)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"OAuth gagal: {exc}")


@app.post("/api/youtube/disconnect")
def youtube_disconnect() -> Dict[str, Any]:
    return {
        **youtube_auth.disconnect(),
        "quota": publish_queue.quota_status(),
    }


@app.post("/api/publish/prepare")
def publish_prepare(req: PreparePublishRequest) -> Dict[str, Any]:
    safe = Path(req.filename).name
    path = OUTPUT_DIR / safe
    if not path.exists() or path.suffix != ".mp4":
        raise HTTPException(status_code=404, detail="file klip tidak ditemukan di folder output")
    existing = publish_queue.find_by_filename(safe)
    if existing is not None:
        return {"item": existing, "quota": publish_queue.quota_status()}
    item = _prepare_item_for_render(
        filename=safe,
        file_path=str(path),
        source_url=req.source_url,
        source_title=req.source_title or safe,
        start_time=req.start_time,
        duration=req.duration,
        rank=req.rank,
        mode=req.mode,
        privacy_status=req.privacy_status,
        hashtags=req.hashtags,
        include_source_credit=req.include_source_credit,
        use_ai=req.use_ai,
        transcript_excerpt=req.transcript_excerpt,
        publish_at=req.publish_at,
    )
    return {"item": item, "quota": publish_queue.quota_status()}


@app.get("/api/publish/queue")
def get_publish_queue() -> Dict[str, Any]:
    return {
        "items": publish_queue.list_items(),
        "quota": publish_queue.quota_status(),
    }


@app.patch("/api/publish/queue/{item_id}")
def patch_publish_item(item_id: str, req: UpdatePublishItemRequest) -> Dict[str, Any]:
    fields = req.model_dump(exclude_none=True)
    if "publish_at" in fields and fields["publish_at"] == "":
        fields["publish_at"] = None
    updated = publish_queue.update_item(item_id, **fields)
    if updated is None:
        raise HTTPException(status_code=404, detail="item antrean tidak ditemukan")
    return {"item": updated}


@app.delete("/api/publish/queue/{item_id}")
def delete_publish_item(item_id: str) -> Dict[str, Any]:
    if not publish_queue.delete_item(item_id):
        raise HTTPException(status_code=404, detail="item antrean tidak ditemukan")
    return {"deleted": item_id}


@app.post("/api/publish/upload/{item_id}")
async def publish_upload_one(item_id: str) -> Dict[str, str]:
    item = publish_queue.get_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="item antrean tidak ditemukan")
    task = manager.create()

    async def _job() -> None:
        async with upload_sem:
            await manager.run(_upload_queue_item_sync, item_id, task_id=task.id)

    asyncio.create_task(_job())
    return {"task_id": task.id}


@app.post("/api/publish/upload-queue")
async def publish_upload_queue(req: UploadQueueRequest) -> Dict[str, str]:
    from datetime import datetime, timedelta, timezone

    all_items = publish_queue.list_items()
    if req.item_ids:
        wanted = set(req.item_ids)
        targets = [it for it in all_items if it["id"] in wanted and it["status"] != "uploaded"]
    else:
        targets = [it for it in all_items if it["status"] in ("draft", "queued", "failed")]

    if not targets:
        raise HTTPException(status_code=400, detail="tidak ada item antrean yang siap diunggah")

    # Optional staggered scheduling (e.g. every 6 hours)
    if req.schedule_interval_hours > 0:
        base_dt = datetime.now(timezone.utc) + timedelta(hours=1)
        for idx, it in enumerate(targets):
            if not it.get("publish_at"):
                slot = base_dt + timedelta(hours=req.schedule_interval_hours * idx)
                publish_queue.update_item(
                    it["id"],
                    privacy_status="private",
                    publish_at=slot.strftime("%Y-%m-%dT%H:%M:%SZ"),
                )

    task = manager.create()

    async def _job(task_id: str) -> None:
        t = manager.get(task_id)
        if t is None:
            return
        results: List[Dict[str, Any]] = []
        total = max(len(targets), 1)
        for idx, it in enumerate(targets):
            if t.cancel_event.is_set():
                manager.cancel(task_id)
                return
            base = (idx / total) * 100.0
            span = 100.0 / total

            def scoped(stage: str, percent: float, base: float = base, span: float = span) -> None:
                manager.update(task_id, stage, min(100.0, base + percent * span / 100.0))

            try:
                async with upload_sem:
                    updated = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda iid=it["id"], s=scoped: _upload_queue_item_sync(
                            iid, on_progress=s, cancel_event=t.cancel_event
                        ),
                    )
                results.append(updated)
                manager.update_result(task_id, {"items": list(results)})
            except JobCancelled:
                manager.cancel(task_id)
                return
            except Exception as exc:  # noqa: BLE001
                failed = publish_queue.get_item(it["id"]) or {"id": it["id"], "status": "failed", "error": str(exc)}
                results.append(failed)
                manager.update_result(task_id, {"items": list(results)})
                if "quotaExceeded" in str(exc):
                    break
        manager.finish(task_id, {"items": results})

    asyncio.create_task(_job(task.id))
    return {"task_id": task.id}
