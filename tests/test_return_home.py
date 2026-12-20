"""The Dream Island's home button asks before leaving (utils/patching/return_home.py)."""
import zlib
from pathlib import Path

from config import ROOT_DIR
from utils.patching.return_home import _Abc, add_return_home_check
from utils.patching.substitutions import _RETURN_HOME_PATCH, _file_subs

ISLAND = ROOT_DIR / "patches" / "pdw_island.patched.swf"


def test_island_home_button_asks_the_page() -> None:
    data = zlib.decompress(ISLAND.read_bytes()[8:])
    assert b"dsdAskReturnHome" in data and b"dsdReturnHome" in data


def test_patching_twice_changes_nothing() -> None:
    swf = ISLAND.read_bytes()
    assert add_return_home_check(swf) == swf


def test_every_game_embed_script_gets_the_popup() -> None:
    for name in ("swfembed.js", "swfembed2.js", "swfembed3.js"):
        assert _RETURN_HOME_PATCH in _file_subs("en")[name]
    assert b"Do you really wish to return home?" in _RETURN_HOME_PATCH.new


def test_embed_scripts_still_contain_the_anchor() -> None:
    js = ROOT_DIR / "dreamworld_assets" / "shared.pokemon-gl.com" / "src" / "js"
    for path in (js / f"swfembed{n}.js" for n in ("", "2", "3")):
        if path.exists():  # the assets are a submodule
            assert _RETURN_HOME_PATCH.old in path.read_bytes()
