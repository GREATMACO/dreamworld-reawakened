"""The footers show no company logos or age ratings and say that this is a fan project (utils/patching/substitutions.py)."""
import pytest

from utils.patching.substitutions import _fan_footer, _file_subs, _legal_links, _patch_page

NEW = '''<div id="footer"><ul id="footer-links"><li><a href="/maintenance/">Maintenance</a></li></ul>
    <div id="copyright">
      <p>©2011-2013 Pokémon. ©1995-2013 Nintendo/Creatures Inc./GAME FREAK inc. Nintendo DS are trademarks of Nintendo.</p>
      <p class="maintenance"><a href="" target="_blank"></a></p>
    </div>
    <div id="badges"><a class="footer-badges-com" href="http://www.pokemon.com/"><img src="/assets/global/en/images/footer/com.png"/></a><a class="footer-badges-esrb" href="http://www.esrb.org/"><img src="/assets/global/en/images/footer/esrb.png"/></a></div>
  </div></body>'''
OLD = '''<div id="footer-copy-row">\r\n<p>© 2011 Pokémon. © 1995-2011 Nintendo/Creatures Inc./GAME FREAK inc.</p>\r\n</div>
<div id="footer-badges-row">\r\n<script>document.write('<img src="/images/footer-badges.png" usemap="#footer-badges-map"/>');</script>
<map name="footer-badges-map"><area href="http://www.pegi.info" /></map>\r\n</div>\r\n</div></body>'''
IMAGE = '<div id="copyright">\n<img src="/img/pdc/copytext2013.png" alt="&copy;2013 Pokémon."></img>\n</div></body>'


@pytest.mark.parametrize("page", [NEW, OLD, IMAGE, OLD.replace('<div id="footer-copy', '<div class="footer-row" id="footer-copy')])
def test_footer_is_a_fan_projects(page: str) -> None:
    out = _fan_footer(page.encode()).decode()
    assert "Unofficial fan project, not affiliated with or endorsed by Nintendo" in out
    for gone in ("©", "&copy;", "footer-badges", "badges", "esrb", "pegi", "copytext"):
        assert gone not in out
    assert out.count("<div") == out.count("</div>") + page.count("<div") - page.count("</div>")
    assert out.endswith("</body>")


def test_the_links_stay() -> None:
    out = _fan_footer(NEW.encode())
    assert b'<a href="/maintenance/">Maintenance</a>' in out
    assert b'<p class="maintenance">' in out


def test_other_pages_are_untouched() -> None:
    page = "<html><body><p>© somebody</p><div id='badges-list'></div></body></html>".encode()
    assert _fan_footer(page) == page


def test_links_to_other_sites_leave_a_frame() -> None:
    out = _patch_page(b"<html><body><a href='http://x.test/'>x</a></body></html>")
    assert out.count(b"<script>if(window.parent!==window)") == 1
    assert out.endswith(b"</script></body></html>")
    assert _patch_page(b"<div>a fragment</div>") == b"<div>a fragment</div>"


@pytest.mark.parametrize(("link", "anchor"), [
    ("http://www.pokemon.com/us/terms-of-use/", ""), ("http://www.pokemon.com/de/pgl/requirements/", ""), ("http://www.pokemon.com/fr/about/legal/", ""),
    ("http://www.pokemon.com/es/privacy-policy/", "#privacy"), ("http://www.pokemon.jp/portal/toroku/pop/browser_pgl.html", ""),
    ("http://pokemonkorea.co.kr/pgl/footer/privacy.asp", "#privacy"), ("/terms-of-use/", ""), ("/privacy/", "#privacy"), ("/copyright/", ""), ("/browser/", ""),
])
def test_footer_legal_links_are_ours(link: str, anchor: str) -> None:
    page = f'<a href="{link}">body</a><div id="footer"><a href="{link}">x</a><a href="/maintenance/">m</a></div>'.encode()
    out = _legal_links(page).decode()
    assert out == (f'<a href="{link}">body</a><div id="footer"><a href="https://dualscreenduels.pages.dev/legal{anchor}">x</a>'
                   '<a href="/maintenance/">m</a></div>')


def test_footer_is_small_and_dark_for_logged_in_players_too() -> None:
    css = b"#wrapper {\n"
    for sub in _file_subs("en")["theme.css"]:
        css = css.replace(sub.old, sub.new)
    # stronger than ".logged-in-white #footer" of the original, which is white and comes later in the file
    assert b"body[class] #footer { height: auto; color: #8c8c8c; background-color: #000; }" in css
