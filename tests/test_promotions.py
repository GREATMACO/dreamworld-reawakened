"""The Promotions page with the event Pokémon, and the Pokémon Movie special home."""
import hashlib
import xml.etree.ElementTree as ET

import pytest

from api.server import create_app
from config import SUPPORTED_LANGUAGES
from game_sync_server.entralinked.model.player.player import new_player_data
from game_sync_server.entralinked.utility.db_manager import db
from utils import assets, befriend, promotions, save_data, text
from utils.account_manager import accounts
from utils.auth import _password_mark

needs_archive = pytest.mark.skipif(not (assets.ASSETS_DIR / "ja.pokemon-gl.com").is_dir(), reason="dreamworld_assets is not here")
CAMPAIGN = "/src/swf/campaign/assets"
CROAGUNK, BANETTE, ARCEUS, TOGEKISS, SINNOH, KANTO, SCIZOR = 1012, 1011, 1005, 1007, 1022, 1002, 1024
RESHIRAM_SKIN, ZEKROM_SKIN, DOLL = 1030, 1031, 1032
_users = iter(range(1000))


class Player:
    def __init__(self, rom: int = 22, birth_month: int = 1, dreaming: bool = True, sleeper: int = 7) -> None:
        number = next(_users)
        self.name = f"promo{number}"
        accounts.create_account(self.name, "x", f"{self.name}@example.test", 1, birth_month, f"tok{self.name}")
        accounts.activate_account(f"tok{self.name}")
        self.client = create_app().test_client()
        self.add_game(rom, dreaming, sleeper)

    def add_game(self, rom: int, dreaming: bool = True, sleeper: int = 7) -> None:
        self.gscd = f"PROMO{next(_users):05d}"
        db.write_gscd(self.gscd)
        data = new_player_data(5000 + next(_users))
        data["member"].update(gscd=self.gscd, rom_id=rom, langcode=2, pokemon_no=sleeper, sleeping_flag=int(dreaming),
                              play_status=2 if dreaming else 0, sleep_pokemon_count=1)
        db.update(self.gscd, "player_data", lambda d: (d.clear(), d.update(data)))
        db.update(self.gscd, "sleeping_pokemon", lambda d: d.update(pokemon_no=sleeper, form_no=0, type1=1, type2=1))
        db.update(self.gscd, "game_sync", lambda d: d.update(encounters=[]))
        accounts.link_gscd(self.name, self.gscd)
        with self.client.session_transaction() as session:
            session["username"], session["gscd"] = self.name, self.gscd
            session["password_mark"] = _password_mark(accounts.get_account_by_username(self.name))

    def get(self, name: str, **params: object) -> dict:
        return self.client.get("/api/", query_string={"p": name, **params}).get_json(force=True)

    def post(self, name: str, **data: object) -> dict:
        return self.client.post("/api/", data={"p": name, **data}).get_json(force=True)

    def detail(self, number: int) -> dict:
        return self.get("pdw.campaign.campaign_detail", campaign_id=number)["campaign"]

    def enter(self, number: int, word: str = "", **data: object) -> dict:
        return self.post("pdw.campaign.campaign_id_check", campaign_id=number, word=word, **data)

    def finish(self, entered: dict) -> dict:
        number = entered["campaign_id"]
        result = hashlib.md5(f"1{entered['otoken']}{number}".encode()).hexdigest()
        return self.post("pdw.campaign.campaign_clear", campaign_id=number, result=result)

    def board(self) -> list[dict]:
        return save_data.read_player_data(self.gscd).get("friend_board", [])

    def encounters(self) -> list[dict]:
        return db.read(self.gscd, "game_sync")["encounters"]


def test_everybody_can_read_the_page() -> None:
    client = create_app().test_client()
    listed = client.get("/api/", query_string={"p": "pdw.campaign.campaign_list"}).get_json(force=True)["campaign_list"]
    assert len(listed) == len(promotions.PROMOTIONS) == 32
    assert all(entry["campaign_name"] and entry["is_open"] == 1 and entry["days_to"] > 5 for entry in listed)
    for entry in listed:
        answer = client.get("/api/", query_string={"p": "pdw.campaign.campaign_detail", "campaign_id": entry["campaign_id"]})
        assert answer.get_json(force=True)["campaign"]["campaign_body"]


# PKHeX, Encounters5Dream.cs: species -> (level, gender, move) of every promotion
PKHEX = {
    (134, 10, 0, 0), (135, 10, 0, 0), (136, 10, 0, 0), (196, 10, 0, 0), (197, 10, 0, 0), (470, 10, 0, 0), (471, 10, 0, 0),
    (468, 10, 0, 217), (1, 10, 0, 0), (4, 10, 0, 0), (7, 10, 0, 0), (387, 10, 0, 0), (390, 10, 0, 0), (393, 10, 0, 0),
    (252, 10, 0, 0), (255, 10, 0, 0), (258, 10, 0, 0), (473, 34, 0, 0), (453, 10, 0, 0), (493, 100, 9, 0), (137, 10, 9, 0),
    (384, 50, 9, 0), (242, 10, 1, 0), (453, 10, 0, 398), (189, 27, 0, 206), (334, 35, 0, 206), (354, 37, 1, 538),
    (448, 10, 0, 418), (149, 55, 0, 9), (149, 55, 0, 245), (212, 10, 0, 211), (248, 55, 0, 69), (376, 45, 9, 38),
    (445, 48, 0, 242), (25, 10, 0, 29), (387, 10, 0, 254), (390, 10, 0, 252), (393, 10, 0, 297), (511, 10, 0, 437),
    (513, 10, 0, 257), (515, 10, 0, 56), (575, 32, 0, 243), (575, 32, 0, 286),
}


def test_the_pokemon_are_the_documented_ones() -> None:
    ours = {(mon["pokemon_no"], p["level"], mon["sex_id"], mon["move_id"] or 0)
            for p in promotions.PROMOTIONS.values() for mon in p.get("pokemon", [])}
    assert ours == PKHEX


def test_a_password_promotion() -> None:
    player = Player()
    assert (player.detail(CROAGUNK)["campaign_type"], player.detail(CROAGUNK)["is_challengable"]) == (1, 1)
    assert "error" in player.enter(CROAGUNK, "wrong")
    entered = player.enter(CROAGUNK, "ignruggedmountain ")
    assert player.finish(entered) == {}
    [entry] = player.board()
    assert (entry["pokemon_no"], entry["move_id"]) == (453, 398)
    assert [e["species"] for e in player.encounters()] == [453]  # a Pokémon is dreaming: it goes with the next wake up
    assert player.detail(CROAGUNK)["cause"] == promotions.ALREADY_DONE
    assert "error" in player.enter(CROAGUNK, "IGNRuggedMountain") and "error" in player.finish(entered)
    assert len(player.board()) == 1


def test_a_gift_needs_the_scene_and_its_token() -> None:
    player = Player()
    entered = player.enter(BANETTE, "NPCHARACTER")
    assert "error" in player.finish({**entered, "otoken": "x"})
    assert "error" in player.finish({**entered, "campaign_id": ARCEUS})
    assert player.board() == []


def test_once_per_account_not_per_game() -> None:
    player = Player()
    player.finish(player.enter(ARCEUS, "ARCEUSVOTE"))
    player.add_game(20)
    assert player.detail(ARCEUS)["cause"] == promotions.ALREADY_DONE


def test_a_gift_waits_for_the_next_dream() -> None:
    player = Player(dreaming=False)
    player.finish(player.enter(SCIZOR))
    assert len(player.board()) == 1 and player.encounters() == []
    save_data_member = {"sleeping_flag": 1, "play_status": 2, "sleep_pokemon_count": 2}
    db.update(player.gscd, "player_data", lambda d: d["member"].update(save_data_member))
    with create_app().test_request_context():
        from flask import session
        session["gscd"] = player.gscd
        befriend.send_waiting()
    assert [e["species"] for e in player.encounters()] == [212]


def test_a_surprise_stays_the_same() -> None:
    player = Player()
    scenes = {player.enter(KANTO)["object"]["object_id"] for _ in range(5)}
    assert len(scenes) == 1
    all_scenes = {Player().enter(KANTO)["object"]["object_id"] for _ in range(40)}
    assert all_scenes == {28, 29, 30}


def test_sinnoh_is_chosen() -> None:
    player = Player()
    assert player.detail(SINNOH)["campaign_type"] == 2 and player.detail(SINNOH)["selection"] == "/323_en.swf"
    assert "error" in player.enter(SINNOH) and "error" in player.enter(SINNOH, sub_id=4)
    player.finish(player.enter(SINNOH, sub_id=2))
    assert (player.board()[0]["pokemon_no"], player.board()[0]["move_id"]) == (390, 252)


def test_some_were_for_black_2_and_white_2() -> None:
    player = Player(rom=20)
    assert player.detail(SINNOH)["cause"] == promotions.NEEDS_B2W2
    assert "error" in player.enter(SINNOH, sub_id=1)
    assert player.detail(ARCEUS)["is_challengable"] == 1


@pytest.mark.parametrize(("today", "birth_month", "open_"), [
    ("2026-12-28", 12, 1), ("2026-12-28", 11, 1), ("2026-12-28", 10, 0), ("2027-01-03", 12, 1), ("2027-01-03", 1, 1), ("2027-01-03", 2, 0)])
def test_togekiss_is_a_birthday_gift(monkeypatch: pytest.MonkeyPatch, today: str, birth_month: int, open_: int) -> None:
    monkeypatch.setattr(save_data, "today_jst_str", lambda: today)
    assert Player(birth_month=birth_month).detail(TOGEKISS)["is_challengable"] == open_


def test_a_full_friend_board_says_so() -> None:
    player = Player()
    db.update(player.gscd, "player_data", lambda d: d.update(friend_board=[{"selected_dream": None, "get_pokemon_id": i} for i in range(50)]))
    assert player.detail(ARCEUS)["cause"] == promotions.FRIEND_BOARD_FULL
    assert player.detail(DOLL)["cause"] == 0


def test_the_doll() -> None:
    player = Player()
    assert "PGLVICTINI12" not in player.detail(DOLL)["campaign_body"]
    player.finish(player.enter(DOLL, "PGLVICTINI12"))
    assert [row["interior_id"] for row in db.read_rows("owned_decor", player.gscd)][-1:] == [1094]


WON, LOST = hashlib.md5(b"1null").hexdigest(), hashlib.md5(b"0null").hexdigest()


def test_the_movie_home_and_its_skins() -> None:
    other = Player()
    assert "error" in other.get("pdw.home.campaign_island_bridge", campaign_island_id=4)
    assert other.get("pdw.home.campaign_island_bridge", campaign_island_id=1) == {}
    other.post("pdw.dreamland.campaign_island_game_clear", campaign_island_id=4, result=WON)
    assert other.detail(RESHIRAM_SKIN)["cause"] == promotions.NOT_QUALIFIED

    for rom, sleeper, mine, not_mine, file in ((20, 643, RESHIRAM_SKIN, ZEKROM_SKIN, "C014_reshiram_1_e.bin"),
                                               (22, 644, ZEKROM_SKIN, RESHIRAM_SKIN, "C013-2_zekrom_1_e.bin")):
        player = Player(rom=rom, sleeper=sleeper)
        assert player.get("pdw.home.campaign_island_bridge", campaign_island_id=4) == {}
        assert player.post("pdw.dreamland.campaign_island_game_clear", campaign_island_id=4, result=LOST) == {"is_game": 0}
        assert player.detail(mine)["cause"] == promotions.NOT_QUALIFIED
        assert player.post("pdw.dreamland.campaign_island_game_clear", campaign_island_id=4, result=WON) == {"is_game": 0}
        assert player.post("pdw.dreamland.campaign_island_game_clear", campaign_island_id=4, result=WON) == {"is_game": 1}
        assert player.detail(not_mine)["cause"] == promotions.NOT_QUALIFIED
        assert player.finish(player.enter(mine)) == {}
        assert db.read(player.gscd, "game_sync")["cgear_skin"] == file


def test_all_texts_are_there_in_every_language() -> None:
    english = promotions._TEXTS["en"]
    for lang in SUPPORTED_LANGUAGES:
        texts = promotions._TEXTS[lang]
        assert texts.keys() == english.keys()
        for key, value in english.items():
            assert sorted(part.split("}")[0] for part in value.split("{")[1:]) == sorted(
                part.split("}")[0] for part in texts[key].split("{")[1:]), (lang, key)


@needs_archive
@pytest.mark.parametrize("lang", SUPPORTED_LANGUAGES)
def test_every_picture_and_scene_is_there(lang: str) -> None:
    client = create_app().test_client()
    client.set_cookie("dw_lang", lang)
    for number, promotion in promotions.PROMOTIONS.items():
        pictures = [client.get(f"{CAMPAIGN}/{lang}/img/{number}/{name}.jpg") for name in "mi"]
        assert all(p.data[:2] == b"\xff\xd8" for p in pictures), (lang, number)
        with client.application.test_request_context(headers={"Cookie": f"dw_lang={lang}"}):
            scenes = promotions._media(promotion)[2].values()
        for scene in scenes:
            assert client.get(f"{CAMPAIGN}/game/{number}_{scene}{lang}.swf").data[:3] in (b"CWS", b"FWS"), (lang, number, scene)
    assert client.get(f"{CAMPAIGN}/select/323_{lang if lang not in ('ja', 'ko') else 'en'}.swf").status_code == 200


@needs_archive
@pytest.mark.parametrize("lang", SUPPORTED_LANGUAGES)
def test_the_movie_layout(lang: str) -> None:
    layout = ET.fromstring(create_app().test_client().get(f"/src/swf/pdw/assets/{lang}/spxml/sp_4.xml").data)
    assert layout.find("yumeshima/campaign").get("id") == "4" and layout.find("home/movieplayer") is None
    assert text.lookup_str("pokemon", 494)
    assert not [b for b in layout.iter("board") if b.get("url")]


@needs_archive
def test_the_prize_picture_can_be_read() -> None:
    client = create_app().test_client()
    pictures = {lang: client.get(f"/src/swf/pdw/assets/{lang}/spimg/tokubetsunnahome_cgea_secound.jpg").data for lang in SUPPORTED_LANGUAGES}
    assert len(set(pictures.values())) == len(SUPPORTED_LANGUAGES) and all(p[:2] == b"\xff\xd8" for p in pictures.values())
