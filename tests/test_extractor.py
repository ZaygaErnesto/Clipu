import threading
import time
from pathlib import Path

from clipu import extractor


def test_find_output_picks_existing_container(tmp_path):
    base = tmp_path / "vid"
    (tmp_path / "vid.webm").write_bytes(b"x")
    found = extractor._find_output(base)
    assert found is not None
    assert Path(found).name == "vid.webm"


def test_find_output_returns_none_when_missing(tmp_path):
    assert extractor._find_output(tmp_path / "vid") is None


def test_is_cache_path_only_accepts_cache_children(tmp_path, monkeypatch):
    monkeypatch.setattr(extractor, "CACHE_ROOT", tmp_path / "cache")
    inside = tmp_path / "cache" / "segments" / "a.mp4"
    inside.parent.mkdir(parents=True)
    inside.write_bytes(b"x")
    outside = tmp_path / "output" / "a.mp4"
    outside.parent.mkdir(parents=True)
    outside.write_bytes(b"x")

    assert extractor.is_cache_path(str(inside)) is True
    assert extractor.is_cache_path(str(outside)) is False


def test_segment_cache_uses_any_container(tmp_path, monkeypatch):
    monkeypatch.setattr(extractor, "CACHE_ROOT", tmp_path)
    segments = tmp_path / "segments"
    segments.mkdir()
    cached = segments / "Z7bUQpa89fs_100_200.webm"
    cached.write_bytes(b"x")

    def _no_network(*args, **kwargs):
        raise AssertionError("cache hit must not touch the network")

    monkeypatch.setattr(extractor.yt_dlp, "YoutubeDL", _no_network)

    ex = extractor.VideoExtractor("https://youtu.be/Z7bUQpa89fs")
    assert ex.download_segment(10.0, 20.0, "whatever") == str(cached)


def test_concurrent_segment_downloads_share_one_file(tmp_path, monkeypatch):
    monkeypatch.setattr(extractor, "CACHE_ROOT", tmp_path)

    class FakeYDL:
        calls = 0
        active = 0
        peak = 0

        def __init__(self, opts):
            self._opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def download(self, urls):
            type(self).calls += 1
            type(self).active += 1
            type(self).peak = max(type(self).peak, type(self).active)
            try:
                time.sleep(0.05)
                Path(self._opts["outtmpl"]).with_suffix(".mp4").write_bytes(b"fake")
            finally:
                type(self).active -= 1

    monkeypatch.setattr(extractor.yt_dlp, "YoutubeDL", FakeYDL)

    ex = extractor.VideoExtractor("https://youtu.be/Z7bUQpa89fs")
    results = []

    def run():
        results.append(ex.download_segment(10.0, 20.0, "whatever"))

    threads = [threading.Thread(target=run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert FakeYDL.calls == 1
    assert FakeYDL.peak == 1
    assert len(results) == 2
    assert results[0] == results[1]


def test_download_segment_uses_ext_template(tmp_path, monkeypatch):
    monkeypatch.setattr(extractor, "CACHE_ROOT", tmp_path)
    seen = {}

    class FakeYDL:
        def __init__(self, opts):
            seen.update(opts)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def download(self, urls):
            Path(seen["outtmpl"]).with_suffix(".mp4").write_bytes(b"ok")

    monkeypatch.setattr(extractor.yt_dlp, "YoutubeDL", FakeYDL)
    ex = extractor.VideoExtractor("https://youtu.be/Z7bUQpa89fs")
    ex.download_segment(10.0, 20.0, "whatever")
    assert seen["outtmpl"].endswith(".%(ext)s")
    assert seen["force_keyframes_at_cuts"] is False
    assert seen["socket_timeout"] == extractor.SOCKET_TIMEOUT
    assert "-rw_timeout" in seen["external_downloader_args"]["ffmpeg_i"]


def test_has_cached_source_checks_disk_without_network(tmp_path, monkeypatch):
    monkeypatch.setattr(extractor, "CACHE_ROOT", tmp_path)
    ex = extractor.VideoExtractor("https://youtu.be/Z7bUQpa89fs")
    assert ex.has_cached_source() is None

    source_dir = tmp_path / "source"
    source_dir.mkdir(parents=True)
    cached = source_dir / "Z7bUQpa89fs.mp4"
    cached.write_bytes(b"video")

    assert ex.has_cached_source() == str(cached)


def test_pick_transcript_prefers_manual_over_auto():
    calls = []

    class FakeTranscriptList:
        def find_manually_created_transcript(self, langs):
            calls.append(("manual", langs))
            return "manual-id"

        def find_transcript(self, langs):
            calls.append(("any", langs))
            return "auto-id"

    picked = extractor.VideoExtractor._pick_transcript(FakeTranscriptList(), preferred_langs=["id", "en"])
    assert picked == "manual-id"
    assert calls == [("manual", ["id", "en"])]
