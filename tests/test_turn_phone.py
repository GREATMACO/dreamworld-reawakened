"""Upright phones see "Turn your phone sideways" instead of a tiny game (utils/patching/substitutions.py)."""
import re

from utils.patching.substitutions import _DARK_BARS, _FAN_NOTICE, _PHONE_HEAD, _PHONE_PLAY, _TURN_PHONE, _file_subs, _patch_page

GAME = b'<head></head><body id="wrapper">\n<script>  login( "/src/", "SITE_PDW", json );\n</script></body>'


def test_the_message_is_on_the_game_page() -> None:
    assert _patch_page(GAME).startswith(b"<head>" + _PHONE_HEAD + b'</head><body id="wrapper">' + _TURN_PHONE + _PHONE_PLAY)
    assert b"dsd-turn" not in _patch_page(b"<head></head><body></body>")


def test_the_game_starts_once_the_phone_is_sideways() -> None:
    page = _patch_page(GAME)
    assert b'if(!q.matches)return go()' in page  # computers and phones held sideways: at once
    assert page.count(b'login( "/src/", "SITE_PDW", json );') == 1
    assert b'function(){login( "/src/", "SITE_PDW", json );});' in page


def test_it_shows_on_upright_phones_only_and_reloads_nothing() -> None:
    css = _TURN_PHONE.decode()
    assert css.startswith("<style>#dsd-turn{display:none}@media (max-device-width:600px) and (orientation:portrait){")
    assert "<script" not in css and "#flashcontent" not in css  # the game itself is left alone
    assert "prefers-reduced-motion" in css


def test_the_play_helpers_are_for_phones_only() -> None:
    phones = b"(pointer:coarse) and (max-device-width:600px),(pointer:coarse) and (max-device-height:600px)"
    assert _PHONE_HEAD.count(b"@media " + phones) == 1
    assert _PHONE_PLAY.startswith(b'<script>(function() {\n  if (!matchMedia("' + phones + b'").matches) return;')
    script = b"".join(sub.new for sub in _file_subs("en")["pgl.js"])
    assert b"if (/Android|iPhone|iPad|Mobile/.test(navigator.userAgent)) { config.contextMenu = 'rightClickOnly'; }" in script


def test_nothing_of_the_original_page_is_taken_out() -> None:
    page = _patch_page(GAME)
    for ours in (_PHONE_HEAD, _TURN_PHONE, _PHONE_PLAY):
        page = page.replace(ours, b"")
    assert page.startswith(b'<head></head><body id="wrapper">\n<script>') and b'login( "/src/", "SITE_PDW", json );' in page


def test_nothing_shows_beside_or_through_the_message() -> None:
    css = _TURN_PHONE.decode()
    assert "html,body{overflow:hidden!important;background:#1d1b1a!important}" in css
    assert "html{min-height:calc(100vh + 9px)}" in css  # iPhones round the height down and leave a light line at the bottom
    assert "body>:not(#dsd-turn){visibility:hidden!important;opacity:0!important}" in css
    assert b'<meta name="theme-color" media="(max-device-width:600px) and (orientation:portrait)" content="#1d1b1a">' in _PHONE_HEAD


def test_the_message_is_one_line_of_text() -> None:
    assert re.sub(r"<style>.*?</style>|<[^>]+>", "", _TURN_PHONE.decode()) == "Turn your phone sideways"


def test_the_start_page_asks_too_but_scrolls_and_zooms_as_before() -> None:
    page = _patch_page(b"<head></head><body>" + _FAN_NOTICE + b"</body>")
    assert page.startswith(b"<head>" + _DARK_BARS + b"</head><body>" + _TURN_PHONE + _PHONE_PLAY)
    assert b"html,body{overflow:hidden;overscroll-behavior:none" not in page  # only the game page is locked
    assert b"if (!upright.matches && !(armed && game())) return;" in page  # held sideways, a tap in the login box does not start full screen


def test_the_popup_has_large_type_on_upright_phones_only() -> None:
    css = _FAN_NOTICE.decode()
    assert css.count("font-size:36px") == 1  # iPhones match max-device-width sideways too
    assert "@media (max-device-width:600px) and (orientation:portrait){#dsd-note{font-size:36px}" in css
    assert "(orientation:landscape) and (max-height:540px){#dsd-note{" in css


def test_the_message_is_centred_and_the_phone_turns_to_the_left() -> None:
    css = _TURN_PHONE.decode()
    assert "align-items:center;justify-content:center;box-sizing:border-box;padding:0 9vw;" in css and "text-align:center}" in css
    assert "transform:rotate(-90deg)" in css and "@keyframes dsd-turn{from{transform:rotate(0)}}" in css
