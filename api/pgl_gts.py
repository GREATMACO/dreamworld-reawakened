"""The GTS report (/report/#/gts): rankings and counts from the figures the Game Sync server hands over.

dwbridge writes them to save_data/gts_report.json: species, level, gender, form, country and time of the Gen 5
trades and waiting deposits, without names or ids. The trades with trainer names on the page's map stay empty.
"""
import json
import math
import re
from collections import Counter
from datetime import datetime, timedelta

import config
from api.routes import Query, endpoint, query_id
from utils import areas, save_data, text
from utils.language import current_language

EARTH_RADIUS_KM = 6371
EARTH_LAP_KM = 40075
RECENT = timedelta(days=7)  # a ranking's arrow compares with the ranking of a week ago
TRADED, WANTED, DEPOSITED = 1, 2, 3


def _figures() -> dict:
    try:
        found = json.loads((config.SAVE_DIR / "gts_report.json").read_text(encoding="utf-8"))
        return {"trades": list(found["trades"]), "deposits": list(found["deposits"]), "participants": dict(found["participants"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"trades": [], "deposits": [], "participants": {}}


def _species(figures: dict, kind: int, before: float = math.inf) -> Counter:
    """Count each species among the trades and deposits older than `before` (milliseconds)."""
    trades = [t for t in figures["trades"] if t["at"] < before]
    deposits = [d for d in figures["deposits"] if d["at"] < before]
    if kind == TRADED:
        return Counter([t["a"] for t in trades] + [t["b"] for t in trades])
    if kind == WANTED:  # a finished trade gave the depositor what they had asked for
        return Counter([d["wanted"] for d in deposits] + [t["b"] for t in trades])
    return Counter([d["species"] for d in deposits] + [t["a"] for t in trades])


def _ranked(counts: Counter) -> list[int]:
    return sorted(counts, key=lambda species: (-counts[species], species))


def _top(counts: Counter, limit: int = 5) -> list[dict]:
    return [{"monsno": species, "ratio": counts[species]} for species in _ranked(counts)[:limit]]


def _country(gts_id: int) -> int:
    """The page crashes on a country its list doesn't have; 0 is its "none"."""
    return gts_id if gts_id in areas.by_gts_id() else 0


def _deposit(entry: dict) -> dict:
    return {
        "monsno":     entry["species"],
        "pokename":   text.lookup_str("pokemon", entry["species"]),
        "poke_level": entry["level"],
        "sex":        {1: 0, 2: 1}.get(entry["gender"], 2),
        "form_no":    entry["form"],
        "country_id": _country(entry["country"]),
    }


def _radians(country: int) -> tuple[float, float] | None:
    """A country's latitude and longitude. areas.js has two forms: [lat, lon] in radians, and "42.5N,1.5E" in degrees."""
    coords = areas.by_gts_id().get(country, {}).get("coords")
    if isinstance(coords, list):
        return coords[0], coords[1]
    found = re.fullmatch(r"([0-9.]+)([NS]),([0-9.]+)([EW])", coords or "")
    if found is None:
        return None
    lat, south, lon, west = found.groups()
    return math.radians(float(lat)) * (-1 if south == "S" else 1), math.radians(float(lon)) * (-1 if west == "W" else 1)


def _kilometres(first: int, second: int) -> float:
    """Great circle distance between two countries; 0 if one of them has no place in the list."""
    ends = _radians(first), _radians(second)
    if ends[0] is None or ends[1] is None:
        return 0
    (lat1, lon1), (lat2, lon2) = ends
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1, h)))


def _now() -> datetime:
    return datetime.strptime(save_data.now_jst_str(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=save_data.JST)


@endpoint("gts.journal.get_trade_data")
def get_trade_data(_query: Query) -> dict:
    figures = _figures()
    distance = sum(_kilometres(t["ca"], t["cb"]) for t in figures["trades"])
    first = min((e["at"] for e in figures["trades"] + figures["deposits"]), default=None)
    start = datetime.fromtimestamp(first / 1000, save_data.JST) if first else _now()
    return {
        "updated_at":        save_data.now_jst_str(),
        "distance":          round(distance),
        "earth_lap":         distance / EARTH_LAP_KM,
        "gts_current_count": len(figures["deposits"]),
        "traded_all_count":  len(figures["trades"]),
        "reporting_from":    {"utc": {"yyyy": f"{start.year:04}", "mm": f"{start.month:02}", "dd": f"{start.day:02}"}},
    }


@endpoint("gts.journal.trade_ranking")
def trade_ranking(query: Query) -> list[dict]:
    kind = query_id(query, "type")
    if kind not in (TRADED, WANTED, DEPOSITED):
        return []
    figures = _figures()
    now = _species(figures, kind)
    before = _ranked(_species(figures, kind, (_now() - RECENT).timestamp() * 1000))
    old = {species: place for place, species in enumerate(before, 1)}
    offset, rows = query_id(query, "offset") or 0, query_id(query, "rowcount") or 30
    return [{"monsno": species, "rank": place, "old_rank": old.get(species, place)}
            for place, species in enumerate(_ranked(now), 1)][offset:offset + min(rows, 30)]


@endpoint("gts.journal.poke_detail_data")
def poke_detail_data(query: Query) -> dict:
    species = query_id(query, "pokename_id") or 0
    figures = _figures()
    waiting = [d for d in figures["deposits"] if d["species"] == species]
    swapped = Counter([t["b"] for t in figures["trades"] if t["a"] == species] +
                      [t["a"] for t in figures["trades"] if t["b"] == species])
    wanted = Counter([d["wanted"] for d in waiting] + [t["b"] for t in figures["trades"] if t["a"] == species])
    return {
        "monsno":              species,
        "gts_keep_count":      len(waiting),
        "gts_keep_list":       [_deposit(d) for d in waiting[:60]],
        "traded_ranking_data": _top(swapped),
        "want_ranking_data":   _top(wanted),
    }


@endpoint("gts.journal.area_detail_data")
def area_detail_data(query: Query) -> dict:
    country = query_id(query, "country_id") or 0
    figures = _figures() if country else {"trades": [], "deposits": [], "participants": {}}
    waiting = [d for d in figures["deposits"] if d["country"] == country]
    traded = Counter([t["a"] for t in figures["trades"] if t["ca"] == country] +
                     [t["b"] for t in figures["trades"] if t["cb"] == country])
    names = areas.by_gts_id().get(country, {}).get("names", {})
    return {
        "country_name":          names.get(current_language()) or names.get("en") or "",
        # the page lists these under the country's name; the figures of 2012 are not ours to repeat
        **dict.fromkeys(("capital", "area_size", "population", "netuser", "visitor"), "-"),
        "total_count":           figures["participants"].get(str(country), 0),
        "gts_keep_count":        len(waiting),
        "traded_ranking_data":   _ranked(traded)[:5],
        "gts_keep_pokemon_list": [_deposit(d) for d in waiting[:60]],
        "total_rate":            {},  # which game each player has is not collected
    }
