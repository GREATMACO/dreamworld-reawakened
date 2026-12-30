"""Blocked players: no friend request, profile view, island visit or map appearance, in both directions; unblock restores."""
import pytest

from tests.test_two_players import CHERI, CHESTO, Player, players  # noqa: F401  (players is a fixture)
from game_sync_server.entralinked.utility.db_manager import db
from utils.account_manager import accounts
from utils.blocks import blocks

PROFILE_CALLS = ("pgl.member.profile.friend_profile", "pgl.member.profile.friend_pdw_profile_by_pgl",
                 "pgl.member.profile.friend_gbu_profile")


@pytest.fixture(autouse=True)
def no_blocks():
    blocks.create_table()
    unblock()
    yield
    unblock()
    with db._conn as conn:  # the other test files use the same Game Sync IDs
        for table in ("dream_pals", "footprints"):
            conn.execute(f"DELETE FROM {table}")


def block(owner: str, blocked: str) -> None:
    """What the account page does."""
    with blocks._conn as conn:
        conn.execute("INSERT OR REPLACE INTO blocks VALUES (?, ?, '2026-12-30 12:00:00')", (owner, blocked))


def unblock() -> None:
    with blocks._conn as conn:
        conn.execute("DELETE FROM blocks")


def befriend(ash: Player, gary: Player) -> None:
    ash.post("pdw.home.friend_request", friend_member_savedata_id=gary.id)
    gary.post("pdw.home.friend_accept", visitor_member_savedata_id=ash.id)


def map_of(player: Player, call: str = "pdw.home.my_island_area", **params: object) -> list[int]:
    return [island["member_savedata_id"] for island in player.get(call, **params)["friend_list"]]


def rows(player: Player, call: str) -> list[str]:
    answer = player.get(f"pgl.member.profile.{call}")
    assert answer["cnt"] == len(answer["list"])
    return [entry["member_savedata_id"] for entry in answer["list"]]


# both directions: whoever blocked, neither side gets anything of the other
@pytest.fixture(params=["ash blocks gary", "gary blocks ash", "other case"])
def direction(request) -> str:
    return request.param


def apply(direction: str) -> None:
    owner, blocked = {"ash blocks gary": ("Ash", "Gary"), "gary blocks ash": ("Gary", "Ash"),
                      "other case": ("gARY", "aSH")}[direction]
    block(owner, blocked)


def test_no_request_and_no_accept(players, direction) -> None:  # noqa: F811
    ash, gary = players
    apply(direction)
    for me, other in ((ash, gary), (gary, ash)):
        assert me.refused("post", "pdw.home.friend_request", friend_member_savedata_id=other.id)
        assert me.refused("post", "pdw.home.friend_accept", visitor_member_savedata_id=other.id)
        assert rows(me, "pdw_friend_requesting_list") == rows(me, "pdw_friend_requested_list") == []
    unblock()
    befriend(ash, gary)
    assert rows(ash, "pdw_friend_list") == [str(gary.id)]


def test_a_pending_request_is_hidden_and_comes_back(players, direction) -> None:  # noqa: F811
    ash, gary = players
    ash.post("pdw.home.friend_request", friend_member_savedata_id=gary.id)
    apply(direction)
    assert rows(ash, "pdw_friend_requesting_list") == rows(gary, "pdw_friend_requested_list") == []
    assert gary.refused("post", "pdw.home.friend_accept", visitor_member_savedata_id=ash.id)
    unblock()
    assert rows(gary, "pdw_friend_requested_list") == [str(ash.id)]
    gary.post("pdw.home.friend_accept", visitor_member_savedata_id=ash.id)
    assert rows(gary, "pdw_friend_list") == [str(ash.id)]


def test_no_profile_view(players, direction) -> None:  # noqa: F811
    ash, gary = players
    apply(direction)
    for me, other in ((ash, gary), (gary, ash)):
        for call in PROFILE_CALLS:
            assert me.refused("get", call, friend_member_savedata_id=other.id), call
        assert me.get("pgl.member.profile.friend_pdw_friend_list", friend_member_savedata_id=other.id)["cnt"] == 0
    unblock()
    for call in PROFILE_CALLS:
        assert not ash.refused("get", call, friend_member_savedata_id=gary.id), call


def test_no_island_visit_of_any_kind(players, direction) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    ash.give(CHERI, 2)
    gary.give(CHESTO, 1)
    [slot] = ash.get("pdw.item.item_exhibit_update", item_id=CHERI, x=1, y=1)
    apply(direction)
    calls = (
        ("get", "pdw.home.friend_island", {"friend_member_savedata_id": ash.id}),
        ("get", "pdw.home.friend_island_area", {"friend_member_savedata_id": ash.id}),
        ("get", "pdw.croft.friend_croft_list", {"member_savedata_id": ash.id}),
        ("post", "pdw.croft.friend_kinomi_watering", {"member_savedata_id": ash.id, "my_croft_id": 1}),
        ("get", "pdw.item.friend_trade_list", {"other_member_savedata_id": ash.id}),
        ("get", "pdw.item.item_trade_update",
         {"other_member_id": ash.id, "other_material_id": slot["material_id"], "item_id": CHESTO}),
    )
    for method, name, params in calls:
        assert gary.refused(method, name, **params), name
    assert gary.has(CHESTO) == 1 and gary.has(CHERI) == 0  # a refused swap costs nothing
    assert ash.refused("get", "pdw.home.friend_island", friend_member_savedata_id=gary.id)
    assert ash.get("pdw.home.footprint_list")["cnt"] == 0
    unblock()
    for method, name, params in calls[:3] + calls[4:5]:
        assert not gary.refused(method, name, **params), name
    assert ash.get("pdw.home.footprint_list")["cnt"] == 1


def test_not_on_the_map_the_pal_list_or_the_tree(players, direction) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    gary.get("pdw.home.friend_island", friend_member_savedata_id=ash.id)
    apply(direction)
    for me, other in ((ash, gary), (gary, ash)):
        assert other.id not in map_of(me)
        assert me.get("pdw.home.friend_list")["cnt"] == 0
        assert me.get("pdw.dreamland.tree_top")["pokemon_list"] == []
        assert rows(me, "pdw_friend_list") == []
        assert me.get("pdw.home.footprint_list")["cnt"] == 0
    unblock()
    for me, other in ((ash, gary), (gary, ash)):
        assert other.id in map_of(me)
        assert me.get("pdw.home.friend_list")["cnt"] == 1
        assert rows(me, "pdw_friend_list") == [str(other.id)]  # they were never deleted
    assert ash.get("pdw.home.footprint_list")["cnt"] == 1


def test_not_on_a_third_players_island_map_or_pal_list(players) -> None:  # noqa: F811
    ash, gary = players
    misty = Player("Misty", "TWOPLAY003", 7003)
    befriend(misty, gary)
    block("Ash", "Gary")
    assert map_of(ash, "pdw.home.friend_island_area", friend_member_savedata_id=misty.id) == []
    assert map_of(gary, "pdw.home.friend_island_area", friend_member_savedata_id=misty.id) == []
    answer = ash.get("pgl.member.profile.friend_pdw_friend_list", friend_member_savedata_id=misty.id)
    assert answer == {"list": [], "cnt": 0}
    assert rows(misty, "pdw_friend_list") == [str(gary.id)]  # Misty blocked nobody
    unblock()
    assert gary.id in map_of(ash, "pdw.home.friend_island_area", friend_member_savedata_id=misty.id)
    assert ash.get("pgl.member.profile.friend_pdw_friend_list", friend_member_savedata_id=misty.id)["cnt"] == 1


def test_a_block_covers_every_game_of_the_account_and_only_that_account(players) -> None:  # noqa: F811
    ash, gary = players
    misty = Player("Misty", "TWOPLAY003", 7003)
    second = Player("Second", "TWOPLAY004", 7004)
    with accounts._conn as conn:
        conn.execute("UPDATE account_gscds SET username = 'Gary' WHERE username = 'Second'")
    block("Ash", "Gary")
    assert ash.refused("get", "pdw.home.friend_island", friend_member_savedata_id=second.id)
    assert map_of(ash) == [misty.id]
    assert set(map_of(misty)) == {ash.id, gary.id, second.id}
    assert not ash.refused("get", "pdw.home.friend_island", friend_member_savedata_id=ash.id)
    block("Misty", "Misty")
    assert not blocks.between("Misty", "misty")


def test_a_table_made_by_the_account_page_without_nocase_still_ignores_case(players) -> None:  # noqa: F811
    ash, gary = players
    with blocks._conn as conn:
        conn.execute("DROP TABLE blocks")
        conn.execute("CREATE TABLE blocks (owner TEXT, blocked TEXT, created_at TEXT, PRIMARY KEY(owner, blocked))")
    block("ASH", "gary")
    assert gary.refused("get", "pdw.home.friend_island", friend_member_savedata_id=ash.id)
    with blocks._conn as conn:
        conn.execute("DROP TABLE blocks")
        conn.execute(blocks.SCHEMA[0])


def test_a_blocked_players_name_is_not_on_a_share_shelf(players) -> None:  # noqa: F811
    ash, gary = players
    misty = Player("Misty", "TWOPLAY003", 7003)
    ash.give(CHERI, 1)
    misty.give(CHERI, 1)
    gary.give(CHESTO, 1)
    [slot] = ash.get("pdw.item.item_exhibit_update", item_id=CHERI, x=1, y=1)
    gary.get("pdw.item.item_trade_update", other_member_id=ash.id, other_material_id=slot["material_id"], item_id=CHESTO)
    block("Ash", "Gary")

    def names(player: Player, call: str, method: str = "get", **params: object) -> list[tuple[str, str]]:
        answer = player.post(call, **params) if method == "post" else player.get(call, **params)
        return [(s["pgl_name"], s["nickname"]) for s in answer]

    assert names(ash, "pdw.item.item_trade_list", "post") == [("", "")]
    assert names(misty, "pdw.item.friend_trade_list", other_member_savedata_id=ash.id) == [("Gary", "Gary")]  # Misty blocked nobody
    unblock()
    assert names(ash, "pdw.item.item_trade_list", "post") == [("Gary", "Gary")]


def test_the_block_link_of_the_pal_lists(players) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    call = "pgl.member.profile.friend_block"
    for target in (ash.id, 999999, "x"):
        assert ash.refused("post", call, friend_member_savedata_id=target, is_block=1), target
    elsewhere = ash.client.post("/api/", data={"p": call, "friend_member_savedata_id": gary.id, "is_block": 1},
                                headers={"Sec-Fetch-Site": "same-site"})
    assert elsewhere.status_code == 400 and not blocks.between("Ash", "Gary")
    assert ash.client.get("/api/", query_string={"p": call, "friend_member_savedata_id": gary.id}).status_code >= 400
    ash.post(call, friend_member_savedata_id=gary.id, is_block=1)
    ash.post(call, friend_member_savedata_id=gary.id, is_block=1)
    assert blocks.between("Ash", "Gary") and rows(ash, "pdw_friend_list") == rows(gary, "pdw_friend_list") == []
    gary.post(call, friend_member_savedata_id=ash.id, is_block=0)  # only the one who blocked can lift it
    assert blocks.between("Ash", "Gary")
    ash.post(call, friend_member_savedata_id=gary.id, is_block=0)
    assert rows(ash, "pdw_friend_list") == [str(gary.id)]
