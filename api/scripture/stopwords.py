"""Per-language stop-words for the hybrid keyword query (BITB-403).

The ``simple`` text-search configuration has no stop-word list, so function words
and request phrasing ("help me find", "como puedo") must be removed before the
keyword query is built, otherwise they dominate ``ts_rank`` or match nothing.

Each list holds three kinds of words, all casefolded + NFC:

* function words (articles, prepositions, pronouns, auxiliaries, conjunctions);
* request / question words ("help", "find", "how", "why", "what", "me", "my");
* ubiquitous domain words (god, lord, bible, verse, scripture) -- they occur in
  most verses, so they carry no ranking signal.

Chinese function characters live in ``ZH_FUNCTION_PHRASES`` and are removed from
the unsegmented text before bigrams are formed (see ``keyword_query``).
Korean and Arabic particles / clitics are stripped by ``keyword_query``; the words
below are matched on the already-stripped *and* the original form.

Unknown language codes use ``ALL_STOPWORDS`` (the union of every list).
"""

from __future__ import annotations

import unicodedata


def _fs(text: str) -> frozenset[str]:
    return frozenset(unicodedata.normalize("NFC", w).casefold() for w in text.split())


_EN = _fs(
    """a an the and or but nor so yet of in on at to for from by with about into onto over under
    as is are was were be been being am do does did done doing have has had having will would shall
    should can could may might must i me my mine myself we us our ours you your yours he him his she
    her it its they them their this that these those there here who whom whose which what when where
    why how not no yes if then than too very just also only some any all each every more most other
    such own same up down out off again once get got give gave want need needs like please tell show
    help helps find look looking seek seeking know understand learn say said let lets let's im i'm
    dont don't cant can't ive i've whats what's thats that's god lord bible verse verses scripture
    scriptures biblical passage passages say says about someone something anything everything
    how's can't"""
)
_IT = _fs("""il lo la i gli le un uno una di a da in con su per tra fra e ed o ma se che chi cui non
    come quando dove perché perche cosa quale quali mi ti ci vi si io tu lui lei noi voi loro mio mia
    miei mie tuo tua suo sua nostro nostra vostro vostra del dello della dei degli delle al allo alla
    ai agli alle dal dallo dalla dai dagli dalle nel nello nella nei negli nelle sul sullo sulla sui
    sugli sulle è sono sei siamo siete era ero essere stato stata ho hai ha abbiamo hanno avere
    questo questa questi queste quello quella più molto anche già ancora aiutami aiuto aiutare
    aiuta trovare trova trovo cerco cercare vorrei voglio puoi può posso dimmi dammi mostrami
    sapere capire dio signore bibbia versetto versetti scrittura scritture passo brano un' l' d'
    dell dall nell sull all c' po""")
_DE = _fs(
    """der die das den dem des ein eine einen einem einer eines und oder aber denn doch wenn dass
    daß ob als wie wo wann warum wieso weshalb was wer wen wem wessen welche welcher welches von zu
    zum zur mit für auf in im ins an am aus bei nach über unter vor durch gegen ohne um bis ist sind
    war waren sei seid bin bist wird werden wurde wurden habe hast hat haben hatte hatten kann
    können konnte muss müssen soll sollen will wollen darf dürfen ich mich mir mein meine meinen
    meinem meiner meines du dich dir dein deine er ihn ihm sein seine sie ihr ihre es wir uns unser
    unsere euch nicht kein keine keinen auch noch nur sehr schon mehr hilf hilfe helfen hilft finden
    finde suche suchen zeig zeige sag sage wissen verstehen bitte gott herr bibel vers verse
    schrift stelle stellen einen einmal etwas jemand dem den"""
)
_ES = _fs("""el la los las un una unos unas lo al del de en con por para sin sobre entre desde hasta
    hacia y e o u ni pero sino que si como cuando donde cómo cuándo dónde por qué porque qué cual
    cuál cuales quien quién me te se nos os le les mi mis tu tus su sus mío mía yo tú él ella
    nosotros nosotras ellos ellas usted ustedes es son soy eres somos fue ser estar está están
    estoy he has ha hemos han haber tengo tiene tienen tener hay muy más menos también ya aún
    ayúdame ayudame ayuda ayudar encontrar encuentra busco buscar quiero puedo puedes necesito
    dime muéstrame muestrame saber entender este esta esto estos estas ese esa eso dios señor
    senor biblia versículo versiculo versículos versiculos escritura escrituras pasaje pasajes
    algo alguien""")
_FR = _fs("""le la les l un une des du de d au aux et ou mais donc or ni car que qu qui quoi dont où
    quand comment pourquoi quel quelle quels quelles ce cet cette ces ça ceci cela je j tu il elle
    on nous vous ils elles me m moi te t toi se s lui leur leurs mon ma mes ton ta tes son sa ses
    notre nos votre vos en dans sur sous avec sans pour par entre vers chez est sont suis es sommes
    êtes était être été ai as a avons avez ont avoir pas ne n plus très aussi déjà encore aide
    aider aidez trouver trouve cherche chercher voudrais veux peux peut besoin dis montre savoir
    comprendre dieu seigneur bible verset versets écriture écritures passage passages quelque
    quelqu chose""")
_PT = _fs(
    """o a os as um uma uns umas de do da dos das em no na nos nas por pelo pela pelos pelas para
    com sem sobre entre até desde e ou mas nem que se como quando onde porque por quê qual quais
    quem eu tu ele ela nós vós eles elas você vocês me te lhe nos lhes mim ti meu minha meus minhas
    teu tua seu sua seus suas nosso nossa é são sou és somos foi ser estar está estão estou há hei
    tem têm tenho ter muito mais menos também já ainda ajude ajuda ajudar ajude-me ajuda-me
    encontrar encontra procuro procurar quero posso pode preciso diga mostre saber entender
    compreender este esta isto esse essa isso aquele aquela aquilo deus senhor bíblia biblia
    versículo versiculo versículos versiculos escritura escrituras passagem passagens algo alguém
    tudo"""
)
_RU = _fs(
    """и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только ее
    её мне было вот от меня еще нет о из ему теперь когда даже ну вдруг ли если уже или ни быть был
    него до вас нибудь опять уж вам ведь там потом себя ничего ей может они тут где есть надо ней
    для мы тебя их чем была сам чтоб без будто чего раз тоже себе под будет ж тогда кто этот того
    потому этого какой совсем ним здесь этом один почти мой тем чтобы нее сейчас были куда зачем
    всех никогда можно при два об другой хоть после над больше тот через эти нас про всего них
    какая много разве три эту моя впрочем свою этой перед иногда лучше чуть том нельзя такой им
    более всегда конечно всю между мои моё моем моём моей моего мою мое мои помоги помогите помочь
    помощь найти найди найду ищу искать хочу хотел могу нужно покажи скажи знать понять почему
    какие какое каким бог господь библия стих стихи писание писания отрывок отрывки"""
)
_AR = _fs(
    """في من الى إلى على عن مع هذا هذه ذلك تلك هؤلاء الذي التي الذين ما ماذا لماذا كيف متى اين أين
    من هل لا لم لن ليس ليست كان كانت يكون تكون هو هي هم هن نحن انا أنا انت أنت انتم أنتم أي إن أن
    ان إذا اذا او أو ثم لكن قد كل بعض غير بين حتى عند عندما أيضا ايضا ساعدني ساعدنا مساعدة اساعد
    أريد اريد ارید أجد اجد ايجاد إيجاد ابحث البحث اعرف أعرف فهم افهم اظهر أظهر قل لي لى لي بي
    معي حياتي الله اللّه رب الرب الكتاب المقدس آية ایة آيات ايات الاية الآية نص مقطع"""
)
_ZH = _fs("")  # Chinese stop-words are matched as phrases/characters, see ZH_FUNCTION_PHRASES
_HI = _fs(
    """का के की को से में पर और या लेकिन तो भी ही है हैं था थे थी हो हूँ हूं हुआ हुई एक यह वह ये वे
    इस उस इन उन जो कि क्या कैसे क्यों कब कहाँ कहां कौन कौनसा कितना मैं मैंने मुझे मेरा मेरी मेरे
    हम हमें हमारा हमारी हमारे तुम तू आप आपका आपकी तुझे अपना अपनी अपने साथ लिए लिये द्वारा बारे
    नहीं न कोई कुछ सब बहुत अधिक करना करें करो करें कर सकता सकती सकते चाहिए चाहता चाहती मदद सहायता
    खोजने खोजना खोजें ढूंढने ढूँढने ढूंढना ढूंढें खोज दिखाओ बताओ बताइए जानना समझना कृपया
    ईश्वर भगवान परमेश्वर प्रभु बाइबिल बाइबल पद श्लोक शास्त्र वचन अंश"""
)
_KO = _fs(
    """나 저 내 제 나는 저는 나를 저를 나의 우리 우리는 너 당신 그 그녀 이 그것 이것 저것 것 수
    및 그리고 그러나 하지만 또는 혹은 만약 때문에 에서 에게 에게서 으로 로 에 의 가 이 은 는 을
    를 도 만 과 와 하고 보다 처럼 같이 위해 위한 대한 대해 통해 속에서 속에 안에서 안에 어떻게
    왜 무엇 뭐 어디 언제 누가 누구 어떤 어느 있다 있는 있는지 없다 없는 하다 하는 합니다 해요
    됩니다 되는 도와주세요 도와줘 도와줄 도움 도와 찾도록 찾는 찾아 찾아줘 찾아주세요 찾기
    알려주세요 알려줘 보여주세요 보여줘 알고 싶어요 싶어요 싶습니다 싶다 주세요 줘 하나님 주님
    성경 구절 말씀 본문"""
)

STOPWORDS: dict[str, frozenset[str]] = {
    "en": _EN,
    "it": _IT,
    "de": _DE,
    "es": _ES,
    "fr": _FR,
    "pt": _PT,
    "ar": _AR,
    "ru": _RU,
    "zh": _ZH,
    "hi": _HI,
    "ko": _KO,
}

ALL_STOPWORDS: frozenset[str] = frozenset().union(*STOPWORDS.values())

# Chinese: multi-character request/function phrases (removed longest-first) and
# single function characters. Removed from the unsegmented run before bigramming.
ZH_FUNCTION_PHRASES: tuple[str, ...] = (
    "帮助我找到",
    "帮我找到",
    "请帮我找",
    "请帮助我",
    "请告诉我",
    "请问",
    "帮我找",
    "帮助我",
    "告诉我",
    "给我看",
    "我想知道",
    "我想要",
    "我想找",
    "我想",
    "怎么样",
    "为什么",
    "什么是",
    "什么",
    "怎么",
    "如何",
    "怎样",
    "哪些",
    "有关",
    "关于",
    "圣经",
    "经文",
    "经节",
    "上帝",
)
ZH_FUNCTION_CHARS: frozenset[str] = frozenset(
    "的了我你他她它们是在和与及或也都就还又很把被让给对为从到找吗呢吧啊呀么这那请帮中里"
)

# Korean particles stripped from the end of a word (longest first).
KO_PARTICLES: tuple[str, ...] = (
    "에서",
    "으로",
    "하고",
    "에게",
    "은",
    "는",
    "이",
    "가",
    "을",
    "를",
    "에",
    "의",
    "도",
    "로",
    "와",
    "과",
)

# Arabic one-letter clitics (and, so, by/with, to/for) and the definite article.
AR_CLITICS: tuple[str, ...] = ("و", "ف", "ب", "ل")
AR_ARTICLE = "ال"
