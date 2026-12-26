import json
import shutil
import subprocess

import pytest

from utils.patching.substitutions import _RETURN_HOME_PATCH, _RUFFLE_CONFIG_JS, _file_subs


def _new_pgl_js() -> bytes:
    return b"".join(sub.new for sub in _file_subs("en")["pgl.js"])


def test_ruffle_renders_cheaper_on_high_dpi_screens_only() -> None:
    assert b"quality: window.devicePixelRatio > 1 ? 'low' : 'high'" in _new_pgl_js()


def test_ruffle_settings_can_be_tried_with_url_switches() -> None:
    new = _new_pgl_js()
    for part in (b"low', 'medium', 'high', 'best'", b"fps=1", b"localStorage"):
        assert part in new


def test_only_the_renderer_that_can_run_the_game_is_used() -> None:
    new = _new_pgl_js()
    assert b"preferredRenderer: 'wgpu-webgl'" in new
    assert b"rr:" not in new  # 'webgl' and 'canvas' stop after the intro: "Render backend does not support BitmapData.draw"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
@pytest.mark.parametrize(("path", "webgl2", "webgpu", "asked"), [
    ("/pdw/", True, "undefined", False),
    ("/pdw/", False, "undefined", True),                                             # a browser without WebGPU
    ("/pdw/", False, "{requestAdapter: () => Promise.resolve(null)}", True),         # it has WebGPU, but no graphics card for it
    ("/pdw/", False, "{requestAdapter: () => Promise.resolve({})}", False),          # the game runs with WebGPU alone
    ("/pdw/", False, "{requestAdapter: () => Promise.reject(new Error('?'))}", False),  # in doubt nothing is shown
    ("/pdw/", False, "{requestAdapter: () => new Promise(() => {})}", False),
    ("/", False, "undefined", False),
])
def test_only_players_whose_game_cannot_run_are_told(path: str, webgl2: bool, webgpu: str, asked: bool) -> None:
    out = _notice(path, webgl2, webgpu)
    assert ("Turn on graphics acceleration" in out and "MODAL" in out) == asked
    assert asked or not out.strip()


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_notice_stands_beside_the_professor_if_she_is_there() -> None:
    assert "AT 250px 335px 395px" in _notice("/pdw/", False, "undefined", game="RUFFLE-OBJECT")
    assert " AT " not in _notice("/pdw/", False, "undefined", game="DIV")  # no Ruffle, no professor


def _notice(path: str, webgl2: bool, webgpu: str, game: str = "RUFFLE-OBJECT") -> str:
    """What the page shows, and where, in a fake browser."""
    script = _HARNESS + f"""
navigator.gpu = {webgpu};
location.pathname = {json.dumps(path)};
document.createElement = function () {{ return {{ getContext: function (kind) {{ return kind === 'webgl2' && {json.dumps(webgl2)} ? {{}} : null; }} }}; }};
{_RUFFLE_CONFIG_JS.decode()}
var ready = window.ready, shown = '', note = {{ 0: {{ addEventListener: function () {{}}, showModal: function () {{ shown += ' MODAL'; }} }} }};
note.appendTo = note.find = note.click = note.resize = function () {{ return note; }};
note.css = function (style) {{ if (style.position) shown += ' AT ' + style.left + ' ' + style.top + ' ' + style.width; return note; }};
window.pageXOffset = 0; window.pageYOffset = 100;
document.getElementById = function () {{ return {{ tagName: {json.dumps(game)}, getBoundingClientRect: function () {{ return {{ left: 50, top: 80, width: 1003 }}; }} }}; }};
$ = function (html) {{ shown += html; return note; }};
ready();
setTimeout(function () {{ console.log(shown); process.exit(0); }}, 20);
"""
    return subprocess.run(["node", "-e", script, "--", "", "{}"], capture_output=True, text=True, check=True).stdout


_WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
@pytest.mark.parametrize(("agent", "step"), [
    (_WINDOWS, 'Settings \u203a System'),
    (_WINDOWS + " Edg/159.0.0.0", 'Settings \u203a System and performance \u203a System'),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:162.0) Gecko/20100101 Firefox/162.0", 'Settings \u203a search "performance" \u203a turn off the recommended settings'),
    (_WINDOWS + " OPR/124.0.0.0", None),
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.2 Safari/605.1.15", None),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/159.0 Mobile/15E148 Safari/604.1", None),
    ("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36", None),
])
def test_the_notice_names_the_menus_of_this_browser_only(agent: str, step: str | None) -> None:
    source = _RUFFLE_CONFIG_JS.decode()
    function = source[source.index("function graphicsSteps"):source.index("// Without graphics")]
    script = function + f"console.log(graphicsSteps({{ userAgent: {json.dumps(agent)} }}));"
    out = subprocess.run(["node", "-e", script], capture_output=True, encoding="utf-8", check=True).stdout.strip()
    assert out == (step or "null")


# Runs the page script in node with a fake browser: confirm "return home" `homes` times.
_HARNESS = """
var log = [], store = {};
var location = { search: process.argv[1], reload: function () { log.push(window.onbeforeunload ? 'prompt' : 'reload'); } };
var window = { devicePixelRatio: 1, onbeforeunload: function () { return 'leave?'; },
  localStorage: { getItem: function (k) { return store[k] || null; }, setItem: function (k, v) { store[k] = v; },
                  removeItem: function (k) { delete store[k]; } },
  setTimeout: function () { log.push('timer'); } };
var sessionStorage = window.localStorage;
Object.defineProperty(globalThis, 'navigator', { value: { userAgent: process.argv[3] || 'Windows' }, configurable: true });
window.WebAssembly = WebAssembly = { instantiateStreaming: function () { return Promise.resolve({ instance: { exports: ruffle } }); } };
var document = { createElement: function () { log.push('element'); return { style: {}, appendChild: function () {},
  setAttribute: function () {} }; }, createTextNode: function () { return {}; }, body: { appendChild: function () {} } };
var scenario = JSON.parse(process.argv[2]), ruffle = { memory: { buffer: { byteLength: (scenario.mb || 0) * 1048576 } } };
var $ = function (ready) { window.ready = ready; }; $.extend = Object.assign; $.ajax = function (o) {
  if (o.type === 'POST') { if (scenario.keepFails) o.error(); else { log.push('keep'); o.success(); } return; }
  if (scenario.initFails) o.error(); else o.success({ member: { nextstart_remaintime: scenario.remains } });
};
"""


def _play(search: str = "", remains: int = 71000, homes: int = 1, agent: str = "Windows", **scenario: float) -> list[str]:
    """Go home `homes` times. mb is how much memory Ruffle has taken; without it the page can't read that."""
    script = (_HARNESS + _RUFFLE_CONFIG_JS.decode() + f"""
(scenario.mb ? WebAssembly.instantiateStreaming() : Promise.resolve()).then(function () {{
  for (var h = 0; h < {homes}; h++) window.dsdGoHome(function () {{ log.push('home'); }});
  console.log(JSON.stringify(log));
}});
""")
    run = subprocess.run(["node", "-e", script, "--", search, json.dumps({"remains": remains, **scenario}), agent],
                         capture_output=True, text=True, check=True)
    return json.loads(run.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
class TestReload:
    def test_going_home_does_not_reload(self) -> None:
        assert _play(mb=990, homes=12) == ["home"] * 12  # as often as a dream has visits to the island

    def test_it_reloads_when_the_memory_is_full(self) -> None:
        assert _play(mb=1010) == ["keep", "reload"]  # no leave prompt
        assert _play(mb=800, agent="Mozilla/5.0 (Linux; Android 14; Pixel 8) Mobile") == ["keep", "reload"]
        assert _play(mb=600, agent="Mozilla/5.0 (Linux; Android 14; Pixel 8) Mobile") == ["home"]

    def test_unknown_memory_counts_the_returns(self) -> None:
        assert _play(homes=8) == ["home"] * 7 + ["keep", "reload"]

    def test_a_reload_that_did_not_happen_never_blocks_home(self) -> None:
        assert _play(mb=1600, homes=2) == ["keep", "reload", "home"]

    def test_switches(self) -> None:
        assert _play("?rl=0", mb=3000, homes=2) == ["home", "home"]
        assert _play("?rl=3", homes=3) == ["home", "home", "keep", "reload"]

    def test_the_intro_is_skipped_once_after_our_own_reload_only(self) -> None:
        script = _HARNESS + _RUFFLE_CONFIG_JS.decode() + """
log.push(dsdSkipOpening()); window.dsdGoHome(function () {}); log.push(dsdSkipOpening(), dsdSkipOpening());
console.log(JSON.stringify(log));""".replace("dsdSkip", "window.dsdSkip")
        run = subprocess.run(["node", "-e", script, "--", "?rl=1", '{"remains": 71000}'], capture_output=True, text=True, check=True)
        assert json.loads(run.stdout) == [False, "keep", "reload", True, False]

    @pytest.mark.parametrize("remains", [19 * 3600 + 200, 3600, "unknown"])
    def test_no_reload_near_or_after_the_end_of_the_play_window(self, remains: float) -> None:
        assert _play(remains=remains, mb=1600) == ["home"]

    def test_server_errors_go_home(self) -> None:
        assert _play(initFails=True, mb=1600) == ["home"]
        assert _play(keepFails=True, homes=2, mb=1600) == ["home", "home"]

    def test_the_tree_of_dreams_goes_home_the_same_way(self) -> None:
        def leave(search: str, game: str) -> list[str]:
            script = _HARNESS + f"document.getElementById = function () {{ return {game}; }};" + _RUFFLE_CONFIG_JS.decode()
            script += "log.push(window.dsdLeaveTree()); console.log(JSON.stringify(log));"
            run = subprocess.run(["node", "-e", script, "--", search, '{"remains": 71000}'],
                                 capture_output=True, text=True, check=True)
            return json.loads(run.stdout)

        tree = "{ dsdTreeHome: function () { log.push('home'); } }"
        assert leave("?rl=1", tree) == ["keep", "reload", True]
        assert leave("?rl=0", tree) == ["home", True]
        assert leave("", "{}") == [False]  # the SWF then goes home by itself


def test_home_popup_hands_over_to_the_reload_logic() -> None:
    assert b"window.dsdGoHome(goHome)" in _RETURN_HOME_PATCH.new
