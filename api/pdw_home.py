"""pdw.home.*: the player's house and island (pdw_home.swf, pdw_room.swf, pdw_board.swf)."""
import hashlib
import time
from random import randint

from flask import session

from api import pgl_top
from api.pdw_dreamland import befriended_entry
from api.routes import Query, endpoint, query_id, query_int
from game_sync_server.entralinked.utility.db_manager import db
from utils import befriend, pokemon, promotions, save_data, text, visits
from utils.account_manager import accounts
from utils.constants import DREAMLAND_VISITS_PER_SESSION, SHARE_SHELF_ID, DreamPalStatus, PlayerStatus
from utils.decor import arranged_decor
from utils.language import current_language, game_language
from utils.messages import message
from utils.models import Member, SleepingPokemon
from utils.pals import are_game_pals
from utils.special_home import CAFE_ID, MOVIE_ID, cafe_name, movie_name

DAILY_BONUS_POINTS = 50
PAL_BONUS_POINTS = 30  # for each of the two, when they become Dream Pals
MAX_DREAM_PALS = 50  # Dream Pals and unanswered requests of one's own together
_MOVIE_GAME_WON = {hashlib.md5(text_.encode()).hexdigest() for text_ in ("1", "1null", "1undefined")}
_SENT_STATUS = 2  # status_type of the Friend Board's "already sent" tab (1: not sent yet)
_KEEP_SESSION = "dsd_keep"  # session key: befriend.dream_id() of the session our own reload must not reset


@endpoint("pdw.home.board_pokemon_list")
def board_pokemon_list(query: Query) -> dict:
    """Return a page of the Friend Board."""
    entries = befriend.board(sent=query_int(query, "status_type", 1) == _SENT_STATUS)
    offset = max(0, query_int(query, "offset", 0))
    page = entries[offset:offset + max(0, query_int(query, "rowcount", befriend.MAX_WAITING))]
    return {
        "total_count":  len(entries),
        "pokemon_list": [{**befriended_entry(entry), "is_selected": int(selected)} for entry, selected in page],
    }


@endpoint("pdw.home.board_pokemon_selects", methods=("POST",))
def board_pokemon_selects(query: Query) -> dict:
    """Choose the Friend Board Pokémon to take to the game (get_pokemon_id[N] params)."""
    names = [name for name in query if name.startswith("get_pokemon_id[")]
    ids = [get_pokemon_id for name in names if (get_pokemon_id := query_id(query, name)) is not None]
    if len(ids) != len(names) or not befriend.select(ids):
        return {"error": {"code": 400, "details": {"board_pokemon_selects": message("bad_selection")}}}
    return {}


def _footprint(island_gscd: str, row: dict) -> dict:
    """Return a visitor's footprint data."""
    visitor = save_data.read_member(row["visitor_gscd"])
    pkmn = pokemon.get_sleeper(row["visitor_gscd"])
    status = db.dream_pal_status(island_gscd, row["visitor_gscd"])
    return {
        "visitor_member_savedata_id": visitor.get("member_savedata_id"),
        "member_id":        visitor.get("member_id"),
        "pgl_name":         visitor.get("pgl_name"),
        "player_name":      visitor.get("player_name"),
        "island_id":        visitor.get("island_id"),
        "country_id":       visitor.get("country_id"),
        "is_pdw":           int(status == DreamPalStatus.PALS),
        "is_gts":           0,
        "is_ds":            0,
        # 1 shows the visitor's Dream Pal request, 2 that they're a Dream Pal
        "friend_type":      {DreamPalStatus.REQUESTED: 1, DreamPalStatus.PALS: 2}.get(status, 0),
        "updated_at":       row["visited_at"][:16],
        "exchange_flag":    row["swapped"],
        "water_flag":       row["watered"],
        "pokemon_no":       pkmn["pokemon_no"],
        "form_no":          pkmn.get("form_no", 0),
        "pokemon_name":     text.lookup_str("pokemon", pkmn["pokemon_no"], game_language(visitor.get("langcode"))),
        "pokemon_nickname": pkmn["pokemon_nickname"],
        "oyaname":          pkmn["oyaname"],
        "level":            pkmn["level"],
        "type1":            text.lookup_str("type", pkmn["type1"]),
        "type2":            text.lookup_str("type", pkmn["type2"]),
        "sex_id":           pkmn["sex"],
        "personality":      text.lookup_str("nature", pkmn["personality"]),
    }


@endpoint("pdw.home.footprint_list")
def footprint_list(query: Query) -> dict:
    """Return a page of the players who visited the player's island."""
    me = save_data.require_gscd()
    rows = [row for row in db.footprints(me) if visits.can_see(me, row["visitor_gscd"])]
    offset = query_int(query, "offset", 0)
    page = rows[offset:offset + query_int(query, "rowcount", 12)]
    return {"list": [_footprint(me, row) for row in page], "cnt": len(rows)}


def _island_pokemon(pkmn: SleepingPokemon, langcode: int | None) -> dict:
    """A tucked-in Pokémon."""
    return {
        **pkmn,
        "pokemon_name": text.lookup_str("pokemon", pkmn["pokemon_no"], game_language(langcode)),
        "type1":        text.lookup_str("type", pkmn["type1"]),
        "type2":        text.lookup_str("type", pkmn["type2"]),
        "personality":  text.lookup_str("nature", pkmn["personality"]),
        "ball_name":    text.lookup_str("ball", pkmn["ball_name"]),
        "shiny":        pokemon.shows_shiny(pkmn.get("is_shiny", False)),
    }


@endpoint("pdw.home.my_island")
def my_island(_query: Query) -> dict:
    """Return the player's island data."""
    member = save_data.read_member()
    return {
        "pokemon":                _island_pokemon(pokemon.get_sleeper(), member.get("langcode")),
        "island_id":              member["island_id"],
        "point":                  0,
        "trial_flag":             0,
        "arranged_interior_list": arranged_decor(),
        "requested_flag":         False,
        "shelf_id":               member["shelf_id"],
        "item_deleted_flag":      member.get("item_deleted_flag", 0),
    }


def _map_island(member: Member, is_dream_pal: bool) -> dict:
    """Return another player's island."""
    return {
        "pgl_name":           member.get("pgl_name"),
        "member_id":          member.get("member_id"),
        "member_savedata_id": member.get("member_savedata_id"),
        "island_id":          member.get("island_id"),
        "country_id":         member.get("country_id"),
        "is_ds":              int(are_game_pals(save_data.get_current_gscd(), db.find_gscd(member.get("member_savedata_id")))),
        "is_gts":             0,
        "is_pdw":             int(is_dream_pal),
    }


def _island_area(gscd: str) -> dict:
    """Return the map around a player's island."""
    pals = {save_data.read_member(pal)["member_savedata_id"] for pal in db.dream_pals(gscd, DreamPalStatus.PALS)}
    friends = [_map_island(member, member.get("member_savedata_id") in pals) for member in visits.neighbors(gscd)]
    return {"island_id": save_data.read_member(gscd)["island_id"], "friend_list": friends}


@endpoint("pdw.home.friend_list")
def friend_list(query: Query) -> dict:
    """Return a page of the Dream Pal list on the player's map.

    sort 1 orders them by how many days the player has visited them, 2 by name, and
    3 by region. dir 1 reverses the order.
    """
    me = save_data.require_gscd()
    visit_counts = db.dream_pal_visit_counts(me)
    # only pals who can be visited now, as on the map: visiting one who has woken up fails
    pals = [(save_data.read_member(pal), visit_counts[pal])
            for pal in db.dream_pals(me, DreamPalStatus.PALS) if visits.can_see(me, pal)]
    def by_name(pal: tuple[Member, int]) -> str:
        return (pal[0].get("pgl_name") or "").casefold()

    match query_int(query, "sort", 1):
        case 1:
            pals.sort(key=lambda pal: (pal[1], by_name(pal)))
        case 2:
            pals.sort(key=by_name)
        case 3:
            pals.sort(key=lambda pal: (pal[0].get("country_id") or 0, by_name(pal)))
    if query_int(query, "dir", 0) == 1:
        pals.reverse()
    offset = query_int(query, "offset", 0)
    page = pals[offset:offset + query_int(query, "rowcount", 11)]
    return {"list": [_map_island(member, True) for member, _ in page], "cnt": len(pals)}


@endpoint("pdw.home.my_island_area")
def my_island_area(_query: Query) -> dict:
    """Return the map around the player's own island."""
    return _island_area(save_data.require_gscd())


@endpoint("pdw.home.friend_island_area")
def friend_island_area(query: Query) -> dict:
    """Return the map around another player's island, which the player is visiting."""
    return _island_area(visits.find_player(int(query["friend_member_savedata_id"])))


@endpoint("pdw.home.friend_island")
def friend_island(query: Query) -> dict:
    """Return another player's island."""
    me = save_data.require_gscd()
    friend = visits.find_player(int(query["friend_member_savedata_id"]))
    member = save_data.read_member(friend)
    if friend != me:
        db.record_footprint(friend, me, save_data.now_jst_str())
    return {
        "pokemon":                _island_pokemon(pokemon.get_sleeper(), save_data.read_member(me).get("langcode")),
        "friend_pokemon":         _island_pokemon(pokemon.get_sleeper(friend), member.get("langcode")),
        "friend_status":          db.dream_pal_status(me, friend),
        "visit_count":            db.record_dream_pal_visit(me, friend, save_data.today_jst_str()),
        "island_id":              member["island_id"],
        "point":                  0,
        "trial_flag":             0,
        "arranged_interior_list": arranged_decor(friend),
        "requested_flag":         False,
        "shelf_id":               SHARE_SHELF_ID,
    }


@endpoint("pdw.home.campaign_island_list")
def campaign_island_list(_query: Query) -> dict:
    """Return the special homes on their own map ("Go to the special home.")."""
    return {"campaign_island_list": [
        {"campaign_island_id": CAFE_ID, "campaign_island_name": cafe_name(current_language())},
        {"campaign_island_id": MOVIE_ID, "campaign_island_name": movie_name(current_language())},
    ]}


@endpoint("pdw.home.campaign_island_bridge")
def campaign_island_bridge(query: Query) -> dict:
    """Show the rainbow to a special home's island. The one of the movie appears for Reshiram and Zekrom only."""
    if query_int(query, "campaign_island_id", CAFE_ID) == MOVIE_ID and not _dreams_of_the_movie():
        return {"error": {"code": 400, "details": {"campaign_island_bridge": promotions.words("need_dragon")}}}
    return {}


def _dreams_of_the_movie() -> bool:
    return pokemon.get_sleeper().get("pokemon_no") in (promotions.RESHIRAM, promotions.ZEKROM)


@endpoint("pdw.dreamland.campaign_island_game_clear", methods=("POST",))
def campaign_island_game_clear(query: Query) -> dict:
    """Victini's treasure box was opened (or not). A win opens the C-Gear skin of the tucked-in Pokémon on the Promotions page.

    `result` is md5(1 + token) for a win. The token is null here, which Flash adds as 0 or writes as "null".
    is_game picks the picture that is shown: 0 for a first win, 1 for the next ones.
    """
    won = query.get("result") in _MOVIE_GAME_WON and _dreams_of_the_movie()
    return {"is_game": int(promotions.add_movie_win(pokemon.get_sleeper()["pokemon_no"])) if won else 0}


def _send_request(other_id: str) -> bool | None:
    """Send a Dream Pal request and return whether the two players are now Dream Pals.

    None, changing nothing, if it would be one more than the player may have.
    """
    me = save_data.require_gscd()
    other = visits.find_player(int(other_id))
    status = db.dream_pal_status(me, other)
    if status in (DreamPalStatus.NONE, DreamPalStatus.REQUESTED) and sum(
            len(db.dream_pals(me, kind)) for kind in (DreamPalStatus.PALS, DreamPalStatus.REQUESTING)) >= MAX_DREAM_PALS:
        return None
    joined = db.request_dream_pal(me, other, save_data.now_jst_str())
    if joined and status == DreamPalStatus.REQUESTED:
        _award_pal_bonus(me, other)
        _award_pal_bonus(other, me)
    return joined


def _award_pal_bonus(gscd: str, pal: str) -> None:
    """Give the bonus for a new Dream Pal, once: ending the friendship and starting it again gives nothing."""
    pal_id = save_data.read_member(pal).get("member_savedata_id")
    first = False

    def mark(player_data: dict) -> None:
        nonlocal first
        known = player_data.setdefault("pal_bonus", [])
        first = pal_id not in known
        if first:
            known.append(pal_id)

    db.update(gscd, "player_data", mark)
    if first:
        save_data.award_points(PAL_BONUS_POINTS, gscd)


def _too_many_pals(call: str) -> dict:
    return {"error": {"code": 400, "details": {call: message("too_many_pals", count=MAX_DREAM_PALS)}}}


@endpoint("pdw.home.friend_request", methods=("POST",))
def friend_request(query: Query) -> dict:
    """Send a Dream Pal request to another player."""
    joined = _send_request(query["friend_member_savedata_id"])
    return _too_many_pals("friend_request") if joined is None else {"joined": int(joined)}


@endpoint("pdw.home.friend_accept", methods=("POST",))
def friend_accept(query: Query) -> dict:
    """Accept a Dream Pal request from another player."""
    joined = _send_request(query["visitor_member_savedata_id"])
    return _too_many_pals("friend_accept") if joined is None else {}


@endpoint("pdw.home.dsd_time")
def dsd_time(_query: Query) -> dict:
    """Seconds left of the current visit, for the optional clock (utils/display.py). None outside a visit."""
    return {"left": save_data.play_time_left()}


@endpoint("pdw.home.pdw_end")
def pdw_end(_query: Query) -> dict:
    """End the Dream World session so the Pokémon can be woken."""
    save_data.set_play_status(PlayerStatus.WAKE_READY)
    return {}


@endpoint("pdw.home.dsd_keep", methods=("POST",))
def dsd_keep(_query: Query) -> dict:
    """Called by the page just before its own reload (utils/patching/substitutions.py)."""
    session[_KEEP_SESSION] = befriend.dream_id()
    return {}


@endpoint("pdw.home.pdw_start", methods=("POST",))
def pdw_start(_query: Query) -> dict:
    """Start a Dream World session.

    The first session of the day (JST) for each account also gives the daily bonus.
    """
    timestamp = int(time.time())
    gscd = save_data.require_gscd()
    if not save_data.is_dreaming(gscd):
        raise ValueError("No Pokémon is dreaming")
    member = save_data.read_member(gscd)

    db.expire_stale(save_data.now_jst_str())
    state = "open" if pgl_top.DISABLE_PLAY_TIME_LIMIT else save_data.play_window_state(gscd)
    if state == "closed":
        raise ValueError("The Dream World is closed until the 20 hour wait is over")
    if state != "reenter":  # entering again inside the 1 hour window must not restart the clock
        save_data.record_session_start(timestamp)
    pokemon_name = text.lookup_str("pokemon", member["pokemon_no"], game_language(member.get("langcode")))
    update: Member = {"pokemon_name": pokemon_name}
    keep = session.pop(_KEEP_SESSION, None) == befriend.dream_id() and state == "reenter"
    if not keep:
        update.update(point=0, dreamland_visits_left=randint(*DREAMLAND_VISITS_PER_SESSION))
    if member.get("first_flag") == 0:
        update["first_flag"] = 1
    save_data.update_member(update)

    befriend.send_waiting()  # gifts of the Promotions page that came while no Pokémon was dreaming

    # after the reset above, so the bonus counts toward this session's points
    owner = accounts.get_gscd_owner(gscd)
    if owner and accounts.claim_daily_bonus(owner, save_data.today_jst_str()):
        save_data.award_points(DAILY_BONUS_POINTS, gscd)

    return {"started_at": timestamp}


@endpoint("pdw.home.pdw_timecheck", methods=("POST",))
def pdw_timecheck(_query: Query) -> dict:
    """Save how long is left before the next session can start.

    Once the 1 hour play window is over this fails, which the island answers with its time-is-up error dialog.
    """
    if not pgl_top.DISABLE_PLAY_TIME_LIMIT and save_data.play_window_state() == "closed":
        raise ValueError("The 1 hour play window is over")
    save_data.update_member({"nextstart_remaintime": save_data.get_nextstart_remaintime()})
    return {}


@endpoint("pdw.home.item_deleted_check", methods=("POST",))
def item_deleted_check(_query: Query) -> dict:
    """Shown once after Berries are converted to Dream Points (see pgl_top._check_item_deletion)."""
    exchange_point = save_data.read_member().get("item_deleted_point", 0)
    save_data.update_member({"item_deleted_flag": 0, "item_deleted_point": 0})
    return {"exchange_point": exchange_point}
