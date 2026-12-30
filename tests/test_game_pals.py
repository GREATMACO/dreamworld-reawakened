"""Game Pals (both registered each other on the Pal Pad) and the "Just Friends" privacy setting."""
import pytest

from tests.test_blocks import block, map_of, no_blocks, rows, unblock  # noqa: F401  (no_blocks is an autouse fixture)
from tests.test_two_players import Player
from game_sync_server.entralinked.utility.db_manager import db
from game_sync_server.entralinked.utility.gsid_utility import gsid_to_gscd
from utils.account_manager import accounts

ASH, GARY, MISTY = 5001, 5002, 5003


def player(name: str, number: int, savedata_id: int) -> Player:
    made = Player(name, gsid_to_gscd(number), savedata_id)
    db.set_pal_pad(made.gscd, [])
    return made


@pytest.fixture
def pair():
    def empty() -> None:
        with accounts._conn as conn:
            for table in ("accounts", "account_gscds", "login_tokens"):
                conn.execute(f"DELETE FROM {table}")
        with db._conn as conn:  # these games must not stay on the other files' maps
            conn.execute("DELETE FROM pal_pad")
            for number in (ASH, GARY, MISTY):
                for table in ("player_saves", "garden_plots", "owned_decor"):
                    conn.execute(f"DELETE FROM {table} WHERE gscd = ?", (gsid_to_gscd(number),))

    empty()
    yield player("Ash", ASH, 8101), player("Gary", GARY, 8102)
    empty()


def register(who: Player, *numbers: int) -> None:
    db.set_pal_pad(who.gscd, list(numbers))


def pals(ash: Player, gary: Player) -> None:
    register(ash, GARY)
    register(gary, ASH)


def privacy(name: str, page: str = "everyone", rosters: str = "everyone") -> None:
    accounts.set_privacy(name, "pgl_privacy", page)
    accounts.set_privacy(name, "dw_privacy", rosters)


def roster(who: Player) -> list[str]:
    return rows(who, "friend_list")


def test_one_side_alone_shows_nothing(pair) -> None:
    ash, gary = pair
    register(ash, GARY)
    for me in pair:
        assert roster(me) == []
    assert ash.get("pgl.member.profile.my_profile")["friends_count"] == 0
    register(gary, ASH)
    assert roster(ash) == [str(gary.id)]
    assert roster(gary) == [str(ash.id)]
    entry = ash.get("pgl.member.profile.friend_list")["list"][0]
    assert entry["is_ds"] == 1
    assert ash.get("pgl.member.profile.my_profile")["friends_count"] == 1
    island = ash.get("pdw.home.my_island_area")["friend_list"]
    assert [(entry["member_savedata_id"], entry["is_ds"]) for entry in island if entry["member_savedata_id"] == gary.id] == [(gary.id, 1)]


def test_a_number_without_a_save_is_left_out(pair) -> None:
    ash, _gary = pair
    register(ash, 999999)
    assert roster(ash) == []


@pytest.mark.parametrize("who", ["Ash", "Gary"])
def test_blocked_game_pals_are_hidden(pair, who) -> None:
    ash, gary = pair
    pals(ash, gary)
    block(who, "Gary" if who == "Ash" else "Ash")
    assert roster(ash) == roster(gary) == []
    assert ash.get("pgl.member.profile.my_profile")["friends"] == []
    assert gary.id not in map_of(ash)
    unblock()
    assert roster(ash) == [str(gary.id)]


@pytest.mark.parametrize("setting", ["everyone", "friends", "nobody"])
def test_profile_and_island_follow_the_page_setting(pair, setting) -> None:
    ash, gary = pair
    privacy("Gary", page=setting)
    for registered, open_to_ash in ((False, setting == "everyone"), (True, setting != "nobody")):
        if registered:
            pals(ash, gary)
        for me, other in ((ash, gary), (gary, ash)):  # the stricter setting applies both ways
            assert me.refused("get", "pgl.member.profile.friend_profile", friend_member_savedata_id=other.id) != open_to_ash
            assert me.refused("get", "pdw.home.friend_island", friend_member_savedata_id=other.id) != open_to_ash
            assert (other.id in map_of(me)) == open_to_ash


@pytest.mark.parametrize("setting", ["friends", "nobody"])
def test_rosters_follow_the_roster_setting(pair, setting) -> None:
    ash, gary = pair
    misty = player("Misty", MISTY, 8103)
    register(gary, ASH, MISTY)
    register(misty, GARY)
    privacy("Gary", rosters=setting)

    def seen(me: Player) -> tuple[int, int]:
        return (me.get("pgl.member.profile.friend_friend_list", friend_member_savedata_id=gary.id)["cnt"],
                me.get("pgl.member.profile.friend_profile", friend_member_savedata_id=gary.id)["friends_count"])

    assert seen(ash) == (0, 0)  # Ash is not registered back yet
    assert seen(misty) == ((1, 1) if setting == "friends" else (0, 0))
    register(ash, GARY)
    assert seen(ash) == ((2, 2) if setting == "friends" else (0, 0))
    assert roster(gary) and ash.id != gary.id  # the owner always sees their own list


def test_the_map_around_a_friend_does_not_show_their_friends_only_pals(pair) -> None:
    ash, gary = pair
    misty = player("Misty", MISTY, 8103)
    register(gary, MISTY)
    register(misty, GARY)
    privacy("Misty", page="friends")
    assert misty.id in map_of(gary)
    assert misty.id not in map_of(ash, "pdw.home.friend_island_area", friend_member_savedata_id=gary.id)
