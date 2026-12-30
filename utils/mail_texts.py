"""The words of E-Z Mail.

The original sentences were never archived, so these are our own. A mail is stored as the id of its template and the ids
of the chosen words; the text is put together from this file when it is read, so no text of a player is ever kept.
Each language has its own sentences; city, forest and Pokémon names are the games' own.
"""
from utils.language import current_language
from utils.text import lookup_str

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


# The other site languages, in the same order as above. Sentences are built as "label: word" so every word fits its blank.
_POKEMON = (25, 133, 517, 495, 498, 501)  # national numbers of the "pokemon" list; their names come from raw_text

_OTHER: dict[str, dict] = {
    "de": {
        "words": {
            "feeling": ("super", "fröhlich", "aufgeregt", "müde", "neugierig", "glücklich"),
            "activity": ("Pokémon fangen", "Tauschen", "Kämpfen", "Beeren züchten", "Zimmer einrichten", "Erkunden"),
            "place": ("Trauminsel", "Beerengarten", "Kontaktebenenhain", "Kampfmetro", "Stratos City", "Rayono City"),
            "thing": ("eine Beere", "ein Item", "ein neuer Freund", "ein seltenes Pokémon", "Traumpunkte", "eine Überraschung"),
            "time": ("heute", "morgen", "am Wochenende", "heute Abend", "bald"),
        },
        "genres": ("Hallo sagen", "Traumwelt", "Kämpfe und Tausch"),
        "templates": (
            ("Hallo!", "Hallo!\nStimmung [:2]: [:1]."),
            ("Mein Liebling", "Mein Lieblings-Pokémon ist [:1].\nAm schönsten mit ihm: [:2]!"),
            ("Komm vorbei", "Besuch mich [:1].\nTreffpunkt: [:2]!"),
            ("Schau mal", "Gefunden: [:1]!\nOrt: [:2].\nStimmung: [:3]."),
            ("Kämpf mit mir", "Kampf [:1]?\nIch bringe [:2] mit."),
            ("Tausch mit mir", "Ich suche [:1].\nTauschen wir [:2]?"),
        ),
        "category": "Mein Abenteuer",
        "content": "Stimmung: [:1].\nPartner: [:2].\nZuletzt: [:3].",
        "questions": ("Wie ist deine Stimmung?", "Wer ist dein Partner?", "Was hast du zuletzt gemacht?"),
    },
    "fr": {
        "words": {
            "feeling": ("super", "joie", "à fond", "dodo", "curiosité", "chance"),
            "activity": ("capturer des Pokémon", "faire des échanges", "combattre", "cultiver des Baies", "décorer ma chambre", "explorer"),
            "place": ("Île des Rêves", "Jardin de Baies", "Forêt du Heylink", "Métro de Combat", "Volucité", "Méanville"),
            "thing": ("une Baie", "un objet", "un nouvel ami", "un Pokémon rare", "des Points Rêve", "une surprise"),
            "time": ("aujourd'hui", "demain", "ce week-end", "ce soir", "bientôt"),
        },
        "genres": ("Dire bonjour", "Monde des Rêves", "Combats et échanges"),
        "templates": (
            ("Salut !", "Salut !\nHumeur [:2] : [:1]."),
            ("Mon préféré", "Mon Pokémon préféré : [:1].\nAvec lui, j'adore [:2] !"),
            ("Viens me voir", "Passe me voir [:1].\nRendez-vous : [:2] !"),
            ("Regarde", "Trouvé : [:1] !\nLieu : [:2].\nHumeur : [:3]."),
            ("Combat ?", "Un combat [:1] ?\nJ'amène [:2]."),
            ("Échange ?", "Je cherche [:1].\nOn échange [:2] ?"),
        ),
        "category": "Mon aventure",
        "content": "Humeur : [:1].\nPartenaire : [:2].\nDernièrement : [:3].",
        "questions": ("Ton humeur ?", "Qui est ton partenaire ?", "Qu'as-tu fait dernièrement ?"),
    },
    "it": {
        "words": {
            "feeling": ("super", "gioia", "a mille", "sonno", "curiosità", "fortuna"),
            "activity": ("catturare Pokémon", "fare scambi", "lottare", "coltivare Bacche", "arredare la stanza", "esplorare"),
            "place": ("Isola dei sogni", "Orto delle Bacche", "Bosco Intramondo", "Metrò Lotta", "Austropoli", "Sciroccopoli"),
            "thing": ("una Bacca", "uno strumento", "un nuovo amico", "un Pokémon raro", "Punti sogno", "una sorpresa"),
            "time": ("oggi", "domani", "nel weekend", "stasera", "presto"),
        },
        "genres": ("Saluti", "Mondo dei sogni", "Lotte e scambi"),
        "templates": (
            ("Ciao!", "Ciao!\nUmore [:2]: [:1]."),
            ("Il mio preferito", "Il mio Pokémon preferito: [:1].\nCon lui adoro [:2]!"),
            ("Vieni a trovarmi", "Passa a trovarmi [:1].\nCi vediamo qui: [:2]!"),
            ("Guarda un po'", "Ho trovato: [:1]!\nDove: [:2].\nUmore: [:3]."),
            ("Lottiamo", "Lotta [:1]?\nPorto [:2]."),
            ("Scambiamo", "Cerco [:1].\nScambiamo [:2]?"),
        ),
        "category": "La mia avventura",
        "content": "Umore: [:1].\nCompagno: [:2].\nUltimamente: [:3].",
        "questions": ("Di che umore sei?", "Chi è il tuo compagno?", "Cosa hai fatto ultimamente?"),
    },
    "es": {
        "words": {
            "feeling": ("genial", "alegría", "a tope", "sueño", "curiosidad", "suerte"),
            "activity": ("atrapar Pokémon", "intercambiar", "combatir", "cultivar Bayas", "decorar mi cuarto", "explorar"),
            "place": ("Isla Ensueño", "Huerto de Bayas", "Bosque Nexo", "Metro Batalla", "Ciudad Porcelana", "Ciudad Mayólica"),
            "thing": ("una Baya", "un objeto", "un nuevo amigo", "un Pokémon raro", "Puntos Oníricos", "una sorpresa"),
            "time": ("hoy", "mañana", "este finde", "esta noche", "pronto"),
        },
        "genres": ("Saludar", "Mundo de los Sueños", "Combates e intercambios"),
        "templates": (
            ("¡Hola!", "¡Hola!\nÁnimo [:2]: [:1]."),
            ("Mi favorito", "Mi Pokémon favorito: [:1].\n¡Con él me encanta [:2]!"),
            ("Ven a verme", "Visítame [:1].\n¡Nos vemos aquí: [:2]!"),
            ("Mira esto", "He encontrado: [:1].\nLugar: [:2].\nÁnimo: [:3]."),
            ("Combate", "¿Combatimos [:1]?\nLlevaré a [:2]."),
            ("Intercambio", "Busco a [:1].\n¿Intercambiamos [:2]?"),
        ),
        "category": "Mi aventura",
        "content": "Ánimo: [:1].\nCompañero: [:2].\nÚltimamente: [:3].",
        "questions": ("¿Qué tal de ánimo?", "¿Quién es tu compañero?", "¿Qué has hecho últimamente?"),
    },
    "ja": {
        "words": {
            "feeling": ("さいこう", "うれしい", "わくわく", "ねむい", "きになる", "ラッキー"),
            "activity": ("ポケモンゲット", "こうかん", "バトル", "きのみそだて", "へやのもようがえ", "たんけん"),
            "place": ("ゆめしま", "きのみのはたけ", "ハイリンクのもり", "バトルサブウェイ", "ヒウンシティ", "ライモンシティ"),
            "thing": ("きのみ", "どうぐ", "あたらしいともだち", "めずらしいポケモン", "ゆめポイント", "びっくりするもの"),
            "time": ("きょう", "あした", "しゅうまつ", "こんや", "ちかいうち"),
        },
        "genres": ("あいさつ", "ゆめのせかい", "バトルとこうかん"),
        "templates": (
            ("こんにちは！", "こんにちは！\n[:2]のきぶん：[:1]"),
            ("おきにいり", "いちばん好きなポケモン：[:1]\nいっしょにしたいこと：[:2]"),
            ("あそびにきて", "[:1]、あそびにきてね。\nまちあわせ：[:2]"),
            ("みつけたよ", "みつけた：[:1]\nばしょ：[:2]\nきぶん：[:3]"),
            ("バトルしよう", "[:1]、バトルしよう！\n[:2]をつれていくよ。"),
            ("こうかんしよう", "[:1]をさがしています。\n[:2]、こうかんできる？"),
        ),
        "category": "わたしのぼうけん",
        "content": "きぶん：[:1]\nパートナー：[:2]\nさいきん：[:3]",
        "questions": ("いまのきぶんは？", "パートナーは？", "さいきん何をした？"),
    },
    "ko": {
        "words": {
            "feeling": ("최고", "행복", "두근두근", "졸림", "궁금", "행운"),
            "activity": ("포켓몬 잡기", "교환", "배틀", "나무열매 키우기", "방 꾸미기", "탐험"),
            "place": ("꿈섬", "나무열매 밭", "하일링크의 숲", "배틀서브웨이", "구름시티", "뇌문시티"),
            "thing": ("나무열매", "도구", "새 친구", "희귀한 포켓몬", "꿈포인트", "깜짝 선물"),
            "time": ("오늘", "내일", "이번 주말", "오늘 밤", "곧"),
        },
        "genres": ("인사하기", "꿈의 세계", "배틀과 교환"),
        "templates": (
            ("안녕!", "안녕!\n[:2] 기분: [:1]"),
            ("내가 좋아하는 포켓몬", "가장 좋아하는 포켓몬: [:1]\n같이 하고 싶은 것: [:2]"),
            ("놀러 와", "[:1] 놀러 와.\n만날 곳: [:2]"),
            ("이것 봐", "발견: [:1]\n장소: [:2]\n기분: [:3]"),
            ("배틀하자", "[:1] 배틀하자!\n데려갈 포켓몬: [:2]"),
            ("교환하자", "찾는 포켓몬: [:1]\n[:2] 교환할래?"),
        ),
        "category": "나의 모험",
        "content": "기분: [:1]\n파트너: [:2]\n요즘: [:3]",
        "questions": ("지금 기분은?", "파트너는 누구야?", "요즘 뭐 했어?"),
    },
}


def words(name: str, lang: str | None = None) -> dict[int, str]:
    """Return the word list `name` as id -> word in the visitor's language."""
    lang = lang or current_language()
    if lang not in _OTHER:
        return WORDS[name]
    listed = [lookup_str("pokemon", number, lang) for number in _POKEMON] if name == "pokemon" else _OTHER[lang]["words"][name]
    return dict(zip(WORDS[name], listed, strict=True))


def genres(lang: str | None = None) -> dict[int, str]:
    lang = lang or current_language()
    return dict(zip(GENRES, _OTHER[lang]["genres"], strict=True)) if lang in _OTHER else GENRES


def templates(lang: str | None = None) -> dict[int, tuple[int, str, str, tuple[str, ...]]]:
    """Return TEMPLATES with title and text in the visitor's language."""
    lang = lang or current_language()
    if lang not in _OTHER:
        return TEMPLATES
    return {key: (genre, title, content, lists)
            for (key, (genre, _, _, lists)), (title, content) in zip(TEMPLATES.items(), _OTHER[lang]["templates"], strict=True)}


def category_name(lang: str | None = None) -> str:
    lang = lang or current_language()
    return _OTHER[lang]["category"] if lang in _OTHER else QUESTION_CATEGORY_NAME


def questions(lang: str | None = None) -> dict[int, tuple[str, str]]:
    lang = lang or current_language()
    if lang not in _OTHER:
        return QUESTIONS
    return {key: (text, word_list) for (key, (_, word_list)), text in zip(QUESTIONS.items(), _OTHER[lang]["questions"], strict=True)}


def lists_of(template_id: int) -> tuple[str, ...]:
    """Return the word list of each blank of a mail."""
    if template_id == QUESTION_MAIL_ID:
        return tuple(word_list for _, word_list in QUESTIONS.values())
    return TEMPLATES[template_id][3]


def render(template_id: int, chosen: list[int], lang: str | None = None) -> tuple[str, str]:
    """Return title and text of a mail in the reader's language. KeyError for anything that is not ours."""
    lang = lang or current_language()
    lists = lists_of(template_id)
    if len(chosen) != len(lists):
        raise KeyError("Wrong number of words")
    if template_id == QUESTION_MAIL_ID:
        other = _OTHER.get(lang)
        title, content = (other["category"], other["content"]) if other else (QUESTION_TITLE, QUESTION_CONTENT)
    else:
        _, title, content, _ = templates(lang)[template_id]
    for blank, (word_list, word_id) in enumerate(zip(lists, chosen, strict=True), 1):
        content = content.replace(f"[:{blank}]", words(word_list, lang)[word_id])
    return title, content
