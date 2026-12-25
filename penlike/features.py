"""Measure how a text is written: the cheap tier, standard library only.

:func:`measure` turns one text into numbers and forms that describe its style and
say little about its topic: sentence and word lengths, punctuation rates, function
words, contractions, greetings and sign-offs, formatting habits, recurring word
sequences. The choice of features follows the stylometry literature (see
``misc/docs/research_report.md``): frequent and function words are the most robust
signal, punctuation and affix habits carry most of what character n-grams know,
and openings and closings are where an individual is most recognisable.

The word lists are English. On other languages the language-neutral features
(lengths, punctuation, formatting) still hold and the word-list rates read low.

>>> m = measure("Hi Ada,\\n\\nI think it's fine. Shall we ship it?\\n\\nCheers,\\nGrace")
>>> m["greeting"], m["signoff"], m["scalars"]["question_per_100w"] > 0
('Hi <name>,', 'Cheers,', True)
"""

from __future__ import annotations

import re
import statistics
import unicodedata
from collections import Counter
from typing import Any

from penlike.base import prose_of

__all__ = [
    "FUNCTION_WORDS",
    "PRESENCE_FEATURES",
    "SCALAR_FEATURES",
    "greeting_form",
    "measure",
    "sentences_of",
    "signoff_form",
    "unsigned",
    "words_of",
]

#: English function words: closed-class words whose rates depend on the writer and the
#: register far more than on the topic.
FUNCTION_WORDS = tuple(
    """a about above after again against all almost also although always am among an and
    another any anyone anything are around as at be because been before being below
    between both but by can cannot could did do does doing done down during each either
    enough even ever every everyone everything few for from further had has have having
    he her here hers herself him himself his how however i if in into is it its itself
    just least less many may me might more most much must my myself neither never no
    nobody none nor not nothing now of off often on once one only onto or other others
    ought our ours ourselves out over own perhaps quite rather same shall she should
    since so some someone something still such than that the their theirs them
    themselves then there these they this those though through thus to too toward under
    until up upon us very was we were what whatever when where whether which while who
    whom whose why will with within without would yet you your yours yourself""".split()
)
_FUNCTION_WORD_SET = frozenset(FUNCTION_WORDS)

_HEDGES = frozenset(
    """maybe perhaps possibly probably apparently seemingly somewhat roughly arguably
    presumably might could guess suppose seems seem appears appear likely unlikely
    sort kind""".split()
)
_INTENSIFIERS = frozenset(
    """very really extremely absolutely totally completely highly incredibly truly
    definitely certainly super so quite utterly deeply hugely""".split()
)
_FIRST_SINGULAR = frozenset("i me my mine myself".split())
_FIRST_PLURAL = frozenset("we us our ours ourselves".split())
_SECOND_PERSON = frozenset("you your yours yourself yourselves".split())

# Capital letters of the alphabets with two cases (Latin, Greek, Cyrillic, Armenian), for use
# inside a character class: a name may start with any of them.
_CAPITALS = "".join(c for c in map(chr, range(0x2000)) if c.isupper())
_LATIN_CAPITALS = "".join(c for c in _CAPITALS if c < "\u0250" or "\u1e00" <= c < "\u1f00")

_WORD_RE = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
# Where a sentence may end: a closing mark and a blank before a letter or digit (*first*),
# with what may open the next one ("«", "¿"); or a new line.
_BREAK_RE = re.compile(
    r"(?<=[.!?…])[\"'”’»«)\]]*\s+(?=(?:[«»]\s?|[\"'“‘„(\[])?[¿¡]*(?P<first>[^\W_]))|\n+"
)
# Abbreviations that a sentence goes on after, besides single letters and those with a full
# stop inside ("e.g."): English, French, German, Spanish and Danish.
_ABBREVIATIONS = frozenset(
    """etc vs cf viz approx vol eds pp dept est incl excl max min inc ltd corp co llc plc
    dr mr mrs ms st prof sr jr env ex av bd bzw ca evtl fa ggf nr usw vgl zzgl tél tel
    pág núm sra srta ud uds depto dpto fx ang hhv jf kl kr md mht mio mia osv pga stk tlf
    evt inkl ekskl exkl bspw abt std vedr al fig ref réf bros aprox ing hr fr bl pers sec
    mon tue tues wed thu thur thurs fri jan feb apr jun jul aug sep sept oct okt nov dec dez déc janv févr juil""".split()
)
_LAST_WORD_RE = re.compile(r"[^\W_][\w.'’-]*(?=[.!?…]+\Z)")
# The first letter of a line that has a sentence in it: not of a greeting, a name or a title,
# which start with a capital in anyone's writing, nor the line after a greeting's comma,
# which goes on in lower case in German.
_LINE_OPENING_RE = re.compile(
    r"(?<!,\n\n)^[^\w\n]*(?P<first>[^\W\d_])(?=[^\n]*[.!?…])", re.MULTILINE
)
# "I" is a capital wherever it stands: it says little about how a writer starts a sentence.
_ENGLISH_I_RE = re.compile(r"I(?!\w)")
# A single newline inside a paragraph is a hard wrap, not a sentence end; it stays a
# boundary before a blank line, list item, heading, quote or table row.
_HARD_WRAP_RE = re.compile(r"(?<=\S)[ \t]*\n(?![ \t]*(?:\n|[*+>|#•-]\s|\d+[.)]\s))[ \t]*")
_CONTRACTION_RE = re.compile(r"[^\W\d_]+['’](?:s|t|re|ve|ll|d|m)\b", re.IGNORECASE)
_EMOJI_RE = re.compile("[\U0001f300-\U0001faff☀-➿]|(?<![\\w:])[:;=]-?[)(DPp](?!\\w)")
_LIST_LINE_RE = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+\S")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+\S")
_BOLD_RE = re.compile(r"\*\*[^*\n]+\*\*|__[^_\n]+__")
_CODE_RE = re.compile(r"```|~~~|`[^`\n]+`")
_LINK_RE = re.compile(r"https?://|\[[^\]]+\]\([^)]+\)")

_GREETING_RE = re.compile(
    r"^(hi|hello|hey|heya|hiya|dear|greetings|good (?:morning|afternoon|evening|day)"
    r"|bonjour|salut|hola|ciao|yo)\b",
    re.IGNORECASE,
)
_NAME_ONLY_GREETING_RE = re.compile(
    rf"^[{_LATIN_CAPITALS}][\w'’-]+(?: [{_LATIN_CAPITALS}][\w'’-]+)?\s*[,:\-–—]\s*$"
)
_FORMULA = (
    r"(?:thanks|thank you|thx|many thanks|cheers|best|all the best|best wishes"
    r"|regards|best regards|kind regards|warm regards|warmly|sincerely|yours"
    r"|take care|talk soon|later|ciao|cordialement|bien à vous|a\+|à bientôt"
    r"|looking forward|hope (?:this|that) helps)\b"
)
_SIGNOFF_RE = re.compile(rf"^{_FORMULA}", re.IGNORECASE)

#: Rates and averages, one number per text. ``None`` when the text is too short for it.
SCALAR_FEATURES = (
    "words",
    "sentence_len_mean",
    "sentence_len_sd",
    "short_sentence_share",
    "long_sentence_share",
    "word_len_mean",
    "long_word_share",
    "paragraph_len_mean",
    "lexical_diversity",
    "function_word_share",
    "comma_per_100w",
    "semicolon_per_100w",
    "colon_per_100w",
    "dash_per_100w",
    "parenthesis_per_100w",
    "ellipsis_per_100w",
    "exclamation_per_100w",
    "question_per_100w",
    "contraction_per_100w",
    "first_singular_per_100w",
    "first_plural_per_100w",
    "second_person_per_100w",
    "hedge_per_100w",
    "intensifier_per_100w",
    "allcaps_per_100w",
    "emoji_per_100w",
    "lowercase_start_share",
)

#: Habits that a text either shows or does not. A profile keeps the share of texts that do.
PRESENCE_FEATURES = (
    "has_greeting",
    "has_signoff",
    "has_list",
    "has_heading",
    "has_bold",
    "has_code",
    "has_link",
    "has_dash",
    "has_semicolon",
    "has_exclamation",
    "has_emoji",
)

_LEXICAL_DIVERSITY_WINDOW = 50
_SHORT_SENTENCE = 5
_LONG_SENTENCE = 30
_LONG_WORD = 7
_NGRAM_SIZES = (3, 4)


def words_of(text: str) -> list[str]:
    """The words of a text, lowercased.

    >>> words_of("Don't Panic, it's fine.")
    ["don't", 'panic', "it's", 'fine']
    """
    return [w.lower().replace("’", "'") for w in _WORD_RE.findall(text)]


def sentences_of(text: str) -> list[str]:
    r"""Split prose into sentences; a hard-wrapped line break inside a paragraph is a space.

    A newline is still a boundary at a blank line and before a list item, heading,
    quote or table row.

    >>> sentences_of("It works. Does it? Yes!")
    ['It works.', 'Does it?', 'Yes!']
    >>> sentences_of("one sentence wrapped\nacross lines. Next.\n\n- item")
    ['one sentence wrapped across lines.', 'Next.', '- item']

    A sentence starts with a capital, a digit or a letter of a script without capitals.
    A lower-case letter starts one only in a text whose writer mostly starts so:

    >>> sentences_of("ok. it's the cache, e.g. the old one. can you look?")
    ['ok.', "it's the cache, e.g. the old one.", 'can you look?']
    >>> sentences_of("He asked why? and left. Nobody knew.")
    ['He asked why? and left.', 'Nobody knew.']
    """
    text = _HARD_WRAP_RE.sub(" ", text)
    breaks = list(_BREAK_RE.finditer(text))
    lower = [m for m in breaks if _may_start_in_lower_case(m)]
    if not _writes_so(text, breaks, lower):
        lower = []
    lower_at = {m.start() for m in lower}
    parts, at = [], 0
    for m in breaks:
        if _is_new_line(m) or not m["first"].islower() or m.start() in lower_at:
            parts.append(text[at : m.start()].strip())
            at = m.end()
    parts.append(text[at:].strip())
    return [part for part in parts if _WORD_RE.search(part)]


def _is_new_line(m: re.Match) -> bool:
    return m["first"] is None or "\n" in m.group()


def _may_start_in_lower_case(m: re.Match) -> bool:
    """Whether a sentence may start at the lower-case letter after *m*: not after an
    abbreviation, an ellipsis or a closed quote, which a sentence goes on after."""
    if _is_new_line(m) or not m["first"].islower() or not m.group()[0].isspace():
        return False
    before = m.string[max(0, m.start() - 40) : m.start()]
    if before.endswith(("…", "..")):
        return False
    word = _LAST_WORD_RE.search(before)
    if word is None or not before.endswith("."):
        return True
    word = word.group().lower()
    abbreviated = "." in word or (len(word) == 1 and word != "i") or word in _ABBREVIATIONS
    return not (abbreviated or word.isdigit())  # "den 3. marts", "10. a point of a list"


def _writes_so(text: str, breaks: list[re.Match], lower: list[re.Match]) -> bool:
    """Whether most sentences of *text* start in lower case: those that open a line, and
    those after another on it. One such start is no habit."""
    openings = list(_LINE_OPENING_RE.finditer(text))
    small = len(lower) + sum(m["first"].islower() for m in openings)
    capital = sum(
        m["first"].isupper() and not _ENGLISH_I_RE.match(text, m.start("first"))
        for m in [*openings, *(m for m in breaks if not _is_new_line(m))]
    )
    return small > max(capital, 1)


def _per_100(count: int, n_words: int) -> float:
    return round(100.0 * count / n_words, 3) if n_words else 0.0


def _moving_average_ttr(words: list[str], window: int) -> float | None:
    """Moving-average type-token ratio: lexical diversity that does not depend on length."""
    if len(words) < window:
        return None
    counts = Counter(words[:window])
    total = len(counts) / window
    for start in range(1, len(words) - window + 1):
        gone, new = words[start - 1], words[start + window - 1]
        counts[gone] -= 1
        if not counts[gone]:
            del counts[gone]
        counts[new] += 1
        total += len(counts) / window
    return round(total / (len(words) - window + 1), 4)


def _mask_names(line: str, *, after: int) -> str:
    """Replace the capitalised words after the first ``after`` characters with ``<name>``."""
    head, tail = line[:after], line[after:]
    name = rf"[{_CAPITALS}][\w'’-]+(?:\s+[{_CAPITALS}][\w'’-]+)*"
    tail = re.sub(name, "<name>", tail)
    return head + tail


def greeting_form(line: str) -> str:
    """A greeting line with the names in it masked.

    >>> greeting_form("Hi Ada,"), greeting_form("Hi <name>,")
    ('Hi <name>,', 'Hi <name>,')
    """
    line = unicodedata.normalize("NFC", line)
    match = _GREETING_RE.match(line)
    return _mask_names(line, after=match.end() if match else 0)


def _greeting(lines: list[str]) -> str:
    """The opening line when it greets someone, with the name masked and the punctuation kept."""
    if not lines:
        return ""
    first = lines[0].strip()
    if len(first.split()) > 6:
        return ""
    alone = _NAME_ONLY_GREETING_RE.match(first) and len(lines) > 1
    return greeting_form(first) if alone or _GREETING_RE.match(first) else ""


def _signoff(lines: list[str]) -> tuple[str, str]:
    """The closing formula, a name on its line masked, and the signature, from the last lines."""
    tail = [line.strip() for line in lines[-4:]]
    for index, line in enumerate(tail):
        if len(line.split()) <= 5 and _SIGNOFF_RE.match(line):
            after = [x for x in tail[index + 1 :] if x]
            signature = ""
            if after and len(after[0].split()) <= 3 and after[0][:1].isupper():
                signature = after[0]
            return signoff_form(line), signature
    last = tail[-1] if tail else ""
    if last and len(last.split()) <= 2 and last[:1].isupper() and last[-1:].isalpha():
        if len(lines) > 2:
            return "", last
    return "", ""


# What a surname may have before its capital: d'Arcy, dell'Orto.
_NAME_PREFIX = r"(?:(?:d|dell|dall)['’])?"
_NAME = rf"_*{_NAME_PREFIX}[{_CAPITALS}][\w'’-]*\.?"
_SIGNED_LINE_RE = re.compile(rf"([,!.–—-]\s*){_NAME}(?:\s+{_NAME})*\s*$")
# What a closing line says beside a name, however it is capitalised ("Thanks Again").
_CLOSING_WORDS = frozenset(
    """a advance again all always and any best bien bientôt both care cheers ciao cordialement
    everybody everyone everything faithfully folks for forward from guys hear hearing help
    helps i in indeed kind later looking lot lots luck many me meeting much my of on over read reading regards see seeing sincerely
    so soon speak take talk team thank thanks that the then this thx time today tomorrow to truly
    very vous warm warmly we wishes with you your yours à""".split()
)
# A capitalised word or an initial with its full stop; the stop after a word is not part of it,
# nor are the underscores around an _emphasised_ one.
_CLOSING_NAME_RE = re.compile(
    rf"(?<![^\W_])(?<![<'’])(?:[{_CAPITALS}]\.|{_NAME_PREFIX}[{_CAPITALS}](?:[\w'’-]*[^\W_])?)"
)
# A laugh, right after a formula or a "!" ("Cheers XD"); anywhere else, someone's initials.
_LAUGH = r"[Xx]D+(?![\w'’-])"
_CLOSING_START_RE = re.compile(rf"^(?i:{_FORMULA})(?: {_LAUGH})?")
# What a closing line holds beside words and names: another formula ("Thanks! Hope this helps"),
# a smiley, a laugh.
_CLOSING_KEPT_RE = re.compile(
    rf"{_EMOJI_RE.pattern}|(?<![\w'’-])(?i:{_FORMULA})(?!['’-])(?: {_LAUGH})?"
    rf"|(?<=! ){_LAUGH}"
)
_NAMES_IN_A_ROW_RE = re.compile(r"<name>(?:\s*(?:,|&|\band\b)?\s*<name>)+")


_NAME_RE = re.compile(rf"[–—]?\s*{_NAME}(?:\s+{_NAME}){{0,3}}")


def signoff_form(line: str) -> str:
    """A closing line with the name in it, the reader's or the author's, masked.

    >>> signoff_form("Best, Quinn Avery"), signoff_form("Best Regards,")
    ('Best, <name>', 'Best Regards,')
    >>> signoff_form("Thanks Ada!"), signoff_form("Thanks Again,")
    ('Thanks <name>!', 'Thanks Again,')
    """

    def mask(match: re.Match) -> str:
        return match[0] if match[0].lower() in _CLOSING_WORDS else "<name>"

    line = unicodedata.normalize("NFC", line)
    formula = _CLOSING_START_RE.match(line)  # "Hope this helps" stays, though Hope is a name
    start = formula.end() if formula else 0
    masked, at = line[:start], start
    for kept in [*_CLOSING_KEPT_RE.finditer(line, start), None]:  # the D of ":D" is nobody
        end = kept.start() if kept else len(line)
        masked += _CLOSING_NAME_RE.sub(mask, line[at:end]) + (kept[0] if kept else "")
        at = kept.end() if kept else end
    return _NAMES_IN_A_ROW_RE.sub("<name>", masked)


def unsigned(text: str) -> str:
    r"""A text without the signature at its end; the closing formula stays.

    By rule, over the last four lines: what follows a closing formula goes when it starts
    with a short line, and so does a name on the formula's own line or alone at the end.
    A name anywhere else in the text stays.

    >>> unsigned("It works.\n\nBest regards,\nQuinn Avery\nHarbour Office")
    'It works.\n\nBest regards,'
    >>> unsigned("It works.\n\nCheers, Quinn"), unsigned("Thanks!\nThe rest will follow on Monday.")
    ('It works.\n\nCheers,', 'Thanks!\nThe rest will follow on Monday.')
    """
    lines = text.rstrip().split("\n")
    filled = [i for i, line in enumerate(lines) if line.strip()]
    for index in filled[-4:]:
        line = lines[index].strip()
        if len(line.split()) > 5 or not _SIGNOFF_RE.match(line):
            continue
        after = [lines[i].strip() for i in filled if i > index]
        signed = not after or _NAME_RE.fullmatch(after[0])
        if not signed and (len(after[0].split()) > 4 or after[0][-1] in ".!?"):
            return text  # a sentence follows, so the text goes on
        kept = _SIGNED_LINE_RE.sub(lambda m: m.group(1).rstrip(), lines[index])
        return "\n".join([*lines[:index], kept]).rstrip()
    if _NAME_RE.fullmatch(lines[-1].strip()) and len(filled) > 2:
        return "\n".join(lines[:-1]).rstrip()
    return text


def measure(text: str) -> dict[str, Any]:
    """Measure one text. Returns scalars, presence flags, forms and counters.

    The result is JSON-ready. ``scalars`` holds one number per name in
    :data:`SCALAR_FEATURES` (or ``None``), ``presence`` one boolean per name in
    :data:`PRESENCE_FEATURES`.

    >>> m = measure("We shipped it; nobody noticed. Odd, really odd!")
    >>> m["n_words"], m["presence"]["has_semicolon"], m["scalars"]["exclamation_per_100w"]
    (8, True, 12.5)
    """
    prose = prose_of(text)
    lines = [line for line in prose.split("\n") if line.strip()]
    words = words_of(prose)
    n = len(words)
    sentences = sentences_of(prose)
    sentence_lengths = [len(words_of(s)) for s in sentences]
    paragraphs = [p for p in re.split(r"\n\s*\n", prose) if _WORD_RE.search(p)]
    greeting = _greeting(lines)
    signoff, signature = _signoff(lines)

    raw_words = _WORD_RE.findall(prose)
    dashes = len(re.findall(r"—|–| -- | - ", prose))
    counts = {
        "comma": prose.count(","),
        "semicolon": prose.count(";"),
        "colon": len(re.findall(r":(?!\w)", prose)),
        "dash": dashes,
        "parenthesis": prose.count("("),
        "ellipsis": len(re.findall(r"\.{3,}|…", prose)),
        "exclamation": prose.count("!"),
        "question": prose.count("?"),
        "contraction": len(_CONTRACTION_RE.findall(prose)),
        "first_singular": sum(w in _FIRST_SINGULAR for w in words),
        "first_plural": sum(w in _FIRST_PLURAL for w in words),
        "second_person": sum(w in _SECOND_PERSON for w in words),
        "hedge": sum(w in _HEDGES for w in words),
        "intensifier": sum(w in _INTENSIFIERS for w in words),
        "allcaps": sum(len(w) > 1 and w.isupper() and w not in ("CODE", "LINK") for w in raw_words),
        "emoji": len(_EMOJI_RE.findall(prose)),
    }
    function_words = Counter(w for w in words if w in _FUNCTION_WORD_SET)

    scalars: dict[str, float | None] = {
        "words": n,
        "sentence_len_mean": None,
        "sentence_len_sd": None,
        "short_sentence_share": None,
        "long_sentence_share": None,
        "word_len_mean": None,
        "long_word_share": None,
        "paragraph_len_mean": None,
        "lexical_diversity": _moving_average_ttr(words, _LEXICAL_DIVERSITY_WINDOW),
        "function_word_share": None,
        "lowercase_start_share": None,
    }
    if sentence_lengths:
        k = len(sentence_lengths)
        scalars["sentence_len_mean"] = round(statistics.fmean(sentence_lengths), 3)
        scalars["sentence_len_sd"] = (
            round(statistics.pstdev(sentence_lengths), 3) if k > 1 else None
        )
        scalars["short_sentence_share"] = round(
            sum(x <= _SHORT_SENTENCE for x in sentence_lengths) / k, 4
        )
        scalars["long_sentence_share"] = round(
            sum(x >= _LONG_SENTENCE for x in sentence_lengths) / k, 4
        )
        starts = [s.lstrip("\"'“‘„«»([*_-•¿¡0123456789. \u00a0\u202f")[:1] for s in sentences]
        starts = [c for c in starts if c.isalpha()]
        if starts:
            scalars["lowercase_start_share"] = round(
                sum(c.islower() for c in starts) / len(starts), 4
            )
    if n:
        lengths = [len(w.replace("'", "")) for w in words]
        scalars["word_len_mean"] = round(statistics.fmean(lengths), 3)
        scalars["long_word_share"] = round(sum(x >= _LONG_WORD for x in lengths) / n, 4)
        scalars["function_word_share"] = round(sum(function_words.values()) / n, 4)
        scalars["paragraph_len_mean"] = round(n / max(len(paragraphs), 1), 3)
    for name, count in counts.items():
        scalars[f"{name}_per_100w"] = _per_100(count, n)

    presence = {
        "has_greeting": bool(greeting),
        "has_signoff": bool(signoff),
        "has_list": any(_LIST_LINE_RE.match(line) for line in text.split("\n")),
        "has_heading": any(_HEADING_RE.match(line) for line in text.split("\n")),
        "has_bold": bool(_BOLD_RE.search(text)),
        "has_code": bool(_CODE_RE.search(text)),
        "has_link": bool(_LINK_RE.search(text)),
        "has_dash": dashes > 0,
        "has_semicolon": counts["semicolon"] > 0,
        "has_exclamation": counts["exclamation"] > 0,
        "has_emoji": counts["emoji"] > 0,
    }

    ngrams: Counter[str] = Counter()
    for sentence in sentences:
        tokens = words_of(sentence)
        for size in _NGRAM_SIZES:
            for start in range(len(tokens) - size + 1):
                gram = tokens[start : start + size]
                if "code" in gram or "link" in gram:
                    continue
                ngrams[" ".join(gram)] += 1
    openers = Counter(" ".join(words_of(s)[:2]) for s in sentences if len(words_of(s)) >= 3)

    return {
        "n_words": n,
        "n_sentences": len(sentences),
        "n_paragraphs": len(paragraphs),
        "scalars": scalars,
        "presence": presence,
        "greeting": greeting,
        "signoff": signoff,
        "signature": signature,
        "function_words": dict(function_words),
        "ngrams": dict(ngrams),
        "openers": dict(openers),
    }
