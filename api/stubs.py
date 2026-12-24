"""Endpoints the client calls that aren't implemented yet: they answer with {}, or with a list that is empty.

Placeholders that return made-up data live with the real endpoints of their module, and
their docstrings say they return a placeholder.
"""
from datetime import datetime

from api.routes import Query, endpoint
from utils import save_data

EMPTY_STUBS = {
    "GET": (
        "hb",  # heartbeat
        "gbu.journal.season_list",
        "gbu.worldbattle.get_battle_history",
        "pdw.croft.tutorial_start",
        "pdw.croft.tutorial_end",
        "pdw.home.my_bridge",
        "pgl.news.news_list",
    ),
    "POST": (
        "pgl.member.profile.pdw_login",
    ),
}

# What this server has no data for. The pages need these shapes to say so; {} or a 501 breaks them.
EMPTY_LISTS: dict[str, dict[str, object]] = {
    "GET": {
        "gbu.worldbattle.worldbattle_list": [],  # Wi-Fi Competitions
        "gts.journal.trade_list": {"trade_list": []},  # the trades on the home page's map
        "pdw.campaign.campaign_list": {"campaign_list": []},  # Promotions
        "pdw.home.campaign_island_list": {"campaign_island_list": []},  # the special homes
        "pgl.mail.friend_list": {"cnt": 0, "list": []},  # E-Z Mail, whose texts were not archived
        "pgl.mail.mail_question_list": [],
        "pgl.mail.mail_receive_list": [],
    },
    "POST": {
        "pgl.mail.mail_genre_list": [],
        "pgl.mail.mail_send_list": [],
    },
}


def empty_response(_query: Query) -> dict:
    """Return an empty response. Every name in EMPTY_STUBS shares this handler."""
    return {}


for _method, _names in EMPTY_STUBS.items():
    for _name in _names:
        endpoint(_name, methods=(_method,))(empty_response)

for _method, _answers in EMPTY_LISTS.items():
    for _name, _answer in _answers.items():
        endpoint(_name, methods=(_method,))(lambda _query, answer=_answer: answer)


@endpoint("gts.profile.gts_history")
def gts_history(_query: Query) -> dict:
    """Return a My Page trade history without trades."""
    now = datetime.strptime(save_data.now_jst_str(), "%Y-%m-%d %H:%M:%S")
    return {
        "last_batchtime": dict(zip(("yyyy", "mm", "dd", "hh", "mi"), now.strftime("%Y %m %d %H %M").split(), strict=True)),
        "trade_history":  [],
        "bookmark_list":  [],
    }
