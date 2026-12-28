from clipu.engine import preview_window


def test_preview_window_centers_inside_clip():
    start, end = preview_window(100.0, 140.0, seconds=6)
    assert end - start == 6
    assert start == 117.0
    assert end == 123.0


def test_preview_window_shrinks_for_short_clip():
    start, end = preview_window(10.0, 12.0, seconds=6)
    assert (start, end) == (10.0, 12.0)


def test_preview_window_handles_degenerate_range():
    start, end = preview_window(5.0, 5.0, seconds=6)
    assert end - start >= 0.5