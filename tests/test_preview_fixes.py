"""German Wi-Fi texts, named dialog buttons, and a picture for every avatar."""
from config import SUPPORTED_LANGUAGES
from utils.assets import FALLBACK_AVATAR, SHARED_DIR, resolve_static, site_dir
from utils.patching.substitutions import _file_subs


def test_the_german_wifi_lines_are_german():
    data = (site_dir("en") / "wifi" / "assets" / "en" / "js" / "worldbattle.js").read_bytes()
    for sub in _file_subs("de")["worldbattle.js"]:
        assert sub.old in data
        data = data.replace(sub.old, sub.new)
    assert b"There are no " not in data.split(b"no_contest1")[1][:600]


def test_dialog_buttons_get_names_in_every_language():
    script = (SHARED_DIR / "assets" / "global" / "js" / "pgl.js").read_bytes()
    for lang in SUPPORTED_LANGUAGES:
        assert any(b"aria-label" in sub.new and sub.old in script for sub in _file_subs(lang)["pgl.js"]), lang


def test_a_missing_avatar_shows_an_archived_one():
    fallback = SHARED_DIR / "profile" / "assets" / "images" / "avatar" / f"{FALLBACK_AVATAR}.png"
    assert fallback.is_file()
    assert resolve_static("/profile/assets/images/avatar/1.png")[0] == fallback
