from clipu.aligner import BoundaryAligner


CUES = [
    {"start": 10.0, "duration": 2.0, "text": "Halo semuanya"},
    {"start": 12.5, "duration": 3.0, "text": "hari ini kita bahas"},
    {"start": 20.0, "duration": 2.5, "text": "penutup"},
]


def test_snaps_to_cue_boundaries():
    aligner = BoundaryAligner([dict(c) for c in CUES])
    res = aligner.align_window(10.4, 22.2, video_duration=60)
    assert res["aligned"] is True
    assert res["start_time"] == 10.0
    assert res["end_time"] == 22.5


def test_no_transcript_returns_raw_window():
    aligner = BoundaryAligner([])
    res = aligner.align_window(5.0, 15.0, video_duration=60)
    assert res["aligned"] is False
    assert res["start_time"] == 5.0
    assert res["end_time"] == 15.0


def test_snap_collapse_falls_back_to_raw():
    cues = [{"start": 10.0, "duration": 1.0, "text": "a"}]
    aligner = BoundaryAligner(cues)
    # Both boundaries snap onto the same short cue -> below min_duration.
    res = aligner.align_window(10.2, 11.4, video_duration=60)
    assert res["aligned"] is False
    assert res["start_time"] == 10.2
    assert res["end_time"] == 11.4
