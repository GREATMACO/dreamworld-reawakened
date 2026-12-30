"""The patched SWFs in patches/ match what utils/patching asks for."""
import zlib

import pytest

from utils.patching import SWF_PATHS
from utils.patching.ffdec import _patched_path
from utils.patching.swf_patches import INSERTIONS, _discardTree


def swf_body(name: str) -> bytes:
    data = _patched_path(name).read_bytes()
    return zlib.decompress(data[8:]) if data[:3] == b"CWS" else data[8:]


@pytest.mark.parametrize("name", sorted(SWF_PATHS))
def test_every_patched_swf_is_there(name: str) -> None:
    assert swf_body(name)


def test_island_scenes_are_clicked_by_their_outline() -> None:
    """Ruffle ignores Sprite.hitArea, see _courseData_clickOutlines_patch."""
    assert b"clickOutlines" in swf_body("pdw_island.swf")


def test_korean_promise_screen_listens_on_the_clip() -> None:
    """Ruffle hands out the wrong frame's button after gotoAndStop(), see _Opening_click_patch."""
    assert b"mouseChildren" in swf_body("pdw_opening.swf")  # the original never uses it


def test_wrapped_texts_keep_their_letters() -> None:
    """Ruffle cuts off the first letter behind some line breaks, see _FontManager_keepLetters_patch."""
    assert b"keepLetters" in swf_body("main.swf")


def test_font_ranges_survive_the_recompilation() -> None:
    """FontManager picks the font by this pattern; ffdec has to write its Korean range back unchanged."""
    assert "[ㄱ-ㅣ가-힝]+".encode() in swf_body("main.swf")


@pytest.mark.parametrize(("name", "words"), [
    ("main.swf", ["_hourEnd", "_warnings"]),  # the hour of play is measured with the clock, see _PDWEnterCheck_*
    ("pdw_main.swf", ["discardTree", "dsdSkipOpening"]),  # a screen that was left has nothing to run; no intro after our reload
    ("pdw_home.swf", ["discardTree", "dsdHomeScreens"]),  # the home keeps its screens
    ("pdw_island.swf", ["discardTree", "dsdAreas",  # one copy of an area's pictures
                        "restScenes", "prepareRest",  # scenes that are not on the screen are taken apart
                        "hideFarObjects"]),  # the gem game's level
])
def test_the_screens_do_not_pile_up(name: str, words: list[str]) -> None:
    """Every trip to the island left more to run and to remember, until a reload was needed after each of them."""
    body = swf_body(name)
    for word in words:
        assert word.encode() in body, word


@pytest.mark.parametrize("name", ["pdw_home.swf", "pdw_island.swf", "pdw_main.swf"])
def test_the_treasure_chest_is_not_taken_apart(name: str) -> None:
    """The ice cream game puts the only chest into itself. Taken apart with the game it stayed invisible, and nobody could
    choose a Berry at the Tree of Dreams any more, see _discardTree."""
    assert b"chest_main" in swf_body(name)


def test_taking_a_screen_apart_never_stops_the_game() -> None:
    """getChildAt() gives null for a clip that was not built yet. Asking it for its name threw in the middle of closing a mini
    game: the game was gone, the island never came back, and the player saw a white screen (2026-12-28)."""
    loop = _discardTree[_discardTree.index("while(i >= 0)"):]
    assert loop.index("try") < loop.index("getChildAt") < loop.index("if(child && child.name") < loop.index("catch(error:Error)")
    assert loop.count("getChildAt") == 1  # nothing outside of the check
    for name in ("pdw_home.swf", "pdw_island.swf", "pdw_main.swf"):
        users = [i for i in INSERTIONS[name] if "function discardTree(" in i.replacement]
        assert users and all(_discardTree in i.replacement for i in users)


def test_pokemon_rest_while_nobody_sees_them() -> None:
    """Every Pokemon that was left kept moving by script, a few more after each trip, see _PokemonAnimator_play_patch."""
    body = swf_body("poke.swf")
    for word in ("wanted", "startFrame", "addedToStageHandler", "removedFromStageHandler"):
        assert word.encode() in body, word
    animators = {insertion.class_path for insertion in INSERTIONS["poke.swf"] if insertion.class_path.endswith("PokemonAnimator")}
    assert len(animators) == 2  # poke.swf has the renderer twice


def test_time_is_up_replaces_an_open_warning() -> None:
    """The exit dialog waited behind the warning for as long as nobody clicked, see _PDW_exitAlert_patch."""
    exits = [insertion for insertion in INSERTIONS["pdw.swf"] if "PDW_EXIT_ALERT" in insertion.old]
    assert len(exits) == 2 and all("closeNotificationAlertSleep" in insertion.replacement for insertion in exits)


def test_every_patched_class_is_in_its_swf() -> None:
    """patches/*.patched.swf are made by ffdec and committed; each class a patch touches has to be in there."""
    for name, insertions in INSERTIONS.items():
        body = swf_body(name)
        for class_name in {insertion.class_path.rsplit(".", 1)[-1] for insertion in insertions}:
            assert class_name.encode() in body, (name, class_name)


def test_sign_up_on_the_promotions_page_stays_here() -> None:
    assert b"_brank" in swf_body("campaign.swf")  # still there for the promotions' own links
    [patch] = [insertion for insertion in INSERTIONS["campaign.swf"] if "_brank" in insertion.old]
    assert patch.replacement == 'PokemonBridge.href("/","_self");'


def test_promotion_texts_in_japanese_and_korean_go_through_the_font_manager() -> None:
    """Their text fields hold Latin letters only: the list showed every title as "()"."""
    fields = [insertion for insertion in INSERTIONS["campaign.swf"] if "FontManager.setText" in insertion.replacement]
    assert len(fields) == 4
    assert all('"ja"' in insertion.replacement and '"ko"' in insertion.replacement and insertion.old in insertion.replacement
               for insertion in fields)
