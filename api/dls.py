"""Download server for the Customize skins: POST /dls/download.

The Game Sync server of the game_sync_server submodule is not started here, so nothing answered the DS when it asked
dls1.nintendowifi.net for its C-Gear skin, Pokédex skin or Musical. The gifts service (Mystery Gift front of dls1) forwards
exactly those requests to this route.

Only the public skin files are served, read only: no token is checked (the console's token comes from AltWFC, which this
app does not know), the attr1 must name one of four DLC types, and `contents` must be a name from customize.json.
"""
import logging
import re
from functools import cache
from http import HTTPStatus

from flask import Blueprint, Response, request

from game_sync_server.entralinked.model.dlc.dlc import DlcList, dlc_list_string
from game_sync_server.entralinked.utility.url_encoded_form import decode_form

logger = logging.getLogger(__name__)

dls = Blueprint("dls", __name__)

# attr1 = "<type>_<language letter>", e.g. CGEAR2_S (Black 2 / White 2, Spanish)
_ATTR1 = re.compile(r"(CGEAR2?|ZUKAN|MUSICAL)_([JEFIGSK])")
_INDEX = re.compile(r"[0-9]{1,3}")
MAX_BODY = 4096


@cache
def dlc_list() -> DlcList:
    """Every skin file on disk that customize.json names (loaded once)."""
    return DlcList()


def _text(body: str) -> Response:
    return Response(body.encode("latin1"), mimetype="text/plain")


@dls.post("/dls/download")
def download() -> Response | tuple[str, int]:
    """Answer the DS: action list (the files of one type, language and id) or contents (one file)."""
    if request.content_length is not None and request.content_length > MAX_BODY:
        return "", HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    try:
        form = decode_form(request.get_data(as_text=True))
    except ValueError:
        return "", HTTPStatus.BAD_REQUEST

    match = _ATTR1.fullmatch(form.get("attr1", ""))
    if match is None:
        return "", HTTPStatus.BAD_REQUEST
    dlc_type, language = match.groups()
    action = form.get("action")

    if action == "list":
        attr2 = form.get("attr2") or ""
        if attr2 and _INDEX.fullmatch(attr2) is None:
            return "", HTTPStatus.BAD_REQUEST
        files = dlc_list().get_dlc_list(dlc_type, language, int(attr2) if attr2 else None)
        logger.info("DLS list %s_%s %s: %d file(s)", dlc_type, language, attr2 or "-", len(files))
        return _text(dlc_list_string(files))

    if action == "contents":
        dlc = dlc_list().get_dlc(dlc_type, form.get("contents"), language)
        if dlc is None:
            return "", HTTPStatus.NOT_FOUND
        logger.info("DLS contents %s_%s %s", dlc_type, language, dlc.name)
        return Response(dlc.path.read_bytes(), mimetype="application/x-dsdl",
                        headers={"Content-Disposition": f'attachment; filename="{dlc.name}"'})

    return "", HTTPStatus.BAD_REQUEST
