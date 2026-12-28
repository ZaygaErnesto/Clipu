import threading
import pytest
from fastapi.testclient import TestClient

import backend.main as bm
from clipu.errors import JobCancelled
from clipu.publisher import metadata as pub_meta
from clipu.publisher import youtube_upload
from clipu.publisher.queue_store import PublishQueueStore, UPLOAD_QUOTA_COST


def test_validate_shorts_checks_aspect_and_duration():
    ok = pub_meta.validate_shorts("blur", 45.0)
    assert ok["eligible"] is True
    assert ok["warnings"] == []

    wide = pub_meta.validate_shorts("original", 45.0)
    assert wide["eligible"] is False
    assert any("16:9" in w for w in wide["warnings"])

    too_long = pub_meta.validate_shorts("crop", 240.0)
    assert too_long["eligible"] is False
    assert any("180" in w for w in too_long["warnings"])


def test_build_metadata_enforces_title_limit_and_shorts_tag():
    meta = pub_meta.build_metadata(
        source_title="Judul Video Yang Sangat Panjang Sekali " * 5,
        source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        start_time=125.0,
        rank=2,
        transcript_excerpt="Ini momen paling seru waktu ngobrol di podcast",
        hashtags="#Podcast #Viral",
        include_source_credit=True,
        use_ai=False,
    )
    assert len(meta["title"]) <= 100
    assert "#Shorts" in meta["title"]
    assert "#Shorts" in meta["description"]
    assert "t=125s" in meta["description"]
    assert "Shorts" in meta["tags"]


def test_queue_store_crud_and_quota(tmp_path):
    store = PublishQueueStore(db_path=tmp_path / "q.db")
    item = store.create_item(
        filename="clip1.mp4",
        file_path=str(tmp_path / "clip1.mp4"),
        title="Tes #Shorts",
        description="Deskripsi",
        tags=["Shorts", "Demo"],
        mode="blur",
        duration=40.0,
    )
    assert item["status"] == "draft"
    assert item["tags"] == ["Shorts", "Demo"]

    updated = store.update_item(item["id"], title="Judul Baru #Shorts", privacy_status="unlisted")
    assert updated["title"] == "Judul Baru #Shorts"
    assert updated["privacy_status"] == "unlisted"

    assert store.quota_status(day="2026-12-22")["remaining_uploads"] == 6
    store.record_quota(UPLOAD_QUOTA_COST, "videos.insert", day="2026-12-22")
    q = store.quota_status(day="2026-12-22")
    assert q["uploads_today"] == 1
    assert q["used_units"] == UPLOAD_QUOTA_COST
    assert q["remaining_uploads"] == 5

    assert store.delete_item(item["id"]) is True
    assert store.get_item(item["id"]) is None


def test_upload_video_resumable_progress_and_cancel(tmp_path):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"fake-mp4")

    class FakeStatus:
        def __init__(self, p):
            self._p = p

        def progress(self):
            return self._p

    class FakeInsertReq:
        def __init__(self, body):
            self.body = body
            self.calls = 0

        def next_chunk(self):
            self.calls += 1
            if self.calls == 1:
                return FakeStatus(0.5), None
            return FakeStatus(1.0), {"id": "yt123456789"}

    class FakeVideos:
        def __init__(self):
            self.last_body = None

        def insert(self, part, body, media_body):
            self.last_body = body
            return FakeInsertReq(body)

    class FakeYouTube:
        def __init__(self):
            self.v = FakeVideos()

        def videos(self):
            return self.v

    yt = FakeYouTube()
    progress = []
    res = youtube_upload.upload_video(
        file_path=str(video),
        title="Demo #Shorts",
        description="Desc",
        tags=["Shorts"],
        privacy_status="public",
        publish_at="2026-12-25T10:00:00Z",
        on_progress=lambda stage, pct: progress.append((stage, pct)),
        youtube_client=yt,
    )
    assert res["video_id"] == "yt123456789"
    assert res["youtube_url"].endswith("/shorts/yt123456789")
    # Scheduled videos must force privacyStatus = private per YouTube API rules.
    assert yt.v.last_body["status"]["privacyStatus"] == "private"
    assert yt.v.last_body["status"]["publishAt"] == "2026-12-25T10:00:00Z"
    assert any(pct == 50.0 for _, pct in progress)

    ev = threading.Event()
    ev.set()
    with pytest.raises(JobCancelled):
        youtube_upload.upload_video(
            file_path=str(video),
            title="Cancel me",
            description="",
            cancel_event=ev,
            youtube_client=yt,
        )


def test_publish_prepare_and_queue_endpoints(tmp_path, monkeypatch):
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    clip = out_dir / "demo_clip1.mp4"
    clip.write_bytes(b"mp4")

    store = PublishQueueStore(db_path=tmp_path / "queue.db")
    monkeypatch.setattr(bm, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(bm, "publish_queue", store)

    client = TestClient(bm.app)
    prep = client.post(
        "/api/publish/prepare",
        json={
            "filename": "demo_clip1.mp4",
            "source_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "source_title": "Podcast Seru",
            "start_time": 42,
            "duration": 38,
            "rank": 1,
            "mode": "blur",
        },
    )
    assert prep.status_code == 200
    item = prep.json()["item"]
    assert item["shorts_eligible"] is True
    assert "#Shorts" in item["title"]

    listed = client.get("/api/publish/queue").json()
    assert len(listed["items"]) == 1

    patched = client.patch(f"/api/publish/queue/{item['id']}", json={"title": "Edited #Shorts"}).json()
    assert patched["item"]["title"] == "Edited #Shorts"

    yt_st = client.get("/api/youtube/status").json()
    assert "quota" in yt_st
    assert yt_st["quota"]["uploads_today"] == 0

    # Local quota tracker must not block uploads even after >= 6 recorded uploads.
    for _ in range(7):
        store.record_quota(UPLOAD_QUOTA_COST, "videos.insert")

    monkeypatch.setattr(
        youtube_upload,
        "upload_video",
        lambda **kwargs: {
            "video_id": "vid999",
            "youtube_url": "https://www.youtube.com/shorts/vid999",
            "studio_url": "https://studio.youtube.com/video/vid999/edit",
            "privacy_status": "private",
        },
    )
    uploaded = bm._upload_queue_item_sync(item["id"])
    assert uploaded["status"] == "uploaded"
    assert uploaded["youtube_video_id"] == "vid999"
