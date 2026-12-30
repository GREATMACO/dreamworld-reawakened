"""pgl.member.profile.*: avatar, privacy settings, Game Sync ID linking, and profile pages."""
import re
from itertools import chain
from typing import Literal

from flask import request, session

from api.pgl_top import last_up_time_text
from api.routes import Query, endpoint, query_id, query_int
from game_sync_server.entralinked.utility.db_manager import db
from utils import areas, pokemon, save_data, text
from utils.account_manager import accounts, privacy_level
from utils.blocks import blocks
from utils.constants import DEMO_AVATAR_ID, DreamPalStatus, PlayerStatus
from utils.language import game_language
from utils.messages import message
from utils.models import PRIVACY_LEVELS, Member
from utils.pals import are_game_pals, game_pals

GSCD_LENGTH = 10
MAX_LINKED_GSCDS = 4  # one for each of Black, White, Black 2 and White 2
MAX_BATTLE_VIDEOS = 6  # two rows on My Page

EVERYONE = PRIVACY_LEVELS.index("everyone")
NOBODY = PRIVACY_LEVELS.index("nobody")
FRIENDS = PRIVACY_LEVELS.index("friends")

# The avatar picker offers these avator_id values. New accounts could pick ids up to 200.
AVATAR_IDS = tuple(chain(
    range(2, 5), range(30, 34), [35, 37, 78], range(149, 159), range(184, 201),
    range(651, 856), range(859, 868), range(901, 908), range(911, 916), [920, 1025],
))


def _field_error(field: str, message_id: str, **values: object) -> dict:
    """Return the response that makes the form show a message next to `field`."""
    return {"error": {"details": {field: message(message_id, **values)}}}


@endpoint("pgl.member.profile.friend_list")
def friend_list(query: Query) -> dict:
    """Return a page of the player's Game Pals: both games have the other's friend code on the Pal Pad."""
    me = save_data.get_current_gscd() if session.get("gscd") else None
    return _roster(game_pals(me) if me else [], query, is_game_pal=True)


def _dream_pal_list(status: DreamPalStatus, query: Query, gscd: str | None = None) -> dict:
    """Return a page of players the player has `status` with.

    sort 2 orders them by name and dir 1 reverses the order.
    """
    me = save_data.resolve_gscd(gscd)
    return _roster(db.dream_pals(me, status) if me else [], query)


def _roster(gscds: list[str], query: Query, is_game_pal: bool = False) -> dict:
    """Return a page of a pal list, without the players blocked with the viewer."""
    others = [save_data.read_member(other) for other in gscds
              if not blocks.between(session.get("username"), accounts.get_gscd_owner(other))]
    if query_int(query, "sort", 1) == 2:
        others.sort(key=lambda member: (member.get("pgl_name") or "").casefold())
    if query_int(query, "dir", 0) == 1:
        others.reverse()
    offset = query_int(query, "offset", 0)
    page = others[offset:offset + query_int(query, "rowcount", 5)]
    return {
        "list": [{
            "avator_id":          member.get("avator_id"),
            "pgl_name":           member.get("pgl_name"),
            "member_savedata_id": str(member.get("member_savedata_id")),
            "disable_flag":       str(member.get("disable_flag") or 0),
            "is_ds":              int(is_game_pal),
            "country_code":       areas.country_code(member.get("country_id")),
        } for member in page],
        "cnt": len(others),
    }


@endpoint("pgl.member.profile.pdw_friend_list")
def pdw_friend_list(query: Query) -> dict:
    """Return a page of the player's Dream Pals."""
    return _dream_pal_list(DreamPalStatus.PALS, query)


@endpoint("pgl.member.profile.pdw_friend_requesting_list")
def pdw_friend_requesting_list(query: Query) -> dict:
    """Return a page of the players the player sent a Dream Pal request to."""
    return _dream_pal_list(DreamPalStatus.REQUESTING, query)


@endpoint("pgl.member.profile.pdw_friend_requested_list")
def pdw_friend_requested_list(query: Query) -> dict:
    """Return a page of the players who sent the player a Dream Pal request."""
    return _dream_pal_list(DreamPalStatus.REQUESTED, query)


def _remove_dream_pal(query: Query, status: DreamPalStatus) -> dict:
    """End the player's `status` relationship with the player in friend_member_savedata_id."""
    me = save_data.require_gscd()
    other = db.find_gscd(int(query["friend_member_savedata_id"]))
    if other is None or db.dream_pal_status(me, other) != status:
        raise ValueError(f"No {status.name} relationship with {query['friend_member_savedata_id']}")
    db.remove_dream_pal(me, other)
    return {}


@endpoint("pgl.member.profile.pdw_friend_delete", methods=("POST",))
def pdw_friend_delete(query: Query) -> dict:
    """Delete one of the player's Dream Pals."""
    return _remove_dream_pal(query, DreamPalStatus.PALS)


@endpoint("pgl.member.profile.pdw_friend_requesting_discard", methods=("POST",))
def pdw_friend_requesting_discard(query: Query) -> dict:
    """Cancel a Dream Pal request the player sent."""
    return _remove_dream_pal(query, DreamPalStatus.REQUESTING)


@endpoint("pgl.member.profile.init_create_confirm")
def init_create_confirm(query: Query) -> dict:
    """Validate the sign-up form before init_create."""
    gscd = query.get("gscd", "").strip()

    if gscd and len(gscd) != GSCD_LENGTH:
        return _field_error("gscd", "bad_gscd_length", length=GSCD_LENGTH)

    return {}


@endpoint("pgl.member.profile.my_pdw_profile_by_pgl")
def my_pdw_profile(_query: Query) -> dict:
    """Return the player's Dream World profile with their island and tucked-in Pokémon.

    An account without a game has neither, but My Page needs the list.
    """
    if not session.get("gscd"):
        return {"encount_pokemons": []}
    return _pdw_profile(session["gscd"])


def _pdw_profile(gscd: str) -> dict:
    """Return a player's Dream World profile."""
    member = save_data.read_member(gscd)
    sleeper = pokemon.get_sleeper(gscd)
    profile = {
        "island_id":        member["island_id"],
        "experiment_point": member["experiment_point"],
        "encount_pokemons": []
    }
    if not save_data.is_dreaming(gscd):
        return {**profile, **dict.fromkeys(("pokemon_name", "pokemon_nickname", "level", "sex_id", "pokemon_no",
                                            "form_no", "oyaname", "type1", "type2", "personality", "shiny"))}
    return {
        **profile,
        "pokemon_name":     text.lookup_str("pokemon", member["pokemon_no"], game_language(member.get("langcode"))),
        "pokemon_nickname": sleeper.get("pokemon_nickname"),
        "level":            sleeper.get("level"),
        "sex_id":           sleeper.get("sex"),
        "pokemon_no":       member["pokemon_no"],
        "form_no":          member["form_no"],
        "oyaname":          sleeper.get("oyaname"),
        "type1":            text.lookup_str("type", member["type1"]),
        "type2":            text.lookup_str("type", member["type2"]),
        "personality":      text.lookup_str("nature", sleeper.get("personality")),
        "shiny":            pokemon.shows_shiny(sleeper.get("is_shiny", False))
    }


def _demo_profile() -> dict:
    """The profile of a demo player, who has an account but no Game Sync ID."""
    account = accounts.get_account_by_username(session.get("username"))
    return {
        "avator_id":            DEMO_AVATAR_ID,
        "pgl_name":             account["username"] if account else "",
        "country_name":         text.lookup_str("country", account["country"] if account else None),
        "rom_name":             "",
        "rom_id":               "",
        "trial_flag":           "1",
        "player_badge_num":     0,
        "langcode":             None,
        "trainer_name":         "",
        "playtime":             "",
        "disclosure_flag":      0,
        "list_disclosure_flag": 0,
        "friends":              [],
        "friends_count":        0,
        "medals":               [],
    }


@endpoint("pgl.member.profile.my_profile")
def my_profile(_query: Query) -> dict:
    """Return the player's PGL profile page."""
    if not session.get("gscd"):
        return _demo_profile()
    return _profile(session["gscd"], session.get("username"))


def _profile(gscd: str, username: str | None) -> dict:
    """Return the PGL profile page of the game `gscd`."""
    player_data = save_data.read_player_data(gscd)
    member = player_data["member"]
    game_sync = save_data.read_game_sync(gscd)
    account = accounts.get_account_by_username(username)
    country_id = account["country"] if account else None
    roster = _roster(game_pals(gscd) if _roster_shown(gscd, username) else [], {"sort": "2"}, is_game_pal=True)

    return {
        "avator_id":            member["avator_id"],
        "pgl_name":             member["pgl_name"],
        "country_name":         text.lookup_str("country", country_id),
        "rom_name":             text.lookup_str("game", member["rom_id"]),
        "rom_id":               str(member["rom_id"]),
        "trial_flag":           str(member["trial_flag"]),
        "player_badge_num":     member["player_badge_num"],
        "langcode":             member["langcode"],
        "trainer_name":         member["player_name"],
        "playtime":             f"{game_sync['hours_played']:02}:{game_sync['minutes_played']:02}",
        "disclosure_flag":      privacy_level(account["pgl_privacy"] if account else None),
        "list_disclosure_flag": privacy_level(account["dw_privacy"] if account else None),
        "friends":              roster["list"],
        "friends_count":        roster["cnt"],
        "medals":               save_data.read_medals(gscd),
    }


def _page_level(username: str | None, has_game: bool = True) -> int:
    """Return how strict the My Page privacy setting of the account `username` is.

    Demo players always return "Nobody".
    """
    account = accounts.get_account_by_username(username)
    return privacy_level(account["pgl_privacy"]) if account and has_game else NOBODY


def _viewable_player(query: Query) -> tuple[str, str] | None:
    """Return the Game Sync ID and owner of the player in friend_member_savedata_id."""
    viewer = session.get("username")
    savedata_id = query.get("friend_member_savedata_id", "")
    other = db.find_gscd(int(savedata_id)) if savedata_id.isdigit() else None
    owner = accounts.get_gscd_owner(other) if other else None
    if not viewer or not other or not owner or blocks.between(viewer, owner):
        return None
    if owner == viewer:
        return other, owner
    strictness = max(_page_level(owner), _page_level(viewer, bool(session.get("gscd"))))
    if strictness == EVERYONE or (strictness == FRIENDS and are_game_pals(session.get("gscd"), other)):
        return other, owner
    return None


def _roster_shown(gscd: str, owner: str | None) -> bool:
    """Return whether the viewer may see the pal lists of the game `gscd`, by the owner's roster privacy setting."""
    if owner and owner == session.get("username"):
        return True
    account = accounts.get_account_by_username(owner)
    level = privacy_level(account["dw_privacy"]) if account else NOBODY
    return level == EVERYONE or (level == FRIENDS and are_game_pals(session.get("gscd"), gscd))


def _not_viewable() -> dict:
    """Return the `profile_not_visible` error."""
    return _field_error("friend_member_savedata_id", "profile_not_visible")


@endpoint("pgl.member.profile.friend_profile")
def friend_profile(query: Query) -> dict:
    """Return another player's PGL profile page."""
    player = _viewable_player(query)
    return _profile(*player) if player else _not_viewable()


@endpoint("pgl.member.profile.friend_pdw_profile_by_pgl")
def friend_pdw_profile(query: Query) -> dict:
    """Return another player's Dream World profile."""
    player = _viewable_player(query)
    return _pdw_profile(player[0]) if player else _not_viewable()


def _battle_videos(gscd: str | None) -> list[dict]:
    """Return a player's favorite Battle Video numbers as My Page lists them."""
    videos = save_data.read_player_data(gscd).get("battle_videos", []) if gscd else []
    return [{"video_code": code} for code in videos]


def _gbu_profile(gscd: str | None) -> dict:
    """Return the battle tab: only the Battle Video numbers, as Wi-Fi battles don't reach this server."""
    # {} is "There is no competition available"
    return {"worldbattle_history": [], "worldbattle_status": {}, "video_code": _battle_videos(gscd)}


@endpoint("pgl.member.profile.my_gbu_profile")
def my_gbu_profile(_query: Query) -> dict:
    """Return the battle tab of the player's own page."""
    return _gbu_profile(save_data.get_current_gscd())


@endpoint("pgl.member.profile.friend_gbu_profile")
def friend_gbu_profile(query: Query) -> dict:
    """Return the battle tab of another player's page."""
    player = _viewable_player(query)
    return _gbu_profile(player[0]) if player else _not_viewable()


@endpoint("pgl.member.profile.video_regist", methods=("POST",))
def video_register(query: Query) -> dict:
    """Add a favorite Battle Video number."""
    gscd = save_data.require_gscd()
    code = query.get("video_code", "")
    if not re.fullmatch(r"[0-9]{2}-[0-9]{5}-[0-9]{5}", code):
        return _field_error("video_code", "bad_video")
    full = False

    def add(player_data: dict) -> None:
        nonlocal full
        videos = player_data.setdefault("battle_videos", [])
        full = code not in videos and len(videos) >= MAX_BATTLE_VIDEOS
        if code not in videos and not full:
            videos.append(code)

    db.update(gscd, "player_data", add)
    return _field_error("video_code", "too_many_videos", count=MAX_BATTLE_VIDEOS) if full else {"video_code": _battle_videos(gscd)}


@endpoint("pgl.member.profile.video_delete", methods=("POST",))
def video_delete(query: Query) -> dict:
    """Remove a favorite Battle Video number."""
    gscd = save_data.require_gscd()

    def remove(player_data: dict) -> None:
        player_data["battle_videos"] = [code for code in player_data.get("battle_videos", []) if code != query.get("video_code")]

    db.update(gscd, "player_data", remove)
    return {"video_code": _battle_videos(gscd)}


@endpoint("pgl.member.profile.friend_block", methods=("POST",))
def friend_block(query: Query) -> dict:
    """The "Block" link of the pal lists. Unblocking is on the account page, as a blocked player leaves the lists."""
    # SameSite=Lax lets other hosts of the same domain through
    if request.headers.get("Sec-Fetch-Site") not in (None, "same-origin"):
        raise ValueError("Asked from another site")
    me = session.get("username")
    other = db.find_gscd(query_id(query, "friend_member_savedata_id") or 0)
    owner = accounts.get_gscd_owner(other) if other else None
    if not me or not owner or owner.casefold() == me.casefold():
        raise save_data.Refused("No such player to block")
    if query_int(query, "is_block", 1):
        blocks.add(me, owner, save_data.now_jst_str())
    else:
        blocks.remove(me, owner)
    return {}


@endpoint("pgl.member.profile.friend_friend_list")
def friend_friend_list(query: Query) -> dict:
    """Return a page of another player's Game Pals."""
    player = _viewable_player(query)
    if not player or not _roster_shown(*player):
        return {"list": [], "cnt": 0}
    return _roster(game_pals(player[0]), query, is_game_pal=True)


@endpoint("pgl.member.profile.friend_pdw_friend_list")
def friend_pdw_friend_list(query: Query) -> dict:
    """Return a page of another player's Dream Pals."""
    player = _viewable_player(query)
    if not player:
        return {"list": [], "cnt": 0}
    gscd, owner = player
    return _dream_pal_list(DreamPalStatus.PALS, query, gscd) if _roster_shown(gscd, owner) else {"list": [], "cnt": 0}


@endpoint("pgl.member.profile.my_state")
def my_state(_query: Query) -> dict:
    """Make the tucked-in Pokémon start dreaming."""
    save_data.set_play_status(PlayerStatus.DREAMING)
    return {}


@endpoint("pgl.member.profile.pdw_end_by_pgl")
def pdw_end_by_pgl(_query: Query) -> dict:
    """End the Dream World session so the Pokémon can be woken up."""
    save_data.set_play_status(PlayerStatus.WAKE_READY)
    return {}


@endpoint("pgl.member.profile.rom_check")
def rom_check(query: Query) -> dict:
    """Which game a Game Sync ID belongs to."""
    gscd = query.get("gscd", "").strip()
    if gscd and not db.gscd_exists(gscd):
        return _field_error("gscd", "gscd_not_found")
    return {"rom_id": save_data.read_member(gscd).get("rom_id") if gscd else None}


@endpoint("pgl.member.profile.avator_list", methods=("POST",))
def avatar_list(_query: Query) -> dict:
    """Return the avatars the picker offers."""
    return {"avator_list": [{"avator_id": avatar_id, "avator_name": text.lookup_str("avatar", avatar_id)}
                            for avatar_id in AVATAR_IDS]}


@endpoint("pgl.member.profile.avator_select", methods=("POST",))
def avatar_select(query: Query) -> dict:
    """Change the player's avatar."""
    avatar_id = int(query["avator_id"])
    if avatar_id not in AVATAR_IDS:
        raise ValueError(f"No avatar {avatar_id}")
    save_data.update_member({"avator_id": avatar_id})
    return {}


def _set_privacy(query: Query, flag: str, setting: Literal["pgl_privacy", "dw_privacy"]) -> dict:
    """Save a privacy setting to an account."""
    username = session.get("username")
    level = query_int(query, flag, -1)
    if not username or not session.get("gscd") or not 0 <= level < len(PRIVACY_LEVELS):
        raise ValueError(f"Can't set {flag} to {query.get(flag)!r}")
    accounts.set_privacy(username, setting, PRIVACY_LEVELS[level])
    return {}


@endpoint("pgl.member.profile.disclosure_switch", methods=("POST",))
def disclosure_switch(query: Query) -> dict:
    """Save who can see the player's profile page, which also decides who can visit their islands."""
    return _set_privacy(query, "disclosure_flag", "pgl_privacy")


@endpoint("pgl.member.profile.list_disclosure_switch", methods=("POST",))
def list_disclosure_switch(query: Query) -> dict:
    """Save who can see the player's Game Pal and Dream Pal rosters."""
    return _set_privacy(query, "list_disclosure_flag", "dw_privacy")


def _link_gscd(username: str, gscd: str) -> dict | None:
    """Link a Game Sync ID to the account.

    Return a field error if the Game Sync ID doesn't exist or is already linked to any
    account. Return None once it's linked.
    """
    if not db.gscd_exists(gscd):
        return _field_error("gscd", "gscd_not_found")

    owner = accounts.get_gscd_owner(gscd)
    if owner == username:
        return _field_error("gscd", "gscd_already_yours")
    if owner is not None:
        return _field_error("gscd", "gscd_already_taken")

    # the profile page shows one Game Sync ID per game
    linked = accounts.get_gscds_for_account(username)
    rom_id = save_data.read_member(gscd).get("rom_id")
    if len(linked) >= MAX_LINKED_GSCDS or any(save_data.read_member(other).get("rom_id") == rom_id for other in linked):
        return _field_error("gscd", "gscd_game_already_linked")

    accounts.link_gscd(username, gscd)
    # a save uploaded before the game was linked has records without a country
    db.set_record_upload_country(gscd, accounts.get_country_id(username))
    session.setdefault("gscd", gscd)

    linked_gscds = accounts.get_gscds_for_account(username)
    for linked_gscd in linked_gscds:
        save_data.update_member({"gsid_count": len(linked_gscds)}, linked_gscd)
    return None


@endpoint("pgl.member.profile.init_create", methods=("POST",))
def init_create(query: Query) -> dict:
    """Finish sign-up by linking a Game Sync ID (if given) and setting the PGL nickname."""
    gscd = query.get("gscd", "").strip()
    username = session.get("username")
    if not username:
        return {"flg": 0}

    if gscd:
        error = _link_gscd(username, gscd)
        if error:
            return error

    if session.get("gscd"):
        _set_up_member(username, session["gscd"])
    accounts.mark_registered(username)

    return {"flg": 2 if session.get("gscd") else 0}


def _set_up_member(username: str, gscd: str) -> None:
    """Give a newly linked Game Sync ID's save the account's PGL nickname and country."""
    changes: Member = {"pgl_name": username, "trial_flag": 0}
    country_id = accounts.get_country_id(username)
    if country_id is not None:
        changes["country_id"] = country_id
    save_data.update_member(changes, gscd)


@endpoint("pgl.member.profile.gsid_create", methods=("POST",))
def gsid_create(query: Query) -> dict:
    """Link another Game Sync ID to the account, from the profile page.

    A trial player becomes a full member.
    """
    username = session.get("username")
    if not username:
        return _field_error("gscd", "gscd_not_found")
    gscd = query.get("gscd", "").strip()
    error = _link_gscd(username, gscd)
    if error:
        return error
    _set_up_member(username, gscd)
    return {}


@endpoint("pgl.member.profile.gsid_list")
def gsid_list(_query: Query) -> dict:
    """List the account's Game Sync IDs."""
    username = session.get("username")
    if not username:
        return {"gsid_list": []}
    gsid_list = []
    for gscd in accounts.get_gscds_for_account(username):
        member = save_data.read_member(gscd)
        gsid_list.append({
            "gscd": gscd,
            "rom_id": member.get("rom_id"),
            "rom_name": text.lookup_str("game", member.get("rom_id")),
            "last_up_time": last_up_time_text(member),
        })
    return {"gsid_list": gsid_list}


@endpoint("pgl.member.profile.gsid_switch", methods=("POST",))
def gsid_switch(query: Query) -> dict:
    """Switch an account's active Game Sync ID."""
    username = session.get("username")
    gscd = query.get("gscd", "").strip()
    if not username or not accounts.set_active_gscd(username, gscd):
        return _field_error("gscd", "gscd_not_found")
    session["gscd"] = gscd
    return {}
