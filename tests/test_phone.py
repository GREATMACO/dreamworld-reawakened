"""Phones get sound and a page that fills the screen (utils/patching/substitutions.py)."""
from utils.patching.substitutions import _PHONE_SOUND_PATCHES, _file_subs

ORIGINAL = b"\n".join(sub.old for sub in _PHONE_SOUND_PATCHES)


def patched(name: str, data: bytes) -> bytes:
    for sub in _file_subs("en")[name]:
        data = data.replace(sub.old, sub.new)
    return data


def test_phones_get_the_volume_slider_instead_of_the_mute_swf() -> None:
    js = patched("pgl.js", ORIGINAL)
    assert b"mute.swf" not in js
    assert b"!isAndroid" not in js
    assert js.rstrip().endswith(b"if (this.pageHasSound) {")


def test_the_stored_mute_is_forgotten_only_once() -> None:
    js = patched("pgl.js", ORIGINAL)
    assert js.index(b"getItem('dw_phone_sound')") < js.index(b"defaultVolume") < js.index(b"setItem('dw_phone_sound'")


def test_the_layout_changes_on_phones_only() -> None:
    css = patched("theme.css", b"#wrapper {\n")
    assert css.endswith(b"#wrapper {\n")
    assert css.lstrip().startswith(b"@media (max-device-width: 900px)")
    assert b"(orientation: portrait)" in css


def test_held_sideways_only_the_game_is_on_the_screen() -> None:
    css = patched("theme.css", b"#wrapper {\n").decode()
    sideways = css[css.index("(orientation: landscape)"):]
    assert "(max-height: 640px)" in sideways  # not on tablets
    assert "#header" in sideways and "aspect-ratio: 1003 / 528" in sideways
