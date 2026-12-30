"""The Flask app.

It serves the ?p=<endpoint> API (api/routes.py), Trainer Club sign-up
(api/signup.py), and the mirrored site assets with their patches (utils/assets.py).
"""
import atexit
import functools
import json
import logging
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from flask import Blueprint, Flask, Response, current_app, jsonify, redirect, request, session
from werkzeug.wrappers import Response as WerkzeugResponse

import config
from api import pgl_top
from api.dls import dls
from api.routes import HANDLERS, Query, load_handlers
from api.signup import signup
from config import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES, get_secret_key
from game_sync_server.entralinked.utility.db_manager import db
from utils import save_data
from utils.account_manager import accounts
from utils.assets import find_page, not_found, path_inside, resolve_static, revalidated, serve_file, site_dir
from utils.auth import REMEMBER_SECONDS, drop_stale_session, log_out
from utils.blocks import blocks
from utils.mail import mails
from utils.display import display_js, options_page
from utils.language import LANGUAGE_COOKIE, current_language
from utils.patching import SWF_PATHS, get_patched_swf
from utils.patching.substitutions import RUFFLE_VERSION
from utils.promotions import promotion_file
from utils.special_home import special_home_file

# Copied from a real pdw1.pokemon-gl.com /api/ response
NO_CACHE_HEADERS = {
    "Expires": "Thu, 19 Nov 1981 08:52:00 GMT",
    "Cache-Control": "no-store, no-cache, must-revalidate, post-check=0, pre-check=0",
    "Pragma": "no-cache",
}

site = Blueprint("site", __name__)

# These log a browser in, or link or look up a Game Sync ID. A reverse proxy can only filter them by the query string, so a POST
# body may not select them: `?p=` in the URL must name them.
QUERY_ONLY_APIS = frozenset({
    "pgl.top.login",
    "pgl.member.profile.init_create",
    "pgl.member.profile.init_create_confirm",
    "pgl.member.profile.gsid_create",
    "pgl.member.profile.rom_check",
})


def _left_to_the_companion(api_name: str | None, query: Query) -> bool:
    """With a companion service (ACCOUNT_PAGE) this site checks no passwords and links nothing.

    Refused here as well as in the proxy: a proxy's query filter does not see a query it cannot parse.
    """
    if not config.ACCOUNT_PAGE or api_name not in QUERY_ONLY_APIS:
        return False
    return api_name != "pgl.top.login" or "password_token" not in query


# ---------------
# Before every request
# ---------------

@site.before_app_request
def rewrite_incoming_path() -> WerkzeugResponse | None:
    """Enforce a trailing slash on paths that map to a site directory."""
    path = request.path
    if path.endswith("/"):
        return None
    for lang in (current_language(), DEFAULT_LANGUAGE):  # find_page() looks in both
        site_path = path_inside(site_dir(lang), path.lstrip("/"))
        if site_path and site_path.is_dir():
            return redirect(f"{path}/", 301)
    return None


# ---------------
# The ?p=<endpoint> API
# ---------------

# The Promotions page can be read without a login.
_PUBLIC_CALLS = {"pdw.campaign.campaign_list", "pdw.campaign.campaign_detail"}


def _logged_out(api_name: str | None) -> bool:
    """Whether a Dream World call comes from a browser that is no longer logged in (logged out in another tab, new password)."""
    return (api_name or "").startswith("pdw.") and api_name not in _PUBLIC_CALLS and not {"username", "gscd"} & session.keys()


# The calls that open another screen of the Dream World. Leaving, waking the Pokémon and the Tree of Dreams are not among them.
_PLAY_CALLS = {"pdw.dreamland.top", "pdw.home.my_island", "pdw.home.my_island_area", "pdw.home.my_bridge",
               "pdw.home.friend_island", "pdw.home.friend_island_area",
               "pdw.dreamland.campaign_island_top", "pdw.home.campaign_island_list", "pdw.home.campaign_island_bridge"}


def _play_time_over(api_name: str | None) -> bool:
    """Whether the call would go on playing after the play time. The SWFs count the time too, but only the page's own."""
    return api_name in _PLAY_CALLS and not pgl_top.DISABLE_PLAY_TIME_LIMIT and save_data.is_play_time_over()


def _params(data: str) -> Query:
    return {name: values[0] for name, values in parse_qs(data, strict_parsing=True).items()}


def _call_api(method: str, query: Query) -> Response:
    drop_stale_session()
    api_name = query.get("p")
    if _left_to_the_companion(api_name, query):
        return Response("{}", status=403, content_type="application/json; charset=utf-8")
    logged_query = {name: "***" if "password" in name else value for name, value in query.items()}
    current_app.logger.info("API %s: %s %s", method, api_name, logged_query)

    handler = HANDLERS[method].get(api_name or "")
    if handler is None:
        current_app.logger.warning("Unknown API: %s %s", method, api_name)
        return Response("{}", status=501, content_type="application/json; charset=utf-8")

    if _logged_out(api_name):
        # bfp.common.Connection opens /error/logout_error/ for this; the header does it for the SWFs with an older one
        answer = {"error": {"code": 403, "details": {"is_session_timeout": "1"}}}
        return Response(json.dumps(answer), content_type="application/json; charset=utf-8",
                        headers={**NO_CACHE_HEADERS, "X-Logged-Out": "1"})

    if _play_time_over(api_name):
        # what the original server answered: bfp.common.Connection leaves the Dream World; the header is for the older ones
        answer = {"error": {"code": 403, "details": {"is_pdw_timeout": 1}}}
        return Response(json.dumps(answer), content_type="application/json; charset=utf-8",
                        headers={**NO_CACHE_HEADERS, "X-Time-Over": "1"})

    return Response(json.dumps(handler(query)), content_type="application/json; charset=utf-8", headers=NO_CACHE_HEADERS)


# What the handlers raise for a missing or unusable parameter. The traceback is logged, so a bug of our own that raises one of
# these still shows.
_BAD_INPUT = (KeyError, ValueError, OverflowError)


def _bad_input_is_400(route: Callable[[], Response]) -> Callable[[], Response]:
    @functools.wraps(route)
    def checked() -> Response:
        try:
            return route()
        except save_data.Refused as refusal:
            current_app.logger.info("Refused %s request: %s", request.method, refusal)
            return Response(status=400)
        except _BAD_INPUT:
            current_app.logger.warning("Bad %s request", request.method, exc_info=True)
            return Response(status=400)  # no body: "{}" is what a call that worked answers
    return checked


@site.get("/api/")
@_bad_input_is_400
def api_get() -> Response:
    """Handle an API call with its parameters in the query string."""
    return _call_api("GET", _params(request.query_string.decode()))


@site.post("/api/")
@_bad_input_is_400
def api_post() -> Response:
    """Handle an API call with parameters in the query string and the form body."""
    url_query = _params(request.query_string.decode())
    query = {**url_query, **_params(request.get_data(as_text=True))}
    if query.get("p") in QUERY_ONLY_APIS and url_query.get("p") != query["p"]:
        return Response("{}", status=403, content_type="application/json; charset=utf-8")
    return _call_api("POST", query)


# ---------------
# Language links
# ---------------

LANGUAGE_COOKIE_MAX_AGE = 365 * 24 * 60 * 60  # a year


@site.get("/language/<lang>")
def choose_language(lang: str) -> Response | WerkzeugResponse:
    """Remember the visitor's site language and go back to the page they were on.

    It only goes back to a page on this site. Otherwise it goes to the front page.
    """
    if lang not in SUPPORTED_LANGUAGES:
        return not_found(request.path)
    referrer = urlsplit(request.referrer or "")
    back = "/"
    if referrer.netloc == request.host:
        back = "/" + referrer.path.lstrip("/\\") + (f"?{referrer.query}" if referrer.query else "")
    response = redirect(back)
    response.set_cookie(LANGUAGE_COOKIE, lang, max_age=LANGUAGE_COOKIE_MAX_AGE, samesite="Lax",
                        secure=request.is_secure)
    return response


# ---------------
# Ruffle, for browsers without its extension
# ---------------

RUFFLE_DIR = config.ROOT_DIR / "vendor" / "ruffle"


@site.get(f"/ruffle/{RUFFLE_VERSION}/<name>")
def ruffle_file(name: str) -> Response:
    """Serve a file of the Flash player. They are stored compressed only: 3.5 instead of 14 MB for a phone."""
    encoding, ending = ("br", ".br") if request.accept_encodings["br"] else ("gzip", ".gz")
    if name in ("LICENSE_MIT", "LICENSE_APACHE"):
        return Response((RUFFLE_DIR / name).read_bytes(), content_type="text/plain; charset=utf-8")
    file_path = path_inside(RUFFLE_DIR, name + ending)
    if not file_path or not file_path.is_file():
        return not_found(request.path)
    content_type = "application/wasm" if name.endswith(".wasm") else "text/javascript; charset=utf-8"
    return Response(file_path.read_bytes(), content_type=content_type, headers={
        "Content-Encoding": encoding, "Vary": "Accept-Encoding",
        "Cache-Control": "public, max-age=31536000, immutable",  # the version is in the path
    })


# ---------------
# Site files
# ---------------

@site.get("/options")
def display_options() -> Response:
    """Our settings page for the optional extras (utils/display.py)."""
    response = Response(options_page(current_language()), content_type="text/html; charset=utf-8")
    response.vary.add("Cookie")
    return revalidated(response)


@site.get("/dsd-display.js")
def display_script() -> Response:
    """Applies the player's choice from the settings page."""
    response = Response(display_js(current_language()), content_type="text/javascript; charset=utf-8")
    response.vary.add("Cookie")
    return revalidated(response)


@site.route("/swf/json/battledata.json")
@site.route("/swf/json/battledata_<lang>.json")
def battle_ticker(lang: str = "ja") -> Response:
    """The recent Battle Competition matches on the maps. There is no data for them, so the list is empty."""
    return jsonify(battle_history_list=[])


@site.route("/", defaults={"path": ""})
@site.route("/<path:path>")
def catch_all(path: str) -> Response | WerkzeugResponse:
    """Serve a patched SWF, a site directory's page, or a static asset for any other path."""
    if not path and request.args.get("p") == "logout":  # the site's "Log Out" button
        log_out()
        return redirect("/")

    path = path.split("&")[0]
    full_path = f"/{path}"

    # return patched SWFs from our cache
    filename = Path(path).name
    if filename in SWF_PATHS:
        return revalidated(Response(get_patched_swf(filename), content_type="application/x-shockwave-flash"))

    special = special_home_file(full_path) or promotion_file(full_path)
    if special:
        return special

    page = find_page(path)
    if page:
        return serve_file(page)

    # static asset
    found = resolve_static(full_path)
    if found is None:
        return not_found(full_path)
    file_path, per_visitor = found
    return serve_file(file_path, per_visitor=per_visitor)


# ---------------
# App
# ---------------

def create_app() -> Flask:
    """Create the Flask app."""
    load_handlers()
    blocks.create_table()
    mails.create_table()

    app = Flask(__name__)
    app.logger.setLevel(logging.DEBUG if logging.getLogger().isEnabledFor(logging.DEBUG) else logging.INFO)
    app.secret_key = get_secret_key()
    # the cookie is sent again when the session changes, so the flags have to be set here too
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=bool(config.ACCOUNT_PAGE))
    # Only a changed session is sent again: with an answer to every call, a slow one could bring back an older state of the island.
    app.config.update(PERMANENT_SESSION_LIFETIME=REMEMBER_SECONDS, SESSION_REFRESH_EACH_REQUEST=False)
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_BODY_BYTES
    app.register_blueprint(signup)
    app.register_blueprint(dls)
    app.register_blueprint(site)

    @app.after_request
    def upgrade_insecure_requests(response: Response) -> Response:
        # Force HTTPS everywhere.
        # Behind the HTTPS proxy the request arrives here as plain HTTP, so ACCOUNT_PAGE says so, as for the cookie.
        # The proxy widens frame-ancestors to the website; without it in here it would add none of its own.
        if request.is_secure or config.ACCOUNT_PAGE:
            response.headers["Content-Security-Policy"] = "upgrade-insecure-requests; frame-ancestors 'self'"
        return response

    @app.teardown_appcontext
    def close_connections(_exc: BaseException | None) -> None:
        # close the request thread's connections
        db.close()
        accounts.close()

    atexit.register(db.close)
    atexit.register(accounts.close)
    return app
