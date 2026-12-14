"""Login and linking calls only via `?p=` in the URL; no seeded accounts."""
from urllib.parse import urlencode

import pytest

from api.server import QUERY_ONLY_APIS, create_app
from utils.account_manager import accounts

app = create_app()


def post(url: str, **body: str) -> int:
    client = app.test_client()
    return client.post(url, data=urlencode(body), content_type="application/x-www-form-urlencoded").status_code


@pytest.mark.parametrize("name", sorted(QUERY_ONLY_APIS))
def test_body_cannot_select_a_guarded_call(name: str) -> None:
    assert post("/api/", p=name) == 403
    assert post("/api/?p=pgl.top.init", p=name) == 403


def test_query_p_still_reaches_login_with_credentials_in_the_body() -> None:
    assert post("/api/?p=pgl.top.login", username="nobody", password="nothing") == 200


def test_other_calls_may_still_send_p_in_the_body() -> None:
    assert post("/api/", p="pdw.home.pdw_timecheck") != 403


def test_a_fresh_database_has_no_accounts() -> None:
    for name in ("Test", "TestMulti"):
        assert accounts.get_account_by_username(name) is None
