"""Our optional extras (utils/display.py): off by default, the page, the script, the clock."""
from utils import save_data
from utils.display import DISPLAY_JS, OPTIONS_PAGE, STORAGE_KEY
from utils.patching.substitutions import apply_substitutions


def test_pages_load_the_script_and_link_the_options(monkeypatch):
    monkeypatch.setattr("utils.patching.substitutions.current_language", lambda: "en")
    page = apply_substitutions(b'<html><head></head><body><div id="copyright"><p>x</p></div></body></html>', "a.html")
    assert b'<script src="/dsd-display.js"></script></body>' in page
    assert b'href="/options"' in page


def test_script_does_nothing_without_a_choice():
    assert STORAGE_KEY in DISPLAY_JS
    assert "%(" not in DISPLAY_JS
    assert "if (css)" in DISPLAY_JS and "if (s.time) clock();" in DISPLAY_JS


def test_options_page_offers_both_presets():
    assert ">Original</button>" in OPTIONS_PAGE and ">With extras</button>" in OPTIONS_PAGE


def test_time_left(monkeypatch):
    monkeypatch.setattr(save_data, "read_member", lambda gscd=None: {})
    assert save_data.play_time_left() is None
    now = save_data.time.time()
    monkeypatch.setattr(save_data, "read_member", lambda gscd=None: {"last_started_at": now - 60})
    assert 3500 < save_data.play_time_left() <= 3540
    monkeypatch.setattr(save_data, "read_member", lambda gscd=None: {"last_started_at": now - 7200})
    assert save_data.play_time_left() is None
