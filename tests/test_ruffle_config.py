from utils.patching.substitutions import _file_subs


def _new_pgl_js() -> bytes:
    return b"".join(sub.new for sub in _file_subs("en")["pgl.js"])


def test_ruffle_renders_cheaper_on_high_dpi_screens_only() -> None:
    assert b"quality: window.devicePixelRatio > 1 ? 'low' : 'high'" in _new_pgl_js()


def test_ruffle_settings_can_be_tried_with_url_switches() -> None:
    new = _new_pgl_js()
    for part in (b"low', 'medium', 'high', 'best'", b"wgpu-webgl', 'webgl', 'canvas'",
                 b"preferredRenderer", b"fps=1", b"localStorage"):
        assert part in new


def test_page_can_reload_after_n_closed_games() -> None:
    new = _new_pgl_js()
    for part in (b"window.dsdGameClosed", b"rl=", b"dw_games", b"location.reload()"):
        assert part in new
