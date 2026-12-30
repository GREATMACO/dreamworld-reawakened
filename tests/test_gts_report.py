"""The GTS report answers from the figures of gts_report.json, and with zeros without it."""
import json

import pytest

import config
from api.server import create_app

client = create_app().test_client()
OLD, NEW = 1_600_000_000_000, 4_000_000_000_000  # ms: long ago, and inside the last week
FIGURES = {
    "trades": [{"at": OLD, "a": 25, "b": 1, "ca": 78, "cb": 220}, {"at": NEW, "a": 4, "b": 7, "ca": 0, "cb": 220}],
    "deposits": [{"at": OLD, "species": 133, "wanted": 447, "level": 20, "gender": 2, "form": 0, "country": 78},
                 {"at": NEW, "species": 133, "wanted": 1, "level": 5, "gender": 3, "form": 0, "country": 254}],
    "participants": {"78": 2, "220": 1},
}


def ask(name: str, **params: object) -> object:
    response = client.get("/api/", query_string={"p": name, **params})
    assert response.status_code == 200, name
    return response.get_json(force=True)


@pytest.fixture(autouse=True)
def figures(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SAVE_DIR", tmp_path)
    (tmp_path / "gts_report.json").write_text(json.dumps(FIGURES), encoding="utf-8")
    return tmp_path / "gts_report.json"


def test_counts_and_distance() -> None:
    data = ask("gts.journal.get_trade_data")
    assert (data["gts_current_count"], data["traded_all_count"]) == (2, 2)
    assert 5000 < data["distance"] < 12000  # one trade has both countries
    assert data["reporting_from"]["utc"]["yyyy"] == "2020"


def test_rankings_count_trades_and_waiting_deposits() -> None:
    deposited = ask("gts.journal.trade_ranking", type=3, rowcount=30, offset=0)
    assert [row["monsno"] for row in deposited] == [133, 4, 25]
    assert deposited[0]["rank"] == 1
    assert [row["monsno"] for row in ask("gts.journal.trade_ranking", type=2)][0] == 1  # asked for once, given once
    assert ask("gts.journal.trade_ranking", type=9) == []


def test_a_species_and_a_country() -> None:
    species = ask("gts.journal.poke_detail_data", pokename_id=133)
    assert species["gts_keep_count"] == 2
    assert [(d["sex"], d["country_id"]) for d in species["gts_keep_list"]] == [(1, 78), (2, 0)]  # unknown country: none
    area = ask("gts.journal.area_detail_data", country_id=220)
    assert (area["total_count"], area["gts_keep_count"], area["traded_ranking_data"]) == (1, 0, [1, 7])
    assert (area["country_name"], area["capital"], area["population"]) == ("United States of America", "-", "-")
    assert ask("gts.journal.area_detail_data", country_id="x")["total_count"] == 0


def test_without_the_file_everything_is_zero(figures) -> None:
    figures.unlink()
    assert ask("gts.journal.get_trade_data")["traded_all_count"] == 0
    assert ask("gts.journal.trade_ranking", type=1) == []
