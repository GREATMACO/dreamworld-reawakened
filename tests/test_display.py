"""Our optional extras (utils/display.py): off by default, the page, the script, the clock."""
from utils import mail_texts, save_data
from utils.display import DISPLAY_JS, STORAGE_KEY, display_js, options_page
from utils.patching.substitutions import apply_substitutions


def test_pages_load_the_script_and_link_the_options(monkeypatch):
    monkeypatch.setattr("utils.patching.substitutions.current_language", lambda: "en")
    page = apply_substitutions(b'<html><head></head><body><div id="copyright"><p>x</p></div></body></html>', "a.html")
    assert b'<script src="/dsd-display.js"></script></body>' in page
    assert b'href="/options" lang="en">Display options</a>' in page


def test_script_does_nothing_without_a_choice():
    assert STORAGE_KEY in DISPLAY_JS
    assert "%(" not in DISPLAY_JS
    assert "if (css)" in DISPLAY_JS and "if (s.time) clock();" in DISPLAY_JS


def test_options_page_offers_both_presets():
    assert ">Original</button>" in options_page("en") and ">With extras</button>" in options_page("en")


def test_time_left(monkeypatch):
    monkeypatch.setattr(save_data, "read_member", lambda gscd=None: {})
    assert save_data.play_time_left() is None
    now = save_data.time.time()
    monkeypatch.setattr(save_data, "read_member", lambda gscd=None: {"last_started_at": now - 60})
    assert 3500 < save_data.play_time_left() <= 3540
    monkeypatch.setattr(save_data, "read_member", lambda gscd=None: {"last_started_at": now - 7200})
    assert save_data.play_time_left() is None


def test_every_site_language_has_the_page_the_clock_and_the_mail_words():
    from config import SUPPORTED_LANGUAGES
    for lang in SUPPORTED_LANGUAGES:
        page = options_page(lang)
        assert f'<html lang="{lang}">' in page and "{t[" not in page
        assert "__BEFORE__" not in display_js(lang) and "__AFTER__" not in display_js(lang)
        for template in [*mail_texts.TEMPLATES, mail_texts.QUESTION_MAIL_ID]:
            chosen = [list(mail_texts.words(name, lang))[0] for name in mail_texts.lists_of(template)]
            title, body = mail_texts.render(template, chosen, lang)
            assert title and "[:" not in body
        for name in mail_texts.WORDS:
            assert all(mail_texts.words(name, lang).values())
        assert mail_texts.genres(lang) and mail_texts.questions(lang) and mail_texts.category_name(lang)
