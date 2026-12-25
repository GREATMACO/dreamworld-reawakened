"""A whole dream: a DS tucks a Pokemon in, its player uses the Dream World, the DS wakes it up. Only the save file is faked."""
import hashlib
import struct
from itertools import count
from types import SimpleNamespace as Obj

import pytest
from flask import Flask
from werkzeug.security import generate_password_hash

from api.server import create_app
from game_sync_server.entralinked.configuration import Configuration
from game_sync_server.entralinked.context import Context
from game_sync_server.entralinked.model.dlc.dlc import DlcList
from game_sync_server.entralinked.model.player.player_manager import PlayerManager
from game_sync_server.entralinked.network.http import pgl_handler
from game_sync_server.entralinked.utility import gsid_utility
from utils.account_manager import accounts

_gsids = count(123456)
WHITE, WHITE_2 = 20, 22
CHERI = 149
OK, UNREGISTERED = 0, 8
AWAKE, PLAY_READY, DREAMING, WAKE_READY = range(4)
site = create_app()


class Console:
    """A DS that talks to /dsio/gw."""

    def __init__(self, rom: int, monkeypatch: pytest.MonkeyPatch) -> None:
        self.rom, self.gsid = rom, next(_gsids)
        users = Obj(get_service_session=lambda token, service: Obj())
        app = Flask("ds")
        context = Context(Configuration(), users, PlayerManager(), DlcList())
        app.register_blueprint(pgl_handler.PglHandler(context).blueprint())
        self.client = app.test_client()
        pokemon = Obj(types=(12, 12), natdex=25, form=0, gender=0, nickname="Pika", trainer_name="Ash", level=30, nature=3,
                      ball=4, trainer_id=1, trainer_id_secret=2, personality_value=99999)
        save = Obj(trainer=Obj(game=rom, language=2, name="Ash", country=1, region=0, gender=0, played_hours=5, played_minutes=6),
                   global_link=Obj(pokemon=pokemon, loblolly_decor=None), num_badges=8,
                   medals=Obj(medal_list=[1, 2], favorite_medal=1), pal_pad=Obj(friend_code=None, friend_codes=[]),
                   trade_pals=Obj(friend_codes=[]), records=[])
        monkeypatch.setattr(pgl_handler, "SaveFile", lambda data: save)
        monkeypatch.setattr(pgl_handler.PglHandler, "_store_records", staticmethod(lambda *args: None))

    def call(self, name: str, method: str = "get") -> tuple[int, bytes]:
        answer = getattr(self.client, method)("/dsio/gw", auth=(pgl_handler.USERNAME, pgl_handler.PASSWORD), query_string={
            "p": name, "tok": "t", "gsid": self.gsid, "rom": self.rom, "langcode": 2})
        assert answer.status_code == 200, name
        return struct.unpack_from("<i", answer.data)[0], answer.data[pgl_handler.HEADER_SIZE:]

    def play_status(self) -> int:
        status, data = self.call("account.playstatus")
        assert status == OK
        return struct.unpack("<h", data)[0]

    def wake_up(self) -> Obj:
        """Download what the Pokemon brings back, as the game reads it, and confirm it."""
        status, data = self.call("savedata.download")
        assert status == OK
        encounters = [struct.unpack_from("<HHBBBB", data, 4 + 8 * n) for n in range(10)]
        _levels, _zero, musical, cgear, dex, _one, _zero2 = struct.unpack_from("<hBBBBBB", data, 84)
        ids, counts = struct.unpack_from("<20H", data, 92), data[132:152]
        assert self.call("savedata.download.finish", "post")[0] == OK
        return Obj(dream=struct.unpack_from("<i", data)[0], encounters=[e for e in encounters if e[0]], musical=musical,
                   cgear=cgear, dex=dex, items={i: n for i, n in zip(ids, counts, strict=True) if i})


class Browser:
    def __init__(self) -> None:
        self.client = site.test_client()
        assert self.client.post("/api/?p=pgl.top.login", data={"username": "Ash", "password": "pikachu123"}).get_json() == {}

    def get(self, name: str, **params: object):
        return self.client.get("/api/", query_string={"p": name, **params}).get_json(force=True, silent=True)

    def post(self, name: str, **params: object):
        return self.client.post("/api/", data={"p": name, **params}).get_json(force=True, silent=True)

    def enter(self) -> None:
        self.get("pgl.member.profile.my_state", state=1)
        assert "started_at" in self.post("pdw.home.pdw_start")

    def befriend_and_wish(self) -> dict:
        obj = next(o for o in self.get("pdw.dreamland.top")["object_list"] if "pokemon" in o)
        key = obj["object_pokemon_id"]
        self.post("pdw.dreamland.game_clear", object_id=obj["object_id"], object_pokemon_id=key, pokeitem_id=0,
                  result=hashlib.md5(f"1{obj['otoken']}{key}".encode()).hexdigest())
        friend = self.get("pdw.dreamland.tree_top")["encount_list"][-1]
        assert self.post("pdw.dreamland.tree_offer", get_pokemon_id=friend["get_pokemon_id"], pokeitem_id=CHERI) == {}
        return friend


@pytest.fixture(params=[WHITE, WHITE_2])
def console(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Console:
    with accounts._conn as conn:
        for table in ("accounts", "account_gscds", "login_tokens"):
            conn.execute(f"DELETE FROM {table}")
    console = Console(request.param, monkeypatch)
    assert console.call("account.playstatus")[0] == UNREGISTERED
    assert console.call("account.create.upload", "post")[0] == OK
    assert console.play_status() == AWAKE
    assert accounts.create_account("Ash", generate_password_hash("pikachu123"), "", 1, 1, "token")
    accounts.activate_account("token")
    accounts.mark_registered("Ash")
    accounts.link_gscd("Ash", gsid_utility.gsid_to_gscd(console.gsid))
    return console


def test_two_dreams(console: Console) -> None:
    assert console.call("savedata.upload", "post")[0] == OK
    assert console.play_status() == PLAY_READY

    browser = Browser()
    browser.enter()
    assert console.play_status() == DREAMING
    friend = browser.befriend_and_wish()
    assert browser.post("pdw.item.item_delivery_update", **{"item_id[0]": f"{CHERI}_20"}) == {}
    presents = browser.get("pgl.present.present_list")
    skins = {kind: next(p["present_id"] for p in reversed(presents[f"{kind}_list"])) for kind in ("cgear", "zukan", "musical")
             if presents[f"{kind}_list"]}  # empty without the site's files
    browser.post("pgl.present.present_dldata_update", **{f"{kind}_id": present for kind, present in skins.items()})
    browser.post("pgl.member.profile.video_regist", video_code="12-34567-89012")
    assert browser.get("pdw.home.pdw_end") == {}
    assert console.play_status() == WAKE_READY

    brought = console.wake_up()
    assert brought.dream == 1
    [(species, move, form, _gender, _animation, _zero)] = brought.encounters
    assert (species, form) == (friend["pokemon_no"], friend["form_no"])
    assert bool(move) == bool(friend["waza_name_disp"])
    assert brought.items == {CHERI: 20}
    for kind, index in (("cgear", brought.cgear), ("zukan", brought.dex), ("musical", brought.musical)):
        assert bool(index) == (kind in skins), kind
    assert console.play_status() == AWAKE
    assert browser.post("pdw.home.pdw_start") is None  # nobody is dreaming

    assert console.call("savedata.upload", "post")[0] == OK
    browser.enter()
    [sent] = browser.get("pdw.home.board_pokemon_list", status_type=2)["pokemon_list"]
    assert sent["pokemon_no"] == friend["pokemon_no"]
    assert browser.get("pdw.home.board_pokemon_list", status_type=1)["pokemon_list"] == []
    assert browser.get("pdw.dreamland.tree_top")["encount_list"] == []  # befriended in the last dream
    assert browser.get("pgl.member.profile.my_gbu_profile")["video_code"] == [{"video_code": "12-34567-89012"}]
    again = console.wake_up()  # nothing chosen this time; the game needs a new dream number
    assert (again.dream, again.encounters, again.items, again.cgear) == (2, [], {}, 0)


def test_more_than_the_game_can_take_is_refused(console: Console) -> None:
    console.call("savedata.upload", "post")
    browser = Browser()
    browser.enter()
    assert browser.post("pdw.item.item_delivery_update", **{"item_id[0]": f"{CHERI}_21"}) is None
    kinds = {f"item_id[{n}]": f"{CHERI + n}_1" for n in range(21)}
    assert browser.post("pdw.item.item_delivery_update", **kinds) is None
    assert console.wake_up().items == {}
