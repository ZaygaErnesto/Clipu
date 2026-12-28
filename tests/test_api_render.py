import time

from fastapi.testclient import TestClient

import backend.main as bm
from clipu import engine


def test_clip_config_rejects_invalid_range():
    client = TestClient(bm.app)
    res = client.post(
        "/api/render",
        json={
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "clip": {"start_time": 30, "end_time": 10, "rank": 1},
        },
    )
    assert res.status_code == 422


def test_render_all_attaches_rank_and_updates_partial_results(tmp_path, monkeypatch):
    monkeypatch.setattr(bm, "manager", bm.TaskManager())

    def fake_render_clip(url, start_time, end_time, rank=1, on_progress=None, **kwargs):
        if on_progress:
            on_progress("done", 100)
        return {"path": str(tmp_path / f"c{rank}.mp4"), "filename": f"c{rank}.mp4", "url": f"/api/clips/c{rank}.mp4", "rank": rank}

    monkeypatch.setattr(engine, "render_clip", fake_render_clip)

    with TestClient(bm.app) as client:
        res = client.post(
            "/api/render-all",
            json={
                "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "clips": [
                    {"start_time": 10, "end_time": 20, "rank": 1},
                    {"start_time": 30, "end_time": 40, "rank": 2},
                ],
            },
        )
        assert res.status_code == 200
        task_id = res.json()["task_id"]

        # Wait for background task to complete while the app loop stays alive.
        sse = client.get(f"/api/progress/{task_id}")
        assert sse.status_code == 200
        assert '"status": "done"' in sse.text

    task = bm.manager.get(task_id)
    assert task is not None
    assert task.status == "done"
    clips = task.result["clips"]
    assert [c["rank"] for c in clips] == [1, 2]


def test_cancel_task_endpoint_and_sse_termination(monkeypatch):
    monkeypatch.setattr(bm, "manager", bm.TaskManager())
    task = bm.manager.create()
    bm.manager.update(task.id, "rendering", 42)

    client = TestClient(bm.app)
    res = client.post(f"/api/tasks/{task.id}/cancel")
    assert res.status_code == 200
    assert res.json()["status"] == "cancelled"
    assert task.cancel_event.is_set() is True

    sse = client.get(f"/api/progress/{task.id}")
    assert sse.status_code == 200
    assert '"status": "cancelled"' in sse.text


def test_preview_uses_segment_and_skips_loudnorm_when_uncached(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "OUTPUT_DIR", tmp_path)
    calls = {"source": 0, "segment": 0, "normalize_audio": None}

    class FakeExtractor:
        def __init__(self, url):
            pass

        def has_cached_source(self):
            return None

        def fetch_source(self, **kwargs):
            calls["source"] += 1
            raise AssertionError("preview must not download full source when uncached")

        def download_segment(self, start, end, name, **kwargs):
            calls["segment"] += 1
            p = tmp_path / "seg.mp4"
            p.write_bytes(b"seg")
            return str(p)

    class FakeProcessor:
        def convert_to_vertical(self, input_video_path, output_video_path, **kwargs):
            calls["normalize_audio"] = kwargs.get("normalize_audio")
            from pathlib import Path
            Path(output_video_path).write_bytes(b"out")
            return output_video_path

    monkeypatch.setattr(engine, "VideoExtractor", FakeExtractor)
    monkeypatch.setattr(engine, "VideoProcessor", FakeProcessor)
    monkeypatch.setattr(engine, "is_cache_path", lambda p: True)

    out = engine.render_clip(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        start_time=10.0,
        end_time=40.0,
        rank=3,
        preview=True,
    )

    assert calls["source"] == 0
    assert calls["segment"] == 1
    assert calls["normalize_audio"] is False
    assert out["rank"] == 3


def test_extract_subtitles_endpoint(monkeypatch):
    def fake_extract(url, start_time, end_time, **kwargs):
        return {
            "source": "whisper",
            "language": kwargs.get("language") or "auto",
            "model": kwargs.get("whisper_model") or "small",
            "device": "cpu",
            "cues": [{"start": 0.0, "end": 2.0, "text": "halo dunia"}],
        }

    monkeypatch.setattr(engine, "extract_subtitles", fake_extract)
    client = TestClient(bm.app)
    res = client.post(
        "/api/subtitles/extract",
        json={
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "clip": {"start_time": 10, "end_time": 20, "rank": 1},
            "title": "Demo",
            "word_level": True,
            "whisper_model": "small",
            "subtitle_language": "id",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "whisper"
    assert body["cues"] == [{"start": 0.0, "end": 2.0, "text": "halo dunia"}]


def test_render_clip_uses_custom_subtitles_without_whisper_or_youtube(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(engine, "TEMP_DIR", tmp_path)
    captured = {"ass_text": ""}

    class FakeExtractor:
        def __init__(self, url):
            pass

        def get_video_id(self):
            return "dQw4w9WgXcQ"

        def has_cached_source(self):
            return None

        def download_segment(self, start, end, name, **kwargs):
            p = tmp_path / "seg.mp4"
            p.write_bytes(b"seg")
            return str(p)

        def fetch_transcripts(self, **kwargs):
            raise AssertionError("custom_subtitles must skip YouTube transcript fetch")

    class FakeProcessor:
        def convert_to_vertical(self, input_video_path, output_video_path, subtitles_path=None, **kwargs):
            from pathlib import Path
            if subtitles_path:
                captured["ass_text"] = Path(subtitles_path).read_text(encoding="utf-8")
            Path(output_video_path).write_bytes(b"out")
            return output_video_path

    def fail_transcribe(*args, **kwargs):
        raise AssertionError("custom_subtitles must skip Whisper transcription")

    monkeypatch.setattr(engine, "VideoExtractor", FakeExtractor)
    monkeypatch.setattr(engine, "VideoProcessor", FakeProcessor)
    monkeypatch.setattr(engine.transcribe, "transcribe_words", fail_transcribe)
    monkeypatch.setattr(engine, "is_cache_path", lambda p: True)

    out = engine.render_clip(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        start_time=10.0,
        end_time=20.0,
        rank=1,
        subtitles=True,
        subtitle_style="karaoke",
        word_level=True,
        custom_subtitles=[{"start": 0.0, "end": 2.0, "text": "Nastar Pandor enak"}],
    )
    assert out["subtitle_applied"] is True
    assert "Nastar" in captured["ass_text"]
    assert "Pandor" in captured["ass_text"]
    assert "\\kf" in captured["ass_text"]


def test_analyze_accepts_unlimited_clips(monkeypatch):
    seen = []

    def fake_analyze(url, clips=None, duration=45, align=True, **kwargs):
        seen.append(clips)
        return {"id": "abc", "title": "t", "duration": 60, "clips": [], "has_heatmap": False}

    monkeypatch.setattr(engine, "analyze", fake_analyze)
    client = TestClient(bm.app)

    for payload in (
        {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "clips": None, "duration": 45},
        {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "clips": 0, "duration": 45},
        {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "duration": 45},
    ):
        res = client.post("/api/analyze", json=payload)
        assert res.status_code == 200

    assert seen == [None, 0, None]


def test_storage_and_clear_cache_endpoints(tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    out_dir = tmp_path / "output"
    cache_dir.mkdir()
    out_dir.mkdir()
    (cache_dir / "seg.mp4").write_bytes(b"12345")
    (out_dir / "clip.mp4").write_bytes(b"abcdefg")

    monkeypatch.setattr(bm, "CACHE_ROOT", cache_dir)
    monkeypatch.setattr(bm, "OUTPUT_DIR", out_dir)

    client = TestClient(bm.app)
    st = client.get("/api/storage").json()
    assert st == {"cache_bytes": 5, "cache_files": 1, "output_bytes": 7, "output_files": 1}

    cleared = client.post("/api/cache/clear").json()
    assert cleared["freed_bytes"] == 5
    assert cleared["deleted_files"] == 1
    assert cleared["storage"]["cache_bytes"] == 0
    assert cleared["storage"]["output_bytes"] == 7


def test_render_accepts_subtitle_align_and_scale(monkeypatch):
    captured = {}

    def fake_render_clip(*args, **kwargs):
        captured["align"] = kwargs.get("subtitle_align")
        captured["scale"] = kwargs.get("subtitle_scale")
        captured["whisper_device"] = kwargs.get("whisper_device")
        return {"path": "x.mp4", "filename": "x.mp4", "url": "/api/clips/x.mp4", "rank": 1}

    monkeypatch.setattr(bm, "manager", bm.TaskManager())
    monkeypatch.setattr(engine, "render_clip", fake_render_clip)

    with TestClient(bm.app) as client:
        res = client.post(
            "/api/render",
            json={
                "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "clip": {"start_time": 10, "end_time": 20, "rank": 1},
                "subtitles": True,
                "subtitle_align": "left",
                "subtitle_scale": 1.2,
                "whisper_device": "cpu",
            },
        )
        assert res.status_code == 200
        task_id = res.json()["task_id"]
        sse = client.get(f"/api/progress/{task_id}")
        assert '"status": "done"' in sse.text

    assert captured == {"align": "left", "scale": 1.2, "whisper_device": "cpu"}
