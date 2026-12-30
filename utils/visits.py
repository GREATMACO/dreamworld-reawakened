"""Visiting other players' islands."""
from game_sync_server.entralinked.utility.db_manager import db
from utils import save_data
from utils.account_manager import accounts
from utils.blocks import blocks
from utils.models import Member
from utils.pals import are_game_pals

FRIEND_WATERINGS_PER_DAY = 20


def can_see(viewer: str, other: str) -> bool:
    """Return whether the player `viewer` can see and visit `other`'s island."""
    if other == viewer or not db.read(other, "sleeping_pokemon"):
        return False
    owner = accounts.get_gscd_owner(other)
    account = accounts.get_account_by_username(owner)
    if not account:
        return False
    viewer_owner = accounts.get_gscd_owner(viewer)
    if owner == viewer_owner:
        return True
    if blocks.between(viewer_owner, owner):
        return False
    viewer_account = accounts.get_account_by_username(viewer_owner)
    # The profile setting decides who can visit, and the stricter of the two players'
    # settings applies to both. "friends" (Just Friends) lets Game Pals in.
    if not viewer_account:
        return False
    settings = {account["pgl_privacy"], viewer_account["pgl_privacy"]}
    return settings == {"everyone"} or ("friends" in settings and "nobody" not in settings and are_game_pals(viewer, other))


def visible_players(gscd: str | None = None) -> list[str]:
    """Return the Game Sync ID of every other player `gscd` can see and visit."""
    center = save_data.require_gscd(gscd)
    viewer = save_data.get_current_gscd()
    left_out = {center, viewer}
    # around a friend's island the map is the friend's, but only with players the visitor can see too
    return [other for other in db.get_all_gscds() if other not in left_out and can_see(center, other)
            and (not viewer or can_see(viewer, other))]


def neighbors(gscd: str | None = None) -> list[Member]:
    """Return the players for the map around `gscd`'s island: Game Pals first, then the most recently active.

    pdw_world.swf only shows the first 4 or 5 of them.
    """
    viewer = save_data.get_current_gscd()
    members = [(are_game_pals(viewer, other), save_data.read_member(other)) for other in visible_players(gscd)]
    # set at every tuck-in and every Dream World session
    members.sort(key=lambda entry: (entry[0], entry[1].get("last_started_at_timezone") or 0), reverse=True)
    return [member for _, member in members]


def find_player(member_savedata_id: int, gscd: str | None = None) -> str:
    """Return the Game Sync ID of the player with this member_savedata_id.

    Raise ValueError if no player has it, or if it belongs to someone the player can't
    visit. The player's own id is always allowed.
    """
    me = save_data.require_gscd(gscd)
    other = db.find_gscd(member_savedata_id)
    if other is None or (other != me and not can_see(me, other)):
        raise save_data.Refused(f"No visible player with member_savedata_id {member_savedata_id}")
    return other


def friend_waterings_left(gscd: str | None = None) -> int:
    """How many times the player can still water other players' gardens today."""
    member = save_data.read_member(gscd)
    if member.get("friend_waterings_date") != save_data.today_jst_str():
        return FRIEND_WATERINGS_PER_DAY
    return member.get("friend_waterings_left", FRIEND_WATERINGS_PER_DAY)


def use_friend_watering(gscd: str | None = None) -> int:
    """Use up one of today's waterings and return how many are left.

    Raise ValueError, and use nothing, if none are left.
    """
    today = save_data.today_jst_str()

    def use(member: Member) -> None:
        left = member.get("friend_waterings_left", FRIEND_WATERINGS_PER_DAY)
        if member.get("friend_waterings_date") != today:
            left = FRIEND_WATERINGS_PER_DAY
        if left <= 0:
            raise ValueError("No waterings left today")
        member["friend_waterings_left"] = left - 1
        member["friend_waterings_date"] = today

    return save_data.change_member(use, save_data.require_gscd(gscd))["friend_waterings_left"]
