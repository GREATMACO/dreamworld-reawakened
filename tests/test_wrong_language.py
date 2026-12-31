"""The archive's German Wi-Fi script is Korean, so the English one is served in its place."""
from utils import assets


def test_the_german_wifi_page_gets_the_english_script(tmp_path, monkeypatch) -> None:
    for lang in ("de", "en"):
        file = tmp_path / lang / "wifi" / "assets" / lang / "js" / "worldbattle.js"
        file.parent.mkdir(parents=True)
        file.write_text(lang)
    monkeypatch.setattr(assets, "site_dir", lambda lang: tmp_path / lang)
    monkeypatch.setattr(assets, "path_inside", lambda root, relative: root / relative)
    found = assets.resolve_static("/wifi/assets/de/js/worldbattle.js")
    assert found and found[0].read_text() == "en"
