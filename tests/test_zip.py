import io
import zipfile

from fastapi.testclient import TestClient

import backend.main as bm


def test_zip_accepts_comma_and_space_names(tmp_path, monkeypatch):
    monkeypatch.setattr(bm, "OUTPUT_DIR", tmp_path)
    for name in ("a,b.mp4", "space name.mp4"):
        (tmp_path / name).write_bytes(b"x")

    client = TestClient(bm.app)
    res = client.get(
        "/api/clips/zip",
        params=[("names", "a,b.mp4"), ("names", "space name.mp4")],
    )

    assert res.status_code == 200
    assert set(zipfile.ZipFile(io.BytesIO(res.content)).namelist()) == {"a,b.mp4", "space name.mp4"}


def test_zip_dedupes_repeated_names(tmp_path, monkeypatch):
    monkeypatch.setattr(bm, "OUTPUT_DIR", tmp_path)
    (tmp_path / "one.mp4").write_bytes(b"x")

    client = TestClient(bm.app)
    res = client.get("/api/clips/zip", params=[("names", "one.mp4"), ("names", "one.mp4")])

    assert res.status_code == 200
    assert zipfile.ZipFile(io.BytesIO(res.content)).namelist() == ["one.mp4"]


def test_zip_rejects_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(bm, "OUTPUT_DIR", tmp_path)
    (tmp_path.parent / "secret.mp4").write_bytes(b"x")

    client = TestClient(bm.app)
    assert client.get("/api/clips/zip", params={"names": "../secret.mp4"}).status_code == 404
