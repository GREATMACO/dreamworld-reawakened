"""E-Z Mail (mailer.swf).

Only ids are accepted: a mail template or questions, and one word of the right list for every blank. Any other parameter
is refused, so a player's own text can never get in.
"""
import json
import re

from flask import request

from api.routes import Query, endpoint, query_id, query_int
from game_sync_server.entralinked.utility.db_manager import db
from utils import mail, save_data, text
from utils.account_manager import accounts
from utils.constants import DreamPalStatus
from utils.mail import mails
from utils.mail_texts import (QUESTION_CATEGORY, QUESTION_MAIL_ID, category_name, genres, lists_of, questions,
                              render, templates, words)
from utils.pals import are_game_pals

_WORD_LIMIT = 8  # more blanks than any mail has


def _require_own_page() -> None:
    """Refuse a change asked for by another site. SameSite=Lax lets other hosts of the same domain and plain links through."""
    if request.headers.get("Sec-Fetch-Site") not in (None, "same-origin"):
        raise ValueError("Asked from another site")


def _ids(query: Query, name: str, *others: str) -> list[int]:
    """Return name[0], name[1], ... as ids, and refuse every parameter that is neither one of them nor in `others`."""
    values = []
    while len(values) < _WORD_LIMIT and f"{name}[{len(values)}]" in query:
        values.append(query_id(query, f"{name}[{len(values)}]"))
    expected = {"p", *others, *(f"{name}[{i}]" for i in range(len(values)))}
    if None in values or set(query) - expected:
        raise ValueError("Not a mail of ours")
    return values


def _member(gscd: str) -> dict:
    return save_data.read_member(gscd)


def _plain(value: object) -> str:
    """Text for the Flash pages, which show it as HTML."""
    return re.sub(r"[<>&]", "", str(value or ""))


def _recipient(query: Query) -> str:
    other = db.find_gscd(query_id(query, "friend_id") or 0)
    if other is None:
        raise ValueError("No such player")
    return other


# ---- lists ----

def _pal_page(query: Query, gscds: list[str], game: bool) -> dict:
    """Return a page of a roster of the send screen. sort 2 is by name, sort 4 by country."""
    pals = [_member(pal) for pal in gscds]
    by_name = lambda member: _plain(member.get("pgl_name")).casefold()
    pals.sort(key=(lambda m: (m.get("country_id") or 0, by_name(m))) if query_int(query, "sort", 2) == 4 else by_name,
              reverse=query_int(query, "dir", 0) == 1)
    offset = max(query_int(query, "offset", 0), 0)
    page = pals[offset:offset + max(query_int(query, "rowcount", 11), 0)]
    return {"cnt": len(pals), "list": [{
        "friend_id": member["member_savedata_id"], "member_savedata_id": member["member_savedata_id"],
        "member_id": member.get("member_id"), "pgl_name": _plain(member.get("pgl_name")),
        "avator_id": member.get("avator_id"), "country_id": member.get("country_id"),
        "country_name": text.lookup_str("country", member.get("country_id") or 0),
        "island_id": member.get("island_id", 0), "relation": 1, "last_accessed_at": member.get("last_up_time_strict", ""),
        "is_pdw": "0" if game else "1", "is_gts": "0", "is_ds": "1" if game else "0",
    } for member in page]}


@endpoint("pgl.mail.pdw_friend_list")
def pdw_friend_list(query: Query) -> dict:
    """Return a page of the Dream Pals the player can write to."""
    return _pal_page(query, mail.dream_recipients(save_data.require_gscd()), game=False)


@endpoint("pgl.mail.friend_list")
def friend_list(query: Query) -> dict:
    """Return a page of the Game Pals the player can write to."""
    return _pal_page(query, mail.game_recipients(save_data.require_gscd()), game=True)


def _box(query: Query, box: str) -> list[dict]:
    me = save_data.require_gscd()
    answer = []
    for row in mails.month(me, box, query_int(query, "year", 0), query_int(query, "month", 0)):
        other = row["sender"] if box == "received" else row["recipient"]
        if not mail.may_exchange(me, other):
            continue
        member = _member(other)
        title, body = render(row["template_id"], json.loads(row["words"]))
        answer.append({
            "mail_id": row["mail_id"], "mail_content_id": row["template_id"], "title": title, "body": body,
            "is_read": "1" if row["is_read"] else "0", "created_at": row["created_at"], "disable_flag": "0",
            "from_member_savedata_id": member["member_savedata_id"] if box == "received" else None,
            "to_member_savedata_id": member["member_savedata_id"] if box == "sent" else None,
            "friend_id": member["member_savedata_id"], "pgl_name": _plain(member.get("pgl_name")),
            "is_pdw": "1" if db.dream_pal_status(me, other) == DreamPalStatus.PALS else "0", "is_gts": "0",
            "is_ds": "1" if are_game_pals(me, other) else "0",
        })
    return answer


@endpoint("pgl.mail.mail_receive_list")
def mail_receive_list(query: Query) -> list[dict]:
    return _box(query, "received")


@endpoint("pgl.mail.mail_send_list", methods=("POST",))
def mail_send_list(query: Query) -> list[dict]:
    return _box(query, "sent")


# ---- choosing words ----

@endpoint("pgl.mail.mail_genre_list", methods=("POST",))
def mail_genre_list(_query: Query) -> list[dict]:
    return [{"mail_genre_id": genre, "mail_type": 1, "mail_genre_name": name} for genre, name in genres().items()]


@endpoint("pgl.mail.mail_template_list")
def mail_template_list(query: Query) -> list[dict]:
    genre = query_id(query, "mail_genre_id")
    return [{
        "mail_template_id": template, "mail_genre_id": genre, "title": title, "content": content, "mail_type": 1,
        "substitution": [{"id": blank, "text": "[<a></a>]"} for blank in range(1, len(lists) + 1)],
    } for template, (of_genre, title, content, lists) in templates().items() if of_genre == genre]


@endpoint("pgl.mail.mail_template_choice_list")
def mail_template_choice_list(query: Query) -> list[dict]:
    lists = templates()[query_id(query, "mail_template_id")][3]
    blank = query_id(query, "mail_choice_no")
    if blank is None or not 1 <= blank <= len(lists):
        raise ValueError("No such blank")
    return [{
        "mail_template_choice_id": word_id, "mail_choice_category_id": word_id, "choice_label": word,
        "category_label": lists[blank - 1], "substitution": f"<a>{word}</a>",
    } for word_id, word in words(lists[blank - 1]).items()]


@endpoint("pgl.mail.mail_send_insert", methods=("POST",))
def mail_send_insert(query: Query) -> dict:
    _require_own_page()
    chosen = _ids(query, "choice", "friend_id", "mail_content_id")
    template = query_id(query, "mail_content_id")
    if template not in templates():
        raise ValueError("No such mail")
    mail.send(save_data.require_gscd(), _recipient(query), template, chosen)
    return {}


# ---- answering questions ----

@endpoint("pgl.mail.mail_question_list")
def mail_question_list(query: Query) -> list[dict]:
    """level_id 0: the categories, 1: the questions of category owner_id, 2: the answers to question owner_id."""
    level, owner = query_id(query, "level_id"), query_id(query, "owner_id")
    if level == 0:
        entries = {QUESTION_CATEGORY: category_name()}
    elif level == 1 and owner == QUESTION_CATEGORY:
        entries = {question_id: question for question_id, (question, _) in questions().items()}
    elif level == 2 and owner in questions():
        entries = words(questions()[owner][1])
    else:
        raise ValueError("No such question")
    return [{"mail_question_id": entry, "question_body": body, "level": level, "owner_question_id": owner,
             "mail_template_id": QUESTION_MAIL_ID} for entry, body in entries.items()]


def _answers(query: Query) -> list[int]:
    """The page sends the category as question[0], then one answer for every question."""
    category, *answers = _ids(query, "question", "friend_id") or [None]
    if category != QUESTION_CATEGORY or len(answers) != len(lists_of(QUESTION_MAIL_ID)):
        raise ValueError("Not every question is answered")
    return answers


@endpoint("pgl.mail.questionmail_send_confirm", methods=("POST",))
def questionmail_send_confirm(query: Query) -> list[dict]:
    return [{"question_mail": render(QUESTION_MAIL_ID, _answers(query))[1]}]


@endpoint("pgl.mail.questionmail_send_insert", methods=("POST",))
def questionmail_send_insert(query: Query) -> dict:
    _require_own_page()
    answers = _answers(query)
    mail.send(save_data.require_gscd(), _recipient(query), QUESTION_MAIL_ID, answers)
    return {}


# ---- reading and deleting ----

@endpoint("pgl.mail.mail_read_update", methods=("POST",))
def mail_read_update(query: Query) -> dict:
    """The page sends every mail it has ever opened in this browser."""
    _require_own_page()
    me = save_data.require_gscd()
    ids = [query_id(query, name) for name in query if re.fullmatch(r"mail_id\[[0-9]{1,4}\]", name)]
    mails.mark_read(me, [mail_id for mail_id in ids if mail_id is not None])
    return {}


@endpoint("pgl.mail.mail_delete")
def mail_delete(query: Query) -> dict:
    _require_own_page()
    mail_id = query_id(query, "mail_id")
    if mail_id is None:
        raise ValueError("No such mail")
    mails.delete(save_data.require_gscd(), mail_id)
    return {}
