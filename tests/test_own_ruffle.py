"""The pages bring Ruffle themselves for browsers without the extension, such as phones."""
import gzip
import hashlib

import pytest
from flask import Flask

from api.server import RUFFLE_DIR, site
from utils.patching.substitutions import _file_subs, _patch_page

# sha256 of the files in the npm package @ruffle-rs/ruffle 0.8.0
FILES = {
    "ruffle.js": "3abfdeee9373e3ad654973d31cbb255d75dfdcbf44124d5d9882f026d99bc8b7",
    "ruffle_web_bg.QDRSAAAZ.wasm": "ab23c8d226603425f4f4b620aa035c64df46dba9e8149e7e33ef54e0a25547cb",
    "ruffle_web-wasm_mvp_bg.UMWKJ7EM.wasm": "070f9859d2ebe421388cc437ccf950fe98c344850ba91faf340730a00e14df44",
}


@pytest.fixture
def client():
    app = Flask(__name__)
    app.register_blueprint(site)
    return app.test_client()


@pytest.mark.parametrize("name", FILES)
def test_the_player_is_the_published_one(client, name: str) -> None:
    answer = client.get(f"/ruffle/0.8.0/{name}", headers={"Accept-Encoding": "gzip"})
    assert answer.headers["Content-Encoding"] == "gzip" and "immutable" in answer.headers["Cache-Control"]
    assert hashlib.sha256(gzip.decompress(answer.data)).hexdigest() == FILES[name]
    small = client.get(f"/ruffle/0.8.0/{name}", headers={"Accept-Encoding": "gzip, br"})
    assert small.headers["Content-Encoding"] == "br" and small.data == (RUFFLE_DIR / f"{name}.br").read_bytes()


def test_wasm_type_and_licences(client) -> None:
    assert client.get("/ruffle/0.8.0/ruffle_web_bg.QDRSAAAZ.wasm").content_type == "application/wasm"
    assert b"Permission is hereby granted" in client.get("/ruffle/0.8.0/LICENSE_MIT").data


def test_the_player_loads_once_and_before_swfobject() -> None:
    page = b'<head><script src="/assets/global/js/swfobject.js"></script></head><body><script type="text/javascript" src="/src/js/swfobject.js"></script></body>'
    out = _patch_page(page)
    assert out.count(b"/ruffle/0.8.0/ruffle.js") == 1
    assert out.index(b"ruffle.js") < out.index(b"swfobject.js")
    assert b'!navigator.plugins["Shockwave Flash"]' in out  # not when the extension is there
    assert b"ruffle.js" not in _patch_page(b"<head></head><body></body>")


def test_iphones_are_no_longer_turned_away() -> None:
    old = b"if (this.pageHasFlash && navigator.userAgent.match(/iPad|iPhone|iPod/)) {"
    assert any(sub.old == old and b"iPhone" not in sub.new for sub in _file_subs("en")["pgl.js"])


def test_taps_on_iphones_are_measured_from_the_canvas() -> None:
    script = b"".join(sub.new for sub in _file_subs("en")["pgl.js"])
    assert b"if (/iPhone|iPad|iPod/.test(navigator.userAgent)) {" in script
    assert b"at.getBoundingClientRect()[names[2]]" in script
