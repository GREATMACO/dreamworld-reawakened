"""The patched SWFs in patches/ match what utils/patching asks for."""
import zlib

import pytest

from utils.patching import SWF_PATHS
from utils.patching.ffdec import _patched_path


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
