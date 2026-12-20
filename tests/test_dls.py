"""The skin download route that the gifts service forwards to: POST /dls/download."""
import pytest

from api.pgl_present import _PRESENTS
from api.server import create_app
from game_sync_server.entralinked.model.dlc.dlc import DlcList
from game_sync_server.entralinked.utility.url_encoded_form import encode_form

app = create_app()


def post(**fields: str):
    return app.test_client().post("/dls/download", data=encode_form(fields), content_type="application/x-www-form-urlencoded")


def _lines(text: str) -> list[list[str]]:
    return [line.split("\t") for line in text.split("\r\n") if line]


def test_list_returns_the_spanish_black_2_skins() -> None:
    r = post(action="list", attr1="CGEAR2_S", token="NDSx", gamecd="IRDO")
    assert r.status_code == 200
    rows = _lines(r.get_data(as_text=True))
    assert len(rows) == 10
    assert "C036_WK_5_s.bin" in [row[0] for row in rows]
    assert {row[2] for row in rows} == {"CGEAR2_S"}


def test_list_can_be_narrowed_by_id() -> None:
    r = post(action="list", attr1="CGEAR2_S", attr2="36")
    assert r.get_data(as_text=True).startswith("C036_WK_5_s.bin\t\tCGEAR2_S\t36\t\t")


def test_contents_returns_the_file_bytes() -> None:
    expected = next(d for d in DlcList().get_dlc_list("CGEAR2", "S") if d.name == "C036_WK_5_s.bin")
    r = post(action="contents", attr1="CGEAR2_S", contents="C036_WK_5_s.bin")
    assert r.status_code == 200
    assert r.data == expected.path.read_bytes()


@pytest.mark.parametrize("attr1", ["CGEAR_E", "ZUKAN_G", "MUSICAL_S"])
def test_other_dlc_types_are_served(attr1: str) -> None:
    assert post(action="list", attr1=attr1).status_code == 200


@pytest.mark.parametrize("attr1", ["MYSTERY_E", "CGEAR2_X", "cgear2_s", "CGEAR2", "../CGEAR2_S", ""])
def test_everything_else_is_refused(attr1: str) -> None:
    assert post(action="list", attr1=attr1).status_code == 400


@pytest.mark.parametrize("name", ["../../config.py", "..\\json_data\\customize.json", "C036_WK_5_s.bin/..", "nothing.bin", ""])
def test_contents_only_serves_known_names(name: str) -> None:
    assert post(action="contents", attr1="CGEAR2_S", contents=name).status_code in (400, 404)


def test_unknown_action_and_bad_input_are_rejected() -> None:
    assert post(action="count", attr1="CGEAR2_S").status_code == 400
    assert post(action="list", attr1="CGEAR2_S", attr2="abc").status_code == 400
    assert app.test_client().post("/dls/download", data="action=!!!&attr1=@@@").status_code == 400
    assert app.test_client().get("/dls/download").status_code != 200


def test_every_downloadable_pick_has_a_file_on_disk() -> None:
    """A skin the Customize page lists (name and thumbnail in that language) must have a file the server can send."""
    have = {(d.type, d.language, d.name) for d in DlcList().dlc_list}
    checked = 0
    for entry in _PRESENTS.values():
        for _name, rel, thumb in entry["data"].values():
            if rel and thumb:
                dlc_type, folder, name = rel.split("/")
                assert (dlc_type, folder, name) in have, rel
                checked += 1
    assert checked > 100
