"""Serves and patches the mirrored site files in dreamworld_assets/."""
import logging
import mimetypes
import os
import re
from functools import lru_cache
from pathlib import Path

from flask import Response, current_app, request

from config import DEFAULT_LANGUAGE, ROOT_DIR, SUPPORTED_LANGUAGES
from utils.language import current_language
from utils.patching import apply_substitutions, drop_bitmap_caches, guard_gotos

logger = logging.getLogger(__name__)

ASSETS_DIR = ROOT_DIR / "dreamworld_assets"
SHARED_DIR = ASSETS_DIR / "shared.pokemon-gl.com"
HOST_MIRRORS = ("assets.pokemon.com", "www.pokemon.com")
_LANG_SEGMENT = re.compile(rf"/({'|'.join(SUPPORTED_LANGUAGES)})/")

# Text files get apply_substitutions before serving. Binary assets (images, fonts, etc.)
# are served as-is.
PATCHABLE_EXTENSIONS = {".js", ".html", ".css", ".php"}  # error.php is a plain page

FALLBACK_AVATAR = 2  # the first one the picker offers
MINI_GAMES_DIR = "/src/swf/pdw/assets/game/"
GEM_GAME = "game8.swf"


@lru_cache(maxsize=12)
def _guarded_mini_game(file_path: Path) -> bytes:
    """Return a mini game SWF without its needless gotoAndStop() calls. This takes up to a second, so it is kept."""
    data = file_path.read_bytes()
    try:
        data = guard_gotos(data)
        return drop_bitmap_caches(data) if file_path.name == GEM_GAME else data
    except (ValueError, IndexError, KeyError):  # the game still runs unpatched, only slower
        logger.exception("Could not patch %s", file_path.name)
        return data


_GUIDE = re.compile(rb'<li class="menu\d\d"><a href="/(support/faq/(\w\w)/\w+\.pdf)".*?</li>', re.DOTALL)
_GUIDES_SECTION = re.compile(rb'<dl class="supprot_comDl clear">(?:(?!</dl>).)*txtimg04\.gif.*?<div class="supprot_pdfBox clearfix">.*?</p>\s*</div>', re.DOTALL)


def _only_archived_guides(data: bytes) -> bytes:
    """Take the PDF guides that were not archived off the Support page, and the whole section if there are none."""
    left = 0

    def keep(match: re.Match[bytes]) -> bytes:
        nonlocal left
        is_there = (site_dir(match[2].decode()) / match[1].decode()).is_file()
        left += is_there
        return match[0] if is_there else b""

    data, guides = _GUIDE.subn(keep, data)
    return _GUIDES_SECTION.sub(b"", data) if guides and not left else data


def read_and_patch(file_path: Path) -> bytes:
    """Return the file's contents, with the text or mini game patches applied if there are any for it."""
    if file_path.suffix.lower() == ".swf" and MINI_GAMES_DIR in file_path.as_posix():
        return _guarded_mini_game(file_path)

    data = file_path.read_bytes()

    if file_path.suffix.lower() in PATCHABLE_EXTENSIONS:
        data = _only_archived_guides(apply_substitutions(data, file_path.name))

    return data


# Pictures, sounds and fonts of the 2012 site never change.
UNCHANGING = "public, max-age=604800"  # a week


def revalidated(response: Response) -> Response:
    """Let the browser keep the response, but ask each time whether it is still the same one (304). A release counts at once."""
    response.headers.setdefault("Cache-Control", "no-cache")
    response.add_etag()
    return response.make_conditional(request)


def serve_file(file_path: Path, *, per_visitor: bool = False) -> Response:
    """Return a response with the patched file and a content type guessed from its name."""
    content_type = "text/html" if file_path.suffix.lower() == ".php" else mimetypes.guess_type(file_path)[0]
    response = Response(read_and_patch(file_path), content_type=content_type or "application/octet-stream")
    if per_visitor or file_path.suffix.lower() in PATCHABLE_EXTENSIONS:
        response.headers["Cache-Control"] = "private, no-cache"
        response.vary.add("Cookie")
        return revalidated(response)
    if file_path.suffix.lower() == ".swf":
        return revalidated(response)
    response.headers["Cache-Control"] = UNCHANGING
    return response


def site_dir(lang: str) -> Path:
    """Return the language's site mirror."""
    return ASSETS_DIR / f"{lang}.pokemon-gl.com"


def url_language(path: str) -> str | None:
    """Return the language of the first language folder in a URL path (like /it/), or None."""
    match = _LANG_SEGMENT.search(path)
    return match.group(1) if match else None


def not_found(path: str) -> Response:
    """Log and return a 404 response."""
    current_app.logger.info("404 %s", path)
    return Response("Error: Not found", status=404, content_type="text/html")


def path_inside(base: Path, relative: str) -> Path | None:
    """Return base / relative, or None if that would escape base (e.g. through ..)."""
    path = Path(os.path.normpath(base / relative))
    return path if path.is_relative_to(base) else None


def find_file(path: Path | None) -> Path | None:
    """Return path if it's a file, else a file in the same directory whose name matches ignoring case.

    Some files are cased differently on the backend vs. what the game requests.
    """
    if path is None:
        return None
    if path.is_file():
        return path
    if not path.parent.is_dir():
        return None

    name = path.name.lower()
    for candidate in path.parent.iterdir():
        if candidate.name.lower() == name and candidate.is_file():
            return candidate

    return None


def find_page(path: str) -> Path | None:
    """Return the HTML file of a site directory, or None.

    The archive lacks some pages in some languages, among them those for a login that expired and for a server error. The
    English one stands in for them; its scripts write their texts in the visitor's language.
    """
    for lang in dict.fromkeys((current_language(), DEFAULT_LANGUAGE)):
        page = path_inside(site_dir(lang), path)
        if page and page.is_dir():
            page = min(page.glob("*.html"), default=None)
        elif page and page.suffix.lower() not in (".html", ".php"):
            continue
        if page and page.is_file():
            return page
    return None


# Files the archive holds in the wrong language: the German Wi-Fi script is a copy of the Korean one.
_WRONG_LANGUAGE = {"wifi/assets/de/js/worldbattle.js": "wifi/assets/en/js/worldbattle.js"}


def resolve_static(path: str) -> tuple[Path, bool] | None:
    """Return the file for a static asset URL, and whether it depends on the visitor's language.

    Look in a host mirror, else a site mirror, else the shared directory. Return None
    if there's no such file.
    """
    relative = path.lstrip("/")
    if relative in _WRONG_LANGUAGE:
        relative = _WRONG_LANGUAGE[relative]
        path = f"/{relative}"
    # an account can carry an avatar whose picture was never archived (1 is the usual one): show one that was
    if re.fullmatch(r"profile/assets/images/avatar/\d+\.png", relative) and not (SHARED_DIR / relative).is_file():
        relative = f"profile/assets/images/avatar/{FALLBACK_AVATAR}.png"
        path = f"/{relative}"

    if relative.startswith(tuple(f"{host}/" for host in HOST_MIRRORS)):
        host_path = path_inside(ASSETS_DIR, relative)
        if host_path and host_path.is_file():
            return host_path, False
        if host_path and host_path.is_dir():
            return host_path / "index.html", False

    url_lang = url_language(path)
    site_path = find_file(path_inside(site_dir(url_lang or current_language()), relative))
    if site_path:
        return site_path, url_lang is None

    # the English Support page has its hover pictures outside its language folder
    if url_lang:
        site_path = find_file(path_inside(site_dir(url_lang), _LANG_SEGMENT.sub("/", relative)))
        if site_path:
            return site_path, False

    # the shared mirror has no language folders (e.g. /en/ -> /)
    shared_path = find_file(path_inside(SHARED_DIR, _LANG_SEGMENT.sub("/", relative)))
    return (shared_path, False) if shared_path else None
