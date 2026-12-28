import pytest

from clipu.urls import validate_youtube_url


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=Z7bUQpa89fs",
        "https://youtu.be/Z7bUQpa89fs",
        "https://m.youtube.com/watch?v=Z7bUQpa89fs",
        "https://www.youtube.com/shorts/Z7bUQpa89fs",
        "https://music.youtube.com/watch?v=Z7bUQpa89fs",
    ],
)
def test_accepts_youtube_urls(url):
    assert validate_youtube_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "https://youtu.be/Z7bUQpa89fs?t=30",
        "https://youtu.be/Z7bUQpa89fs/shorts",
    ],
)
def test_accepts_youtu_be_with_query_or_subpath(url):
    assert validate_youtube_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "https://youtu.be/Z7bUQpa89f",
        "https://youtu.be/Z7bUQpa89fsX",
    ],
)
def test_rejects_bad_youtu_be_id(url):
    with pytest.raises(ValueError):
        validate_youtube_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "ftp://youtube.com/watch?v=Z7bUQpa89fs",
        "https://example.com/watch?v=Z7bUQpa89fs",
        "file:///C:/secret.txt",
        "https://www.youtube.com/",
        "https://youtu.be/",
    ],
)
def test_rejects_non_youtube_or_invalid(url):
    with pytest.raises(ValueError):
        validate_youtube_url(url)
