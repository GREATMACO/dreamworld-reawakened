"""Requests have a size limit, and pages ask for no script that was never archived."""
import config
from api.server import create_app
from utils.patching import substitutions

client = create_app().test_client()


def test_a_huge_request_is_refused() -> None:
    body = "p=hb&x=" + "a" * config.MAX_BODY_BYTES
    answer = client.post("/api/?p=hb", data=body, content_type="application/x-www-form-urlencoded")
    assert answer.status_code == 413


def test_a_request_as_big_as_a_ds_save_is_taken() -> None:
    body = "x=" + "a" * (512 * 1024)
    answer = client.post("/api/?p=no.such.call", data=body, content_type="application/x-www-form-urlencoded")
    assert answer.status_code == 501


def test_the_support_pages_do_not_ask_for_the_missing_jquery() -> None:
    tag = b'<script type="text/javascript" src="/support/assets/de/js/jquery.min.js"></script>'
    other = b'<script type="text/javascript" src="/support/assets/de/js/local.min.js"></script>'
    assert substitutions._patch_page(tag + other) == other
