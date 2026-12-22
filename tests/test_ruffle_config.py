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
    for part in (b"low', 'medium', 'high', 'best'", b"wgpu-webgl', 'webgl', 'canvas'",
                 b"preferredRenderer", b"fps=1", b"localStorage"):
        assert part in new


# Runs the page script in node with a fake browser: save `games` mini games, then confirm "return home".
_HARNESS = """
var log = [], store = {};
var location = { search: process.argv[1], reload: function () { log.push(window.onbeforeunload ? 'prompt' : 'reload'); } };
var window = { devicePixelRatio: 1, onbeforeunload: function () { return 'leave?'; },
  localStorage: { getItem: function (k) { return store[k] || null; }, setItem: function (k, v) { store[k] = v; },
                  removeItem: function (k) { delete store[k]; } },
  setTimeout: function () { log.push('timer'); } };
var document = { createElement: function () { log.push('element'); return { style: {}, appendChild: function () {},
  setAttribute: function () {} }; }, createTextNode: function () { return {}; }, body: { appendChild: function () {} } };
var scenario = JSON.parse(process.argv[2]);
var $ = { extend: Object.assign, ajax: function (o) {
  if (o.type === 'POST') { if (scenario.keepFails) o.error(); else { log.push('keep'); o.success(); } return; }
  if (scenario.initFails) o.error(); else o.success({ member: { nextstart_remaintime: scenario.remains } });
} };
"""


def _play(games: int, search: str = "", remains: int = 71000, homes: int = 1, **scenario: bool) -> list[str]:
    script = (_HARNESS + _RUFFLE_CONFIG_JS.decode() + f"""
for (var i = 0; i < {games}; i++) window.dsdGameSaved();
log.push('saved');
for (var h = 0; h < {homes}; h++) window.dsdGoHome(function () {{ log.push('home'); }});
console.log(JSON.stringify(log));
""")
    run = subprocess.run(["node", "-e", script, "--", search, json.dumps({"remains": remains, **scenario})],
                         capture_output=True, text=True, check=True)
    return json.loads(run.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
class TestReload:
    def test_nothing_happens_until_the_player_goes_home(self) -> None:
        # no cover, no countdown, no reload while the island is running; then one reload without the leave prompt
        assert _play(3) == ["saved", "keep", "reload"]

    def test_a_reload_that_did_not_happen_never_blocks_home(self) -> None:
        assert _play(3, homes=2) == ["saved", "keep", "reload", "home"]

    def test_fewer_games_just_go_home(self) -> None:
        assert _play(2) == ["saved", "home"]

    def test_switches(self) -> None:
        assert _play(5, "?rl=0") == ["saved", "home"]
        assert _play(1, "?rl=1") == ["saved", "keep", "reload"]

    @pytest.mark.parametrize("remains", [19 * 3600 + 200, 3600, "unknown"])
    def test_no_reload_near_or_after_the_end_of_the_play_window(self, remains: float) -> None:
        assert _play(3, remains=remains) == ["saved", "home"]

    def test_server_errors_go_home(self) -> None:
        assert _play(3, initFails=True) == ["saved", "home"]
        assert _play(3, keepFails=True) == ["saved", "home"]


def test_home_popup_hands_over_to_the_reload_logic() -> None:
    assert b"window.dsdGoHome(goHome)" in _RETURN_HOME_PATCH.new
