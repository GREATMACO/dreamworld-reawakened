"""The page's guard around fetch(): no endless loading wheel when a Dream World call fails."""
import json
import shutil
import subprocess

import pytest

from api.server import create_app
from utils.patching.substitutions import _CONNECTION_GUARD_JS

# Runs the page script in node: every answer of the fake server is a status, "offline" or "out" (logged out).
_HARNESS = """
var [path, url, method, answers] = JSON.parse(process.argv[1]), calls = 0;
var location = { pathname: path, set href(page) { finish('page ' + page); } };
var setTimeout = function (f) { Promise.resolve().then(f); };
function finish(result) { console.log(JSON.stringify([result, calls])); process.exit(0); }
var window = { fetch: function () {
  var a = answers[Math.min(calls++, answers.length - 1)];
  if (a === 'offline') return Promise.reject(new Error('offline'));
  return Promise.resolve({ status: typeof a === 'string' ? 200 : a, headers: { get: function (n) {
    return a === 'out' && n === 'X-Logged-Out' || a === 'over' && n === 'X-Time-Over' ? '1' : null; } } });
} };
"""
READ, CHEST = "/api/?p=pdw%2Ehome%2Emy%5Fisland", "/api/?p=pdw%2Eitem%2Eitem%5Flist"


def _call(url: str, answers: list, method: str = "GET", path: str = "/pdw/") -> list:
    script = _HARNESS + _CONNECTION_GUARD_JS.decode() + """
window.fetch({ url: url, method: method }).then(function (r) { finish(r.status); }, function () { finish('failed'); });
"""
    run = subprocess.run(["node", "-e", script, "--", json.dumps([path, url, method, answers])],
                         capture_output=True, text=True, check=True)
    return json.loads(run.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
@pytest.mark.parametrize(("url", "answers", "method", "expected"), [
    (READ, [200], "GET", [200, 1]),
    (READ, [502, "offline", 200], "GET", [200, 3]),  # the server restarts
    (READ, [502], "GET", ["page /error.php?code=502", 8]),
    (READ, ["offline"], "GET", ["failed", 8]),
    ("/api/", [502, 200], "POST", ["page /error.php?code=502", 1]),  # never sent twice
    (READ, ["out"], "GET", ["page /error/logout_error/", 1]),
    (READ, ["over"], "GET", ["page /", 1]),  # the hour of play is over
    (READ, [500], "GET", [500, 1]),  # these SWFs answer it themselves
    (CHEST, [500], "GET", ["page /error.php?code=500", 1]),
    (CHEST, [400], "GET", ["page /error.php?code=500", 1]),
    ("/src/swf/x.swf", ["offline", 502, 200], "GET", [200, 3]),
    ("/src/swf/x.swf", [502], "GET", [502, 8]),
    ("/src/swf/x.swf", [404], "GET", [404, 1]),
    ("https://fonts.example/x", [502], "GET", [502, 1]),
])
def test_failed_calls(url: str, answers: list, method: str, expected: list) -> None:
    assert _call(url, answers, method) == expected


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_other_pages_are_left_alone() -> None:
    assert _call(READ, [502], path="/profile/") == [502, 1]


def test_the_error_page_is_a_page() -> None:
    from utils import assets
    if not (assets.ASSETS_DIR / "en.pokemon-gl.com" / "error.php").is_file():
        pytest.skip("needs the site files")
    assert create_app().test_client().get("/error.php?code=502").content_type.startswith("text/html")
