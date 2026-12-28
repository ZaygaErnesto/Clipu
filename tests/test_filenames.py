import re

import pytest

from clipu.engine import sanitize_filename

# Must stay safe inside a path, an FFmpeg filter argument and a query value.
SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


@pytest.mark.parametrize(
    "raw",
    [
        "Hello, world",
        "a/b\\c",
        "what? why!",
        "rock&roll",
        "100% legit",
        "日本語 タイトル",
        "clip; rm -rf /",
    ],
)
def test_sanitize_filename_is_query_and_filter_safe(raw):
    assert SAFE.fullmatch(sanitize_filename(raw))


@pytest.mark.parametrize("raw", ["", "!!!", "  .  ", "___"])
def test_sanitize_filename_falls_back(raw):
    assert sanitize_filename(raw) == "clip"


def test_sanitize_filename_respects_max_len():
    out = sanitize_filename("kata " * 40, max_len=35)
    assert len(out) <= 35
    assert not out.endswith(("_", ".", "-"))
