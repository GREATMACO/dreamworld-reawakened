"""The browser keeps the game's files; a phone should not load them again at every visit."""
import pytest
from flask import Flask

from api import server
from utils import assets


@pytest.fixture
def client(tmp_path, monkeypatch):
    shared = tmp_path / "shared.pokemon-gl.com"
    shared.mkdir()
    for name in ("game.swf", "tree.png", "page.css"):
        (shared / name).write_bytes(b"old")
    monkeypatch.setattr(assets, "ASSETS_DIR", tmp_path)
    monkeypatch.setattr(assets, "SHARED_DIR", shared)
    monkeypatch.setattr(server, "SWF_PATHS", {"patched.swf": None})
    monkeypatch.setattr(server, "get_patched_swf", lambda name: b"patched")
    app = Flask(__name__)
    app.register_blueprint(server.site)
    client = app.test_client()
    client.shared = shared
    return client


@pytest.mark.parametrize("name", ["game.swf", "patched.swf", "page.css"])
def test_unchanged_files_are_not_sent_again(client, name: str) -> None:
    first = client.get(f"/{name}")
    assert first.status_code == 200 and "no-cache" in first.headers["Cache-Control"]
    again = client.get(f"/{name}", headers={"If-None-Match": first.headers["ETag"]})
    assert again.status_code == 304 and not again.data


def test_a_release_counts_at_once(client) -> None:
    tag = client.get("/game.swf").headers["ETag"]
    (client.shared / "game.swf").write_bytes(b"new")
    assert client.get("/game.swf", headers={"If-None-Match": tag}).data == b"new"


def test_pictures_are_kept_without_asking(client) -> None:
    assert client.get("/tree.png").headers["Cache-Control"] == "public, max-age=604800"


def test_missing_files_are_not_kept(client) -> None:
    missing = client.get("/none.png")
    assert missing.status_code == 404 and "Cache-Control" not in missing.headers
