from utils.patching.substitutions import _file_subs


def test_ruffle_renders_cheaper_on_high_dpi_screens_only() -> None:
    new = b"".join(sub.new for sub in _file_subs("en")["pgl.js"])
    assert b"quality: window.devicePixelRatio > 1 ? 'low' : 'high'" in new
