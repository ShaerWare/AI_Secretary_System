"""Admin static files: index revalidates, fingerprinted assets cache forever."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.static_files import AdminStaticFiles


def _client(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "sw.js").write_text("// sw")
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log(1)")
    app = FastAPI()
    app.mount("/admin", AdminStaticFiles(directory=str(tmp_path), html=True), name="admin")
    return TestClient(app)


def test_index_is_no_cache(tmp_path):
    c = _client(tmp_path)
    for url in ("/admin/", "/admin/index.html", "/admin/sw.js"):
        r = c.get(url)
        assert r.status_code == 200, url
        assert r.headers["cache-control"] == "no-cache", url


def test_assets_are_immutable(tmp_path):
    r = _client(tmp_path).get("/admin/assets/index-abc123.js")
    assert r.status_code == 200
    assert "immutable" in r.headers["cache-control"]


def test_revalidation_keeps_header(tmp_path):
    c = _client(tmp_path)
    etag = c.get("/admin/").headers["etag"]
    r = c.get("/admin/", headers={"If-None-Match": etag})
    assert r.status_code == 304
    assert r.headers["cache-control"] == "no-cache"
