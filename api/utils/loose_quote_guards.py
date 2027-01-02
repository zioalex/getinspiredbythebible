"""Guards against pairing a quote that only *follows* a verse reference (BITB-502).

A long quote introduced by connecting words is usually the verse, but not always:
`John 3:16 does not say "…"`, `With Philippians 4:6 you can pray "…"`. These
checks apply to loose pairings only and leave such quotes alone. They reduce the
risk of reporting a non-verse quote as a mismatch; they do not remove it, which
is why loose pairings are log-only.
"""

import re
import unicodedata

# No \w or \b assumptions for CJK, Devanagari or Arabic: see the lists below.
_LETTER = r"[^\W\d_]"


def _words(*alternatives: str) -> str:
    """Alternatives anchored at a word start; add ``\\w*`` to an entry to match a stem."""
    return rf"(?<!{_LETTER})(?:{'|'.join(alternatives)})(?!{_LETTER})"


# Invitations to pray that do not use the verb "pray" (BITB-513). Whole phrases:
# "ora" is Italian for "now", "ore" for "hours".
_PRAYER_INVITATIONS: tuple[str, ...] = (
    _words(
        r"ask(?:ing)? (?:god|the lord)",
        "prega",
        "pregate",
        r"chied\w+ (?:a dio|al signore)",
        r"bitte\w* (?:gott|den herrn)",
        r"or[ae] (?:conmigo|comigo)",
        r"(?:pedir\w*|p[ií]de\w*) (?:a dios|al señor)",
        "prie",
        r"demand\w+ (?:à dieu|au seigneur)",
        r"pe[cç]a (?:a deus|ao senhor)",
        r"or[ae] (?:así|assim)",
        r"or(?:em|en|ando)",
        r"\w+gebet\w*",
        r"попрос\w+ (?:у )?(?:бога|господа)",
    ),
    r"اطلب من (?:الله|الرب)|(?<![\u0621-\u064a])ف?لنصل|(?<![\u0621-\u064a])(?:ال)?دعاء|(?<![\u0621-\u064a])صلوا",
    r"[向对對](?:神|上帝|主)[说說]",
    r"(?:परमेश्वर|प्रभु|ईश्वर) से (?:माँग|मांग|कह)",
    r"(?:하나님|주님)께 (?:이렇게 )?(?:구하|구해|아뢰|말해)|아뢰어",
)

# Words that show the quote is a denial, a prayer, a saying of the user's or a feeling.
# Plain "say(s)" is deliberately absent: "which says" introduces the verse itself.
_GUARD_WORDS: tuple[str, ...] = (
    # English
    _words(
        "not",
        "never",
        "nor",
        "cannot",
        r"\w+n['’]t",
        r"misread\w*",
        r"misunderst\w*",
        r"misquot\w*",
        r"pray\w*",
        r"feel\w*",
        "felt",
        r"(?:you|i|we|they|people) (?:\w+ )?think",
        r"tell (?:yourself|god|him|her|them)",
        r"(?:you|we|i|they|people) say",
        r"(?:can|could|may|might|to) (?:\w+ )?say",
    ),
    # Italian
    _words(
        "non",
        "mai",
        r"pregare?",
        r"preghi\w*",
        r"preghiamo",
        r"sent[oi]\w*",
        r"(?:puoi|potresti|possiamo|potremmo) (?:\w+ )?dire",
        "dici",
        "diciamo",
        r"frainte\w*",
    ),
    # German
    _words(
        "nicht",
        "nie",
        "niemals",
        r"kein\w*",
        "bete",
        "beten",
        "betest",
        "betet",
        r"gebet\w*",
        r"fühl\w*",
        r"gefühl\w*",
        r"missverst\w*",
        r"(?:du|man|wir|ich) (?:\w+ )?sag(?:e|st|t|en)",
        r"(?:kannst|könntest|können|könnt|magst|darfst)\b[^.!?]{0,30}?\bsagen",
    ),
    # Spanish ("no" is handled separately: it means "in the" in Portuguese)
    _words(
        "nunca",
        "jamás",
        "orar",
        "oramos",
        "ores",
        r"oraci[oó]n\w*",
        r"rez\w+",
        r"sient\w*",
        r"sentir\w*",
        r"(?:puedes|podemos|podrías) (?:\w+ )?decir",
        "dices",
        "digas",
        r"malinterpret\w*",
    ),
    # French
    _words(
        "ne",
        r"n['’]\w+",
        "pas",
        "jamais",
        r"pri(?:er|ez|ons|es|ère\w*)",
        r"ressen\w*",
        r"sentez",
        r"tu (?:\w+ )?dis",
        r"vous (?:\w+ )?dites",
        r"(?:peux|pouvez|pouvons) (?:\w+ )?dire",
    ),
    # Portuguese
    _words(
        "não",
        "nem",
        r"ora(?:r|ção|ções)",
        "oremos",
        r"sint[ao]\w*",
        "sente",
        r"(?:você|pode|podemos|podes) (?:\w+ )?diz(?:er)?",
    ),
    # Russian
    _words(
        "не",
        "нет",
        "ни",
        "никогда",
        r"молит\w*",
        r"молись",
        r"молюсь",
        r"молимся",
        r"помол\w*",
        r"чувств\w*",
        r"ощуща\w*",
        r"ошиб\w*",
        r"неправильн\w*",
        r"(?:ты|вы|мы) (?:\w+ )?говори\w*",
        r"(?:можно|можешь|можете|можем) (?:\w+ )?сказать",
    ),
    # Arabic (diacritics are stripped before matching; و / ف / ب / ال may be prefixed)
    r"(?<![\u0621-\u064a])[وف]?(?:لا|لم|لن|ليس\w*|غير)(?![\u0621-\u064a])",
    r"صلاة|صلات|(?<![\u0621-\u064a])(?:أصلي|نصلي|تصلي|صل)(?![\u0621-\u064a])",
    r"تشعر|أشعر|نشعر|شعور|شعرت",
    r"قد تقول|أن تقول|قلت|تقول ل|خطأ|يسيء",
    # Chinese
    r"不|没|沒|并非|並非|祷告|禱告|祈祷|祈禱|祈求|感觉|感覺|感到|觉得|覺得",
    r"你说|你說|你可能|可以说|可以說|误解|誤解|误读|誤讀|认为|認為",
    # Hindi
    r"नहीं|(?<![\u0900-\u097f])(?:न|मत)(?![\u0900-\u097f])",
    r"प्रार्थना|महसूस|लगता|कह सकते|आप कहते|तुम कहते|सोच|गलत|ग़लत",
    # Korean (bare 안 is left out: 안에서 means "in"; 말씀 must not match)
    r"않|아닙|아니라|아닌|못|기도|느끼|느낌|느껴|기분|생각|오해|말할 수|말하고 싶|고백",
    *_PRAYER_INVITATIONS,
)
# The prayer and own-words part of the lists above. Used on its own where a feeling or
# denial word says too little: "When you feel anxious, Philippians 4:6 says" does
# introduce the verse (BITB-513).
_PRAYER_WORDS: tuple[str, ...] = (
    _words(
        r"pray\w*",
        r"tell (?:god|him|the lord)",
        r"(?:you|we) (?:\w+ )?say",
        r"(?:can|could|may|might|to) (?:\w+ )?say",
        r"(?:talk\w*|speak\w*) (?:to|with) (?:god|him|the lord)",
    ),
    _words(
        r"pregare?",
        "prega",
        "pregate",
        r"preghi\w*",
        r"(?:puoi|potresti|possiamo|potremmo) (?:\w+ )?dire",
        r"parla\w* (?:a|con) dio",
    ),
    _words(
        "bete",
        "beten",
        "betest",
        "betet",
        r"gebet\w*",
        r"(?:du|wir) (?:\w+ )?sag(?:st|en)",
        r"(?:kannst|könntest|können|könnt|magst|darfst)\b[^.!?]{0,30}?\bsagen",
        r"(?:sprich|rede|sprechen|reden) mit gott",
    ),
    _words(
        "orar",
        "oramos",
        "ores",
        r"oraci[oó]n\w*",
        r"rez(?:a|ar|as|o|e|en|em|emos|amos|ando)",
        r"(?:puedes|podemos|podrías) (?:\w+ )?decir",
        r"habla\w* con dios",
    ),
    _words(
        r"pri(?:er|ez|ons|es|ère\w*)",
        r"(?:peux|pouvez|pouvons) (?:\w+ )?dire",
        r"parle\w* à dieu",
    ),
    _words(
        r"ora(?:r|ção|ções)",
        "oremos",
        r"(?:você|pode|podemos|podes) (?:\w+ )?diz(?:er)?",
        r"fal(?:e|a|ar) com deus",
    ),
    _words(
        r"молит\w*",
        r"молись",
        r"молюсь",
        r"молимся",
        r"помол\w*",
        r"(?:можно|можешь|можете|можем) (?:\w+ )?сказать",
        r"(?:по)?говори\w* с богом",
    ),
    r"صلاة|صلات|(?<![\u0621-\u064a])(?:أصلي|نصلي|تصلي|صل)(?![\u0621-\u064a])",
    r"قد تقول|أن تقول|(?:تحدث|تكلم) (?:مع|إلى) الله",
    r"祷告|禱告|祈祷|祈禱|祈求|可以说|可以說|[跟与與和](?:神|上帝|主)(?:说|說|交谈|交談)",
    r"प्रार्थना|कह सकते|परमेश्वर से बात",
    # Not the ending in 힘들기도 하지만 ("is also hard") or the place 경기도.
    r"(?<![\uac00-\ud7af])(?:감사|중보|아침|저녁|주)?기도|말할 수|말하고 싶|고백|하나님께 말",
    *_PRAYER_INVITATIONS,
)
# BITB-523: when the cited verse has no text, a kept quote is shown uncorrected. So the
# whole sentence around the reference must fit one closed shape,
#   LEAD ref FILLER? ,? (and)? INVITATION TAIL? :  "quote"
# and anything else is removed as before. LEAD marks the reference as inspiration; it may
# be left out only with a FILLER ("Psalm 51:10, you can pray:" may introduce the verse).
_OWN_PRAYER_LEAD = _words(
    r"with|inspired by|based on|in the (?:light|spirit) of|in light of|keeping|thinking (?:about|of)",
    r"con(?: il)?|ispirandoti al?|ispirat[oi] (?:al?|dal?)|basandoti sul?|alla luce del|nello spirito del",
    r"alla luce di|nello spirito di|pensando al?",
    r"mit(?: dem)?|inspiriert (?:von|durch)|basierend auf|im Lichte? von|im (?:Sinne|Geiste?) von",
    r"con el|inspirad[oa] (?:en|por|em)(?: el)?|basándote en(?: el)?|a la luz del?|en el espíritu del?",
    r"pensando (?:en(?: el)?|em)",
    r"avec(?: le)?|inspirée? (?:par|de)|en (?:t['’]|vous )inspirant de|à la lumière de|dans l['’]esprit de",
    r"en pensant à",
    r"com(?: o| base (?:em|n[oa]))?|à luz d[eo]|no espírito de",
    r"с|вдохновляясь|вдохновившись|опираясь на|в свете|в духе|помня(?: о)?|думая о",
    r"مع|مستلهما من|بناء على|في ضوء|بروح",
    r"带着|帶著|根据|根據|默想",
)
_OWN_PRAYER_FILLERS: tuple[str, ...] = (
    _words(
        r"in mind|in your heart|as a guide",
        r"in mente|nel cuore|come guida",
        r"im (?:Herzen|Sinn|Kopf)|vor Augen",
        r"en mente|en (?:tu|el) corazón|como guía",
        r"en tête|à l['’]esprit|dans (?:ton|votre) cœur|comme guide",
        r"em mente|no (?:seu |teu )?coração|como guia",
        r"в (?:сердце|уме)",
        r"في (?:قلبك|ذهنك)",
    ),
    r"的应许|的應許|的心|在心(?:中|里|裡)",
    r"को (?:मन|ध्यान) में रखते हुए|के साथ",
    r"[을를] (?:마음에 (?:두고|품고)|묵상하며|붙들고|떠올리며|바탕으로)",
)
_OWN_PRAYER_INVITATIONS: tuple[str, ...] = (
    _words(
        # English
        r"(?:you|we) (?:can|could|may|might) (?:also |now |simply )?"
        r"(?:pray|tell (?:god|him|the lord))",
        r"let(?:['’]s| us) pray",
        # Italian
        r"(?:puoi|potresti|possiamo|potremmo) (?:anche )?pregare|preghiamo",
        # German
        r"(?:kannst|könntest|darfst) du (?:(?:so|auch|etwa) )*beten",
        r"du (?:kannst|könntest|darfst) (?:(?:so|auch|etwa) )*beten",
        r"wir können (?:(?:so|auch|etwa) )*beten|können wir (?:(?:so|auch|etwa) )*beten",
        r"können (?-i:Sie) (?:(?:so|auch|etwa) )*beten",
        r"lass(?:t)? uns (?:so )?beten|sag (?:gott|dem herrn)",
        # Spanish
        r"(?:puedes|puede|podrías|podemos|podríamos) (?:orar|rezar)|oremos",
        r"dile (?:a dios|al señor)",
        # French
        r"(?:tu (?:peux|pourrais)|(?:vous|nous) (?:pouvez|pouvons|pourriez|pourrions)) prier",
        "prions|priez",
        # Portuguese
        r"(?:você pode|você poderia|podes|podemos|vamos) (?:orar|rezar)",
        # Russian
        r"(?:вы можете|ты можешь|можешь|можете|можно|мы можем) (?:так )?(?:помолиться|молиться)",
        r"(?:давайте )?помолимся|помол(?:ись|итесь)|скажи(?:те)? (?:богу|господу)",
        # Arabic (diacritics are stripped before matching)
        r"[وف]?(?:يمكنك|يمكننا|بإمكانك) أن (?:تصلي|نصلي)",
        r"[وف]?لنصلي?|دعونا نصلي|قل (?:لله|للرب)",
    ),
    # Chinese
    (
        r"(?:你|您|我们|我們)(?:也)?可以(?:这样|這樣|如此)?(?:向(?:神|上帝|主))?"
        r"(?:祷告|禱告|祈祷|祈禱|(?<=[神帝主])[说說])"
    ),
    r"(?:让我们|讓我們)(?:一起)?(?:祷告|禱告|祈祷|祈禱)",
    # Hindi
    r"(?:आप|हम) (?:(?:यह|ऐसे|इस तरह) )?प्रार्थना कर सकते(?: हैं)?",
    r"आइए (?:हम )?प्रार्थना करें",
    # Korean
    r"(?:(?:이렇게|함께) )?(?:기도해 ?보(?:세요|십시오|아요)|기도합시다)",
    r"이렇게 기도할 수 있(?:습니다|어요)",
    r"(?:하나님|주님)께 (?:이렇게 )?(?:말씀드려|아뢰어|말해) ?보세요",
)
_OWN_PRAYER_TAILS = (
    r"like this|like so|something like(?: this)?|to (?:god|him|the lord)|in your own words"
    r"|così|a dio|al signore|con parole tue|así|a dios|al señor|con tus propias palabras"
    r"|ainsi|comme ceci|à dieu|au seigneur|assim|a deus|ao senhor|так|богу|например"
    r"|هكذا|قائلا|لله|للرب|道|[说說]|吧|हैं"
)
# Matched against everything between the reference and the quote.
_OWN_PRAYER_BETWEEN_RE = re.compile(
    rf"[节節절]?\s*(?P<filler>{'|'.join(_OWN_PRAYER_FILLERS)})?\s*[,，、]?\s*"
    r"(?:(?:and|then|so|e|allora|und|dann|y|entonces|et|alors|então|и|тогда|ثم|然后|然後|तब|그리고) )?"
    rf"(?:{'|'.join(_OWN_PRAYER_INVITATIONS)})(?:\s*(?:{_OWN_PRAYER_TAILS}))?\s*[:,：，—–-]?",
    re.IGNORECASE,
)
_OWN_PRAYER_LEAD_RE = re.compile(_OWN_PRAYER_LEAD, re.IGNORECASE)
# List and markdown markers around a lead-in, and the bracket opening a Chinese book name.
_MARKERS = re.compile(r"^[\s>#*_•-]*(?:\d+[.)])?[\s*_]*|[\s*_《]+$")
_PRAYER_RE = re.compile("|".join(_PRAYER_WORDS), re.IGNORECASE)
_GUARD_RE = re.compile("|".join(_GUARD_WORDS), re.IGNORECASE)
_NO_RE = re.compile(_words("no"), re.IGNORECASE)
_ARABIC_MARKS = re.compile(r"[\u064b-\u065f\u0670\u0640]")

# Sentence ends. The period of "cf." / "vgl." or of a numbered book ("2. Korinther")
# does not end one.
_SENTENCE_END = re.compile(r"[.!?。．！？؟۔।॥\n]")
_NON_BREAKING_PERIOD = re.compile(
    r"(?<!\w)(cf|cfr|cp|vgl|bzw|см|ср|véase|voir|[1-3])\.", re.IGNORECASE
)


def _mask_periods(text: str) -> str:
    """Blank periods that end no sentence; keeps the length."""
    return _NON_BREAKING_PERIOD.sub(r"\1 ", text)


def sentence_before(text: str, pos: int, limit: int = 240) -> str:
    """The part of the sentence containing ``pos`` that precedes it."""
    return _SENTENCE_END.split(_mask_periods(text[max(0, pos - limit) : pos]))[-1]


def sentence_after(text: str, pos: int, limit: int = 240) -> str:
    """The part of the sentence containing ``pos`` that follows it."""
    return _SENTENCE_END.split(_mask_periods(text[pos : pos + limit]))[0]


def has_guard_word(segment: str, language: str | None) -> bool:
    """True when ``segment`` suggests the following quote is not the verse.

    "no" counts only for English, Spanish or an unknown language: Portuguese uses
    it for "in the" (`no Salmo 23`).
    """
    segment = _ARABIC_MARKS.sub("", unicodedata.normalize("NFC", segment))
    if _GUARD_RE.search(segment):
        return True
    return language in (None, "en", "es") and bool(_NO_RE.search(segment))


def _plain(segment: str) -> str:
    return _ARABIC_MARKS.sub("", unicodedata.normalize("NFC", segment))


def introduces_prayer(segment: str) -> bool:
    """True when ``segment`` introduces the quote as a prayer or the user's own words."""
    return bool(_PRAYER_RE.search(_plain(segment)))


def invites_own_prayer(between: str, lead: str = "") -> bool:
    """True when the sentence offers the quote as the reader's own prayer (BITB-523).

    ``between`` runs from the reference to the quote, ``lead`` is the sentence before
    the reference. Both must match the closed shape above in full.
    """
    match = _OWN_PRAYER_BETWEEN_RE.fullmatch(_plain(between).strip())
    if not match:
        return False
    lead = _MARKERS.sub("", _plain(lead))
    if not lead:
        return match["filler"] is not None
    return bool(_OWN_PRAYER_LEAD_RE.fullmatch(lead))


def is_closing_mark(text: str, pos: int) -> bool:
    """True when the straight ``"`` at ``pos`` is really the closing mark of an earlier quote.

    That happens with a quotation spanning several lines. Han characters and colons
    may precede an opening mark directly (`说"…"`).
    """
    if text[pos] != '"' or pos == 0:
        return False
    prev = text[pos - 1]
    if "\u3400" <= prev <= "\u9fff":
        return False
    return prev in ".,!?;…。！？؟।'’)" or unicodedata.category(prev)[0] in "LMN"
