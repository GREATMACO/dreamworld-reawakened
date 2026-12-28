"""The special homes: the Pokémon Café (campaign 1), whose files the archive has in Japanese only, and the Pokémon Movie home (4).

The café was open in Japan from May to August 2011. The archive still has its house, room, forest (template50.swf), music and
pictures. special_home/ holds what the other languages never had: the texts (our translations, except the Japanese ones),
and sp_1.xml, the layout of the home, without its dead links and with the texts of Pansear and Panpour the right way round.
"""
import json
import re
from functools import cache
from pathlib import Path
from xml.sax.saxutils import escape

from flask import Response

from config import DEFAULT_LANGUAGE, ROOT_DIR
from utils.assets import revalidated, serve_file, site_dir, url_language
from utils.language import current_language

CAFE_ID, MOVIE_ID = 1, 4
_MOVIE_LAYOUTS = {"ja": 2, "ko": 3}  # the movie home had another number in these languages; pdw_island_campaign4.swf is the same

_FILES = ROOT_DIR / "special_home"
_TEXTS: dict[str, dict[str, str]] = json.loads((_FILES / "strings.json").read_text(encoding="utf-8"))
_PICTURES = {"campaign_image_1.jpg", "campaign_image_2.jpg"}  # the message board, only ever made in Japanese


def cafe_name(lang: str) -> str:
    """Return the name of the home on the map of special homes."""
    return "ポケモンカフェ" if lang == "ja" else "포켓몬 카페" if lang == "ko" else "Pokémon Café"


def movie_name(lang: str) -> str:
    """Return the name of the Pokémon Movie home on the map of special homes."""
    return {"ja": "ポケモンえいが", "ko": "포켓몬 영화", "it": "Film Pokémon", "fr": "Film Pokémon", "es": "Película Pokémon",
            "de": "Pokémon-Film"}.get(lang, "Pokémon Movie")


def _pdw_dir(lang: str) -> Path:
    return site_dir(lang) / "src" / "swf" / "pdw" / "assets" / lang


def _append(xml: str, lines: list[str]) -> bytes:
    """Add lines at the end of a <data> file."""
    head, end, tail = xml.rpartition("</data>")
    return "\n".join([head, *lines, end + tail]).encode()


@cache
def _strings(lang: str) -> bytes:
    """The archive's texts of the special homes with those of the café."""
    xml = (_pdw_dir(lang) / "xml" / "campaign_strings.xml").read_text(encoding="utf-8-sig")
    texts = _TEXTS.get(lang, _TEXTS[DEFAULT_LANGUAGE])
    return _append(xml, [f'<string id="{name}">{escape(value)}</string>' for name, value in texts.items()])


@cache
def _format(lang: str) -> bytes:
    """The archive's text sizes of the special homes with those of the café."""
    xml = (_pdw_dir(lang) / "xml" / "campaign_format.xml").read_text(encoding="utf-8-sig")
    present = set(re.findall(r'id="([^"]+)"', xml))
    return _append(xml, [f'<string id="{name}" size="10" />' for name in _TEXTS[DEFAULT_LANGUAGE]
                         if name.startswith("sp_") and name not in present])


@cache
def _movie_layout(lang: str) -> bytes:
    """The archive's layout of the movie home, without the trailer, whose stream is gone, and without its dead links."""
    number = _MOVIE_LAYOUTS.get(lang, MOVIE_ID)
    xml = (_pdw_dir(lang) / "spxml" / f"sp_{number}.xml").read_text(encoding="utf-8-sig")
    xml = re.sub(r"<movieplayer.*?</movieplayer>", "", xml, flags=re.DOTALL)
    xml = re.sub(r'<ballon type="moviepanel"[^>]*>', "", xml)
    xml = re.sub(r'url="[^"]*"', 'url=""', xml).replace('"height=', '" height=')
    return xml.replace(f'<campaign id="{number}">', f'<campaign id="{MOVIE_ID}">').encode()


def special_home_file(path: str) -> Response | None:
    """Return one of the café's files, or None if the path is another file.

    The two text files have names of their own (see _PDW_specialHomeTexts_patch): browsers keep the archive's for a week.
    """
    folder, _, name = path.rpartition("/")
    if "/pdw/assets/" not in f"{folder}/":
        return None
    lang = url_language(path) or current_language()
    if folder.endswith("/xml") and name in ("special_home_strings.xml", "special_home_format.xml"):
        data = _strings(lang) if name == "special_home_strings.xml" else _format(lang)
        return revalidated(Response(data, content_type="text/xml; charset=utf-8"))
    if folder.endswith("/spxml") and name == f"sp_{CAFE_ID}.xml":
        return revalidated(Response((_FILES / name).read_bytes(), content_type="text/xml; charset=utf-8"))
    if folder.endswith("/spxml") and name == f"sp_{MOVIE_ID}.xml":
        return revalidated(Response(_movie_layout(lang), content_type="text/xml; charset=utf-8"))
    translated = _FILES / "spimg" / lang / name  # the prize of Victini's game: the archive's picture is Japanese everywhere
    if folder.endswith("/spimg") and name.startswith("tokubetsunnahome_") and translated.is_file():
        return serve_file(translated)
    if folder.endswith("/spimg") and name in _PICTURES:
        return serve_file(_pdw_dir("ja") / "spimg" / name)
    return None
