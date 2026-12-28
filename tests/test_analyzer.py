import pytest

from clipu.analyzer import HeatmapAnalyzer


def _non_overlapping(clips):
    return all(clips[i]["end_time"] <= clips[i + 1]["start_time"] for i in range(len(clips) - 1))


@pytest.mark.parametrize(
    "duration,clip_len,k",
    [(60, 30, 3), (120, 30, 3), (600, 45, 6), (2700, 45, 3)],
)
def test_fallback_never_overlaps(duration, clip_len, k):
    analyzer = HeatmapAnalyzer([], video_duration=duration, target_clip_duration=clip_len)
    clips = analyzer.find_best_clips(top_k=k)
    assert clips
    assert _non_overlapping(clips)
    assert all(c["fallback"] for c in clips)


def test_fallback_caps_count_when_span_is_short():
    analyzer = HeatmapAnalyzer([], video_duration=60, target_clip_duration=30)
    clips = analyzer.find_best_clips(top_k=5)
    assert len(clips) == 1


def test_heatmap_clips_do_not_overlap():
    heatmap = [
        {"start_time": i * 10, "end_time": (i + 1) * 10, "value": (i % 7) / 7.0}
        for i in range(60)
    ]
    analyzer = HeatmapAnalyzer(heatmap, video_duration=600, target_clip_duration=45)
    clips = analyzer.find_best_clips(top_k=4)
    assert clips
    assert _non_overlapping(clips)
    assert all(not c["fallback"] for c in clips)


def test_window_clamped_to_video_bounds():
    analyzer = HeatmapAnalyzer([], video_duration=100, target_clip_duration=45)
    clips = analyzer.find_best_clips(top_k=1)
    assert clips[0]["start_time"] >= 0
    assert clips[0]["end_time"] <= 100


def test_unlimited_mode_returns_all_rising_peaks_without_overlap():
    # Build 10 distinct rising peaks across a 3000s video (each spaced 240s apart).
    heatmap = []
    for i in range(100):
        t = i * 30
        val = 0.05
        for p in range(10):
            center = 300 + p * 240
            if abs(t - center) < 15:
                val = 0.4 + (p % 5) * 0.12
        heatmap.append({"start_time": t, "end_time": t + 30, "value": val})

    analyzer = HeatmapAnalyzer(heatmap, video_duration=3000, target_clip_duration=45)
    clips = analyzer.find_best_clips(top_k=None)
    assert len(clips) == 10
    assert _non_overlapping(clips)
    assert sorted(c["rank"] for c in clips) == list(range(1, 11))


def test_unlimited_fallback_returns_multiple_non_overlapping_clips():
    analyzer = HeatmapAnalyzer([], video_duration=1800, target_clip_duration=45)
    clips = analyzer.find_best_clips(top_k=None)
    assert len(clips) >= 3
    assert _non_overlapping(clips)
    assert all(c["fallback"] for c in clips)
