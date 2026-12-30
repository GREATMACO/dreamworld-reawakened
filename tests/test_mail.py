"""E-Z Mail: ids only, between Dream Pals only, with privacy, blocks, limits and deleting."""
import pytest

from tests.test_blocks import apply, befriend, block, unblock
from tests.test_two_players import Player, players  # noqa: F401  (players is a fixture)
from game_sync_server.entralinked.utility.db_manager import db
from game_sync_server.entralinked.utility.gsid_utility import gscd_to_gsid, gsid_to_gscd
from utils import mail, mail_texts, save_data
from utils.account_manager import accounts
from utils.blocks import blocks


@pytest.fixture(autouse=True)
def clean():
    blocks.create_table()
    mail.mails.create_table()

    def wipe() -> None:
        unblock()
        with db._conn as conn:
            for table in ("dream_pals", "footprints", "dsd_mail"):
                conn.execute(f"DELETE FROM {table}")
    wipe()
    yield
    wipe()


def now() -> dict:
    year, month = save_data.today_jst_str().split("-")[:2]
    return {"year": int(year), "month": int(month)}


def inbox(player: Player) -> list[dict]:
    return player.get("pgl.mail.mail_receive_list", **now())


def outbox(player: Player) -> list[dict]:
    return player.post("pgl.mail.mail_send_list", **now())


def send(me: Player, other: Player, template: int = 1, **extra: object) -> None:
    me.post("pgl.mail.mail_send_insert", friend_id=other.id, mail_content_id=template,
            **{"choice[0]": 101, "choice[1]": 601, **extra})


def send_refused(me: Player, other_id: object, **data: object) -> bool:
    return me.refused("post", "pgl.mail.mail_send_insert", **{
        "friend_id": other_id, "mail_content_id": 1, "choice[0]": 101, "choice[1]": 601, **data})


def stored() -> int:
    return db._conn.execute("SELECT COUNT(*) FROM dsd_mail").fetchone()[0]


def test_a_mail_arrives_with_our_words(players) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    assert [pal["pgl_name"] for pal in ash.get("pgl.mail.pdw_friend_list", offset=0, rowcount=11)["list"]] == ["Gary"]
    send(ash, gary)
    [got] = inbox(gary)
    assert (got["title"], got["body"], got["pgl_name"], got["is_read"]) == (
        "Hello!", "Hi there!\nI feel great today.", "Ash", "0")
    assert [m["body"] for m in outbox(ash)] == [got["body"]]
    assert inbox(ash) == outbox(gary) == []
    assert mail.unread_count(gary.gscd) == 1
    ash.post("pgl.mail.mail_read_update", **{"mail_id[0]": got["mail_id"]})
    assert inbox(gary)[0]["is_read"] == "0"  # only the recipient marks it
    gary.post("pgl.mail.mail_read_update", **{"mail_id[0]": got["mail_id"]})
    assert inbox(gary)[0]["is_read"] == "1" and mail.unread_count(gary.gscd) == 0
    assert stored() == 1 and db._conn.execute("SELECT words FROM dsd_mail").fetchone()[0] == "[101, 601]"


def test_every_word_of_every_mail_renders() -> None:
    for template in [*mail_texts.TEMPLATES, mail_texts.QUESTION_MAIL_ID]:
        for i in range(max(len(words) for words in mail_texts.WORDS.values())):
            ids = [list(mail_texts.WORDS[n])[min(i, len(mail_texts.WORDS[n]) - 1)] for n in mail_texts.lists_of(template)]
            assert "[:" not in mail_texts.render(template, ids)[1]


def test_choosing_words(players) -> None:  # noqa: F811
    ash, _ = players
    genres = ash.post("pgl.mail.mail_genre_list")
    for genre in genres:
        for template in ash.get("pgl.mail.mail_template_list", mail_genre_id=genre["mail_genre_id"]):
            for blank in template["substitution"]:
                assert ash.get("pgl.mail.mail_template_choice_list", mail_template_id=template["mail_template_id"],
                               mail_choice_no=blank["id"])


@pytest.mark.parametrize("data", [
    {"choice[0]": "you are ugly"}, {"choice[0]": 999}, {"choice[0]": 201}, {"choice[0]": -101},
    {"choice[2]": 101}, {"mail_content_id": 99}, {"mail_content_id": 100}, {"mail_content_id": "x"},
    {"title": "you are ugly"}, {"body": "you are ugly"}, {"content": "x"}, {"choice[9]": "x"}, {"choice": "x"},
])
def test_free_text_and_unknown_ids_are_refused(players, data) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    assert send_refused(ash, gary.id, **data)
    assert stored() == 0


def test_a_missing_word_is_refused(players) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    assert ash.refused("post", "pgl.mail.mail_send_insert", friend_id=gary.id, mail_content_id=1, **{"choice[0]": 101})
    assert stored() == 0


def test_only_dream_pals(players) -> None:  # noqa: F811
    ash, gary = players
    assert send_refused(ash, gary.id) and send_refused(ash, ash.id) and send_refused(ash, 123456)
    ash.post("pdw.home.friend_request", friend_member_savedata_id=gary.id)  # asked is not yet a pal
    assert send_refused(ash, gary.id) and send_refused(gary, ash.id)
    assert ash.get("pgl.mail.pdw_friend_list") == {"cnt": 0, "list": []}
    assert stored() == 0


@pytest.mark.parametrize("who", ["Ash", "Gary"])
def test_privacy_nobody_sends_and_receives_nothing(players, who) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    send(ash, gary)
    send(gary, ash)
    accounts.set_privacy(who, "pgl_privacy", "nobody")
    for me, other in ((ash, gary), (gary, ash)):
        assert send_refused(me, other.id)
        assert inbox(me) == outbox(me) == []
        assert me.get("pgl.mail.pdw_friend_list")["cnt"] == 0
        assert mail.unread_count(me.gscd) == 0
    accounts.set_privacy(who, "pgl_privacy", "friends")
    assert len(inbox(gary)) == 1
    send(ash, gary)


@pytest.mark.parametrize("direction", ["ash blocks gary", "gary blocks ash"])
def test_blocking_cuts_both_ways(players, direction) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    send(ash, gary)
    send(gary, ash)
    apply(direction)
    for me, other in ((ash, gary), (gary, ash)):
        assert send_refused(me, other.id)
        assert inbox(me) == outbox(me) == []
        assert me.get("pgl.mail.pdw_friend_list")["cnt"] == 0
    unblock()
    assert len(inbox(gary)) == 1


def test_limits_hold_after_deleting(players) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    for _ in range(mail.SENT_PER_PAL_PER_DAY):
        send(ash, gary)
    for got in outbox(ash):
        ash.get("pgl.mail.mail_delete", mail_id=got["mail_id"])
    assert send_refused(ash, gary.id)
    send(gary, ash)  # the other one has their own limit
    for i in range(mail.SENT_PER_DAY - mail.SENT_PER_PAL_PER_DAY):
        mail.mails.add(ash.gscd, f"OTHER{i}", 1, [101, 601])
    with pytest.raises(ValueError):
        mail.mails.add(ash.gscd, "OTHER99", 1, [101, 601])


def test_deleting_is_only_for_your_own_box(players) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    send(ash, gary)
    [got] = inbox(gary)
    mail.mails.add("OTHER1", "OTHER2", 1, [101, 601])
    foreign = got["mail_id"] + 1
    for me in (ash, gary):
        assert me.refused("get", "pgl.mail.mail_delete", mail_id=foreign)
    gary.get("pgl.mail.mail_delete", mail_id=got["mail_id"])
    assert inbox(gary) == [] and len(outbox(ash)) == 1


def test_another_site_cannot_send_or_delete(players) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    send(ash, gary)
    [got] = inbox(gary)
    for site in ("cross-site", "same-site", "none"):
        headers = {"Sec-Fetch-Site": site}
        assert gary.client.get("/api/", headers=headers,
                               query_string={"p": "pgl.mail.mail_delete", "mail_id": got["mail_id"]}).status_code == 400
        assert ash.client.post("/api/", headers=headers, data={
            "p": "pgl.mail.mail_send_insert", "friend_id": gary.id, "mail_content_id": 1,
            "choice[0]": 101, "choice[1]": 601}).status_code == 400
    assert len(inbox(gary)) == 1 and stored() == 1


def test_old_mail_goes_and_the_inbox_is_capped(players, monkeypatch) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    with db._conn as conn:
        for i in range(mail.INBOX_LIMIT + 5):
            conn.execute("INSERT INTO dsd_mail (sender, recipient, template_id, words, created_at) VALUES (?, ?, 1, ?, ?)",
                         (ash.gscd, gary.gscd, "[101, 601]", save_data.now_jst_str()[:4] + "-01-01 00:00:00"))
    monkeypatch.setattr(mail, "KEEP_DAYS", 100000)
    send(ash, gary)
    assert stored() == mail.INBOX_LIMIT
    monkeypatch.setattr(mail, "KEEP_DAYS", 30)
    with db._conn as conn:
        conn.execute("UPDATE dsd_mail SET created_at = '2020-01-01 00:00:00'")
    assert inbox(gary) == [] and stored() == 0


def test_erasing_a_save_erases_its_mail(players) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    mail.mails.add("GONE000001", gary.gscd, 1, [101, 601])
    db.write_gscd("GONE000001")
    with db._conn as conn:
        conn.execute("DELETE FROM player_saves WHERE gscd = 'GONE000001'")
    assert stored() == 0


def test_answering_questions(players) -> None:  # noqa: F811
    ash, gary = players
    befriend(ash, gary)
    [category] = ash.get("pgl.mail.mail_question_list", level_id=0, owner_id=0)
    questions = ash.get("pgl.mail.mail_question_list", level_id=1, owner_id=category["mail_question_id"])
    # as the page sends it: the category first, then the answers
    answers = {"question[0]": category["mail_question_id"], **{
        f"question[{i}]": ash.get("pgl.mail.mail_question_list", level_id=2,
                                  owner_id=q["mail_question_id"])[0]["mail_question_id"]
        for i, q in enumerate(questions, 1)}}
    [confirm] = ash.post("pgl.mail.questionmail_send_confirm", friend_id=gary.id, **answers)
    ash.post("pgl.mail.questionmail_send_insert", friend_id=gary.id, **answers)
    assert inbox(gary)[0]["body"] == confirm["question_mail"]
    assert ash.refused("post", "pgl.mail.questionmail_send_insert", friend_id=gary.id,
                       **{**answers, "question[1]": "text"})
    assert ash.refused("post", "pgl.mail.questionmail_send_insert", friend_id=gary.id, text="x", **answers)
    assert stored() == 1


def test_logged_out_gets_nothing(players) -> None:  # noqa: F811
    ash, _ = players
    client = ash.client.application.test_client()
    for call in ("mail_receive_list", "pdw_friend_list"):
        assert client.get("/api/", query_string={"p": f"pgl.mail.{call}"}).status_code == 400


def test_game_pals_write_to_each_other_without_being_dream_pals(players) -> None:  # noqa: F811
    ash = Player("Brock", gsid_to_gscd(80000001), 7101)  # real Game Sync IDs: a Pal Pad holds their number
    gary = Player("May", gsid_to_gscd(80000002), 7102)

    def game_tab(player: Player) -> list[tuple[str, str]]:
        answer = player.get("pgl.mail.friend_list", offset=0, rowcount=7, sort=2, dir=0)
        return [(pal["pgl_name"], pal["is_ds"]) for pal in answer["list"]]

    db.set_pal_pad(ash.gscd, [gscd_to_gsid(gary.gscd)])
    assert game_tab(ash) == [] and send_refused(ash, gary.id)  # one side alone is nothing
    db.set_pal_pad(gary.gscd, [gscd_to_gsid(ash.gscd)])
    assert game_tab(ash) == [("May", "1")]
    assert ash.get("pgl.mail.pdw_friend_list", offset=0, rowcount=11)["cnt"] == 0
    send(ash, gary)
    assert [(m["is_ds"], m["is_pdw"]) for m in inbox(gary)] == [("1", "0")]
    block("May", "Brock")
    assert game_tab(ash) == [] and send_refused(ash, gary.id) and inbox(gary) == []
    db.set_pal_pad(ash.gscd, [])
    db.set_pal_pad(gary.gscd, [])
