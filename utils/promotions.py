"""The Promotions page: the event Pokémon of 2010 to 2013 and the gifts of the Pokémon Movie special home.

json_data/event_promotions.json says what each promotion gave, when, where and with which password (Bulbapedia's lists of
Pokémon Global Link promotions; moves, genders and levels as in PKHeX), and which pictures and which gift scene of the archive
belong to it. The texts are ours (special_home/promotions.json). Two things differ from the original: the promotions are open
all the time, and where a one-time code was needed, a click is enough, because the codes are gone.

A claim is kept with the player's save, and counts for all the games of the account.
"""
import hashlib
import json
from pathlib import Path
from typing import Any

from flask import Response, session

from config import DEFAULT_LANGUAGE, ROOT_DIR
from utils import assets, befriend, pokemon, save_data, text
from utils.account_manager import accounts
from utils.constants import is_b2w2
from utils.data import load_json_data
from utils.decor import grant_decor
from utils.language import current_language
from utils.models import PlayerData

PROMOTIONS: dict[int, dict[str, Any]] = {entry["id"]: entry for entry in load_json_data("event_promotions")}
_SKINS: dict[str, dict] = load_json_data("customize")
_TEXTS: dict[str, dict[str, str]] = json.loads((ROOT_DIR / "special_home" / "promotions.json").read_text(encoding="utf-8"))
_REGIONS = {"ja": "ja", "ko": "ko"}  # site language -> region of the original promotion; all others are "int"
_REGION_ORDER = ("int", "ja", "ko")  # whose promotion a player sees whose own region had none
_SESSION = "promotion"  # session key: the promotion whose gift scene is playing

# campaign_type: how CampaignDetail.as lets the player take part
_BY_PASSWORD, _BY_SERIAL_NUMBER, _BY_CLICK = 1, 2, 3

# cause: why CampaignDetail.as says the player can't take part
FRIEND_BOARD_FULL, NEEDS_B2W2, ALREADY_DONE, NOT_QUALIFIED = 10, 23, 30, 41

RESHIRAM, ZEKROM = 643, 644


def words(key: str, **values: object) -> str:
    """Return one of our texts in the visitor's language."""
    return _TEXTS.get(current_language(), _TEXTS[DEFAULT_LANGUAGE])[key].format(**values)


def _region(offered: dict) -> str:
    """Return the visitor's region if it is one of `offered`, else the first one that is."""
    return next(r for r in (_REGIONS.get(current_language(), "int"), *_REGION_ORDER) if r in offered)


def _media(promotion: dict) -> tuple[str, int, dict[str, int]]:
    """Return (language, picture folder, {Pokémon: gift scene})."""
    region = _region(promotion["media"])
    folder, scenes = promotion["media"][region]
    if region != "int":
        return region, folder, scenes
    return DEFAULT_LANGUAGE if current_language() in _REGIONS else current_language(), folder, scenes


def _passwords(promotion: dict) -> list[str]:
    """The passwords the visitor can be asked for: those of their region, else those that every keyboard can type."""
    mine = promotion["passwords"].get(_REGIONS.get(current_language(), "int"), [])
    return mine or [word for listed in promotion["passwords"].values() for word in listed if word.isascii()]


# ---------------
# Files
# ---------------

def _leading_number(name: str) -> int:
    digits = name.partition("_")[0]
    return int(digits) if digits.isdecimal() else 0


def promotion_file(path: str) -> Response | None:
    """Return a picture or gift scene of a promotion, from a language that has it, or None if the path is another file.

    The page asks for .../campaign/assets/<language>/img/<promotion>/m.jpg and .../assets/game/<promotion>_<scene><language>.swf.
    """
    folder, _, name = path.rpartition("/")
    if folder.endswith("/campaign/assets/game"):
        promotion = PROMOTIONS.get(_leading_number(name))
        scene = "".join(c for c in name.partition("_")[2].partition(".")[0] if c.isdecimal())
        if promotion is None or not name.endswith(".swf") or not scene:
            return None
        lang, number, _ = _media(promotion)
        scene_file = assets.SHARED_DIR / "src/swf/campaign/assets/game" / f"{number}_{scene}{lang}.swf"
        return assets.serve_file(scene_file) if scene_file.is_file() else None
    parent, _, number_text = folder.rpartition("/")
    promotion = PROMOTIONS.get(_leading_number(number_text))
    if promotion is None or not parent.endswith("/img") or "/campaign/assets/" not in parent or name not in ("m.jpg", "i.jpg", "r.jpg"):
        return None
    lang, number, _ = _media(promotion)
    pictures = assets.site_dir(lang) / "src/swf/campaign/assets" / lang / "img" / str(number)
    found = max(pictures.glob(f"{name[0]}*.jpg"), default=None)  # the last one uploaded
    return assets.serve_file(found) if found else None


# ---------------
# Claims
# ---------------

def _games() -> list[str]:
    """The games of the account, or only the linked one if nobody is logged in to an account."""
    gscd = save_data.get_current_gscd()
    username = session.get("username")
    linked = accounts.get_gscds_for_account(username) if username else []
    return [*linked, *([gscd] if gscd and gscd not in linked else [])]


def is_claimed(promotion: dict) -> bool:
    """Whether the account has taken part already."""
    return any(str(promotion["id"]) in save_data.read_player_data(gscd).get("promotions", {}) for gscd in _games())


def _is_birthday() -> bool:
    """Whether it is the month of the account's birthday, or the one after. An account without one is never turned away."""
    account = accounts.get_account_by_username(session.get("username"))
    month = account["birth_month"] if account else None
    return not month or int(save_data.today_jst_str()[5:7]) in (month, month % 12 + 1)


def _why_not(promotion: dict) -> int | None:
    """Return the cause that keeps the player from taking part, or None."""
    if is_claimed(promotion):
        return ALREADY_DONE
    if promotion.get("b2w2") and not is_b2w2(save_data.read_member().get("rom_id")):
        return NEEDS_B2W2
    if promotion["how"] == "birthday" and not _is_birthday():
        return NOT_QUALIFIED
    if "tucked_in" in promotion and not any(
            promotion["tucked_in"] in save_data.read_player_data(gscd).get("movie_wins", []) for gscd in _games()):
        return NOT_QUALIFIED
    if "pokemon" in promotion and befriend.is_board_full():
        return FRIEND_BOARD_FULL
    return None


def add_movie_win(pokemon_no: int) -> bool:
    """Note that Victini's game was won with Reshiram or Zekrom tucked in. Return whether that is known already."""
    known = False

    def change(player_data: PlayerData) -> None:
        nonlocal known
        wins = player_data.setdefault("movie_wins", [])
        known = pokemon_no in wins
        if not known:
            wins.append(pokemon_no)

    save_data.change_player_data(change)
    return known


# ---------------
# What the page shows
# ---------------

def _species(pokemon_no: int) -> str:
    return text.lookup_str("pokemon", pokemon_no) or ""


def title(promotion: dict) -> str:
    """Return the promotion's name in the list."""
    if "skin" in promotion:
        names = _SKINS[promotion["skin"]]["data"]
        return words("title_skin", skin=names[current_language()][0] or names[DEFAULT_LANGUAGE][0])
    if "decor" in promotion:
        return words("title_doll")
    if "title" in promotion:
        return words(f"title_{promotion['title']}")
    names = ", ".join(_species(mon["pokemon_no"]) for mon in promotion["pokemon"])
    if len(promotion["pokemon"]) == 1 and (move_id := promotion["pokemon"][0]["move_id"]):
        return f"{names} ({text.lookup_str('move', move_id)})"  # some came more than once
    return names


def _campaign_type(promotion: dict) -> int:
    if promotion.get("pick") == "choose":
        return _BY_SERIAL_NUMBER
    return _BY_PASSWORD if _passwords(promotion) else _BY_CLICK


def _pokemon_line(mon: dict, level: int) -> str:
    info = pokemon.info(mon["pokemon_no"])
    ability = info["speabi3"] if info["speabi3"] is not None else info["speabi1"]
    line = words("with_ability", names=_species(mon["pokemon_no"]), level=level, ability=text.lookup_str("ability", ability))
    return f"{line} {words('knows', move=text.lookup_str('move', mon['move_id']))}" if mon["move_id"] else line


def _how_to(promotion: dict) -> str:
    if "decor" in promotion:
        return words("doll_here")  # the password is for the player to find, as it was
    if "skin" in promotion:
        return words("skin", pokemon=_species(promotion["tucked_in"]))
    if promotion.get("pick") == "choose":
        return words("choose")
    if _campaign_type(promotion) == _BY_PASSWORD:
        return words("enter", password=_passwords(promotion)[0])
    return words("here_click" if promotion["how"] in ("club", "league", "birthday") else "submit")


def _body(promotion: dict) -> str:
    history = [words(promotion["how"])]
    history += [words("period", region=words(f"region_{region}"), dates=f"{start} - {end or ''}".strip())
                for region, (start, end) in promotion["dates"].items()]
    paragraphs = [_how_to(promotion), "\n".join(history)]
    if "pokemon" in promotion:
        paragraphs.insert(0, "\n".join(_pokemon_line(mon, promotion["level"]) for mon in promotion["pokemon"]))
        if promotion.get("pick") == "random":
            paragraphs[1] += " " + words("random")
        paragraphs.insert(2, words("board"))
        if len(promotion["dates"]) < len(_REGION_ORDER):  # PKHeX knows the same limits
            paragraphs.append(words("language", regions=", ".join(words(f"region_{region}") for region in promotion["dates"])))
    return "\n\n".join(paragraphs)


def _period(promotion: dict) -> dict:
    """The original dates of the visitor's region. days_to: -1 would be "ended", 0 to 5 "ends soon"."""
    start, end = promotion["dates"][_region(promotion["dates"])]
    return {"open_date_from": f"{start} 00:00:00", "open_date_to": f"{end} 23:59:59" if end else None,
            "is_open": 1, "days_from": 0, "days_to": 999}


def listed() -> list[dict]:
    """Return campaign_list, the newest promotion first."""
    entries = [{"campaign_id": p["id"], "campaign_name": title(p), **_period(p)} for p in PROMOTIONS.values()]
    return sorted(entries, key=lambda entry: entry["open_date_from"], reverse=True)


def detail(promotion: dict) -> dict:
    """Return a promotion as CampaignDetail.as shows it."""
    cause = _why_not(promotion) if save_data.get_current_gscd() else None
    period = _period(promotion)
    period["open_date_to"] = period["open_date_to"] or f"{save_data.today_jst_str()} 23:59:59"  # this page needs one
    return {
        "campaign_id":     promotion["id"],
        "campaign_name":   title(promotion),
        "campaign_body":   _body(promotion),
        "campaign_type":   _campaign_type(promotion),
        "visual_main":     f"/{promotion['id']}/m.jpg",
        "visual_info":     f"/{promotion['id']}/i.jpg",
        "visual_result":   f"/{promotion['id']}/r.jpg",
        "selection":       f"/323_{_media(promotion)[0]}.swf" if promotion.get("pick") == "choose" else None,
        "url_flag":        0,
        "url_link_type":   1,
        "is_challengable": int(cause is None),
        "cause":           cause or 0,
        **period,
    }


# ---------------
# Taking part
# ---------------

def _drawn(promotion: dict) -> dict:
    """Which Pokémon a "surprise" is. Asking again gives the same answer, so nobody can go on asking until they like it."""
    who = session.get("username") or save_data.require_gscd()
    number = int(hashlib.sha256(f"{promotion['id']}:{who}".encode()).hexdigest(), 16)
    return promotion["pokemon"][number % len(promotion["pokemon"])]


def _simple(word: str) -> str:
    return "".join(word.split()).casefold()


def enter(promotion: dict, word: str, choice: int) -> dict | str:
    """Check the player's password or choice.

    Return what the page needs for the gift scene, or a text that says what is wrong.
    """
    if _why_not(promotion) is not None:
        return words("wrong_word")
    known = {_simple(password) for listed_ in promotion["passwords"].values() for password in listed_}
    if _campaign_type(promotion) == _BY_PASSWORD and _simple(word) not in known:
        return words("wrong_word")
    pokemon_no = 0
    if promotion.get("pick") == "choose":
        if not 1 <= choice <= len(promotion["pokemon"]):  # the selection SWF counts from 1
            return words("wrong_choice")
        pokemon_no = promotion["pokemon"][choice - 1]["pokemon_no"]
    elif "pokemon" in promotion:
        pokemon_no = _drawn(promotion)["pokemon_no"]
    otoken = save_data.generate_otoken(promotion["id"])
    session[_SESSION] = {"id": promotion["id"], "otoken": otoken, "pokemon_no": pokemon_no}
    return {"campaign_id": promotion["id"], "otoken": otoken, "refresh_flag": 0,
            "object": {"object_id": _media(promotion)[2][str(pokemon_no)]}}


def _set_skin(promotion: dict) -> None:
    """Pick the promotion's C-Gear skin for the next Game Sync, as the Customize page does."""
    skin_id = promotion["skin"] + ("-2" if is_b2w2(save_data.read_member().get("rom_id")) else "")
    files = _SKINS[skin_id]["data"]
    file = files[current_language()][1] or files[DEFAULT_LANGUAGE][1]
    save_data.change_game_sync(lambda game_sync: game_sync.update(cgear_skin=Path(file).name))


def clear(promotion: dict, result: str) -> bool:
    """Hand over the gift at the end of its scene. Return False if it isn't the player's to have."""
    entered = session.get(_SESSION)
    if not entered or entered["id"] != promotion["id"] or _why_not(promotion) is not None:
        return False
    if hashlib.md5(f"1{entered['otoken']}{promotion['id']}".encode()).hexdigest() != result:
        return False
    session.pop(_SESSION)
    is_first = False

    def claim(player_data: PlayerData) -> None:
        nonlocal is_first
        claims = player_data.setdefault("promotions", {})
        is_first = str(promotion["id"]) not in claims  # two requests at once get one gift
        claims.setdefault(str(promotion["id"]), save_data.today_jst_str())

    save_data.change_player_data(claim)
    if not is_first:
        return False
    if "pokemon" in promotion:
        mon = next(mon for mon in promotion["pokemon"] if mon["pokemon_no"] == entered["pokemon_no"])
        befriend.receive({**mon, "form_no": 0, "action_type": 0}, entered["otoken"])
    elif "decor" in promotion:
        grant_decor(promotion["decor"])
    else:
        _set_skin(promotion)
    return True
