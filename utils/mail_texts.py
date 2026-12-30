"""The words of E-Z Mail.

The original sentences were never archived, so these are our own. A mail is stored as the id of its template and the ids
of the chosen words; the text is put together from this file when it is read, so no text of a player is ever kept.
"""

# The word lists, six words each: the question screen shows no more. A word's id is list number * 100 + its position, both from 1.
_WORD_LISTS: dict[str, tuple[str, ...]] = {
    "feeling": ("great", "happy", "excited", "sleepy", "curious", "lucky"),
    "pokemon": ("Pikachu", "Eevee", "Munna", "Snivy", "Tepig", "Oshawott"),
    "activity": ("catching Pokémon", "trading", "battling", "growing Berries", "decorating my room", "exploring"),
    "place": ("Dream Island", "the Berry garden", "the Entree Forest", "the Battle Subway", "Castelia City",
              "Nimbasa City"),
    "thing": ("a Berry", "an item", "a new friend", "a rare Pokémon", "some Dream Points", "a surprise"),
    "time": ("today", "tomorrow", "this weekend", "tonight", "soon"),
}
LIST_NUMBERS = {name: number for number, name in enumerate(_WORD_LISTS, 1)}
WORDS: dict[str, dict[int, str]] = {
    name: {LIST_NUMBERS[name] * 100 + position: word for position, word in enumerate(words, 1)}
    for name, words in _WORD_LISTS.items()
}

GENRES: dict[int, str] = {1: "Say hello", 2: "Dream World", 3: "Battles and trades"}

# "Choose Words": id -> (genre, title, content, word list of blank [:1], of blank [:2], ...)
TEMPLATES: dict[int, tuple[int, str, str, tuple[str, ...]]] = {
    1: (1, "Hello!", "Hi there!\nI feel [:1] [:2].", ("feeling", "time")),
    2: (1, "My favorite", "My favorite Pokémon is [:1].\nI love [:2] with it!", ("pokemon", "activity")),
    3: (2, "Come and visit", "Please visit me [:1].\nLet's go to [:2]!", ("time", "place")),
    4: (2, "Look what I found", "I found [:1] at [:2].\nI feel [:3]!", ("thing", "place", "feeling")),
    5: (3, "Battle me", "Let's battle [:1]!\nI will bring [:2].", ("time", "pokemon")),
    6: (3, "Trade with me", "I am looking for [:1].\nCan we trade [:2]?", ("pokemon", "time")),
}

# "Answer Questions": one category of three questions. The answers are the blanks of its mail.
QUESTION_CATEGORY = 1
QUESTION_CATEGORY_NAME = "My adventure"
QUESTION_TITLE = "My adventure"
QUESTION_CONTENT = "Right now I feel [:1].\nMy partner is [:2].\nI have been busy [:3]."
# question id -> (question, word list of the answers)
QUESTIONS: dict[int, tuple[str, str]] = {
    11: ("How do you feel?", "feeling"),
    12: ("Who is your partner?", "pokemon"),
    13: ("What have you been doing?", "activity"),
}
QUESTION_MAIL_ID = 100  # its template id in the mail table


def lists_of(template_id: int) -> tuple[str, ...]:
    """Return the word list of each blank of a mail."""
    if template_id == QUESTION_MAIL_ID:
        return tuple(word_list for _, word_list in QUESTIONS.values())
    return TEMPLATES[template_id][3]


def render(template_id: int, words: list[int]) -> tuple[str, str]:
    """Return title and text of a mail. KeyError for anything that is not ours."""
    lists = lists_of(template_id)
    if len(words) != len(lists):
        raise KeyError("Wrong number of words")
    if template_id == QUESTION_MAIL_ID:
        title, content = QUESTION_TITLE, QUESTION_CONTENT
    else:
        _, title, content, _ = TEMPLATES[template_id]
    for blank, (word_list, word_id) in enumerate(zip(lists, words, strict=True), 1):
        content = content.replace(f"[:{blank}]", WORDS[word_list][word_id])
    return title, content
