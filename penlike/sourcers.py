"""Sourcers: where the writing comes from. Read-only, by construction.

A *sourcer* is a plain function. It takes references (paths, conversation
references, a login) and yields documents as dicts::

    def my_sourcer(*refs, since=None, until=None, limit=None, me=(), **options):
        yield {"text": "...", "date": "2021-03-04", "channel": "chat", "to": ["ada"]}

Only ``text`` is required. Every other field of :data:`penlike.base.DOC_FIELDS` is
optional and improves what the model can do: ``date`` allows a cutoff, ``to`` and
``channel`` decide the register, ``is_self`` separates the author from the people
they were talking with. ``since`` and ``until`` are hints a sourcer may use to
fetch less; the caller applies the window again, so ignoring them is safe. ``limit``
is a hint too, of how many texts are wanted *after* the caller has dropped the ones it
does not keep: read lazily and go on, since the caller stops when it has enough.

The source is a seam: :func:`resolve_sourcer` accepts a built-in name, a
``module:function`` reference, or a ``path/to/file.py:function`` reference, so a
sourcer written for one person's odd archive needs no change here.

>>> sourcer = resolve_sourcer("jsonl")
>>> sourcer.__name__
'jsonl'
>>> sorted(SOURCERS)
['claude-sessions', 'correspond', 'files', 'github', 'history', 'jsonl', 'mbox', 'web']
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import time
import warnings
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from penlike.base import PenlikeError, audience_of, parse_date

__all__ = [
    "SOURCERS",
    "claude_sessions",
    "correspond",
    "files",
    "github",
    "history",
    "jsonl",
    "mbox",
    "page_doc",
    "requirements",
    "resolve_sourcer",
    "web",
]

_TEXT_SUFFIXES = (".txt", ".md", ".markdown", ".rst", ".text")
_HTML_SUFFIXES = (".html", ".htm")
# A PDF page with fewer words than this has no usable text layer (a scan, say).
_MIN_PDF_WORDS_PER_PAGE = 20
_WEB_EXTRA = "pip install 'penlike[web]'"
_PDF_EXTRA = "pip install 'penlike[pdf]'"
# Query parameters that number the pages of one article (``?currentPage=2``).
_PAGE_PARAMS = ("currentPage", "page")
_WEB_TIMEOUT = 30
#: how many times longer than the page's own article an extraction must be to count as the whole page
_WHOLE_PAGE_FACTOR = 2
_DATE_META = ("article:published_time", "datePublished", "DC.date.issued", "date")
_DEFAULT_SESSIONS_DIR = "~/.claude/projects"
_GITHUB_PAGE_SIZE = 25
_DEFAULT_HISTORY_FILE = "~/.claude/history.jsonl"
_HISTORY_FILENAME = "history.jsonl"
_HISTORY_BRIEF_MARKERS = ("Reply in at most five lines",)
# A dispatch brief opens by naming the agent's role ("You are a reviewer", "You are
# repo-sweep (opus, high)") and runs long; "You are right, ..." is the author typing.
# So is "You are the one who ...", "You are the only person who ...", "You are a bit ..." or
# "You are a few commits behind ...".
_HISTORY_BRIEF_START = re.compile(
    r"\AYou are (?!the (?:\w+ )?one (?:who|that|I)\b|the only (?:person|human) (?:who|that|I)\b"
    r"|the best[!.,]|an? (?:bit|little|lot|tad)\b|an? (?:(?:few|couple|couple of|dozen|good|single|whole|full) )*"
    r"(?:commit|release|version|step|minute|hour|day|week|month|year)s? (?:behind|ahead)\b)"
    r"(?:an? |the |[\w.-]+ \()"
)
_HISTORY_BRIEF_MIN_WORDS = 30
# Records of a session log that are of type "user" and that no one typed.
_SESSION_MACHINE_FLAGS = ("isMeta", "isSidechain", "isCompactSummary")
# How a compaction summary starts; logs of older versions have no flag for it.
_SESSION_SUMMARY_START = "This session is being continued from a previous conversation"
# A slash or bang command is one token after the sigil; "/srv/app/x.py fails" is prose.
_HISTORY_COMMAND = re.compile(r"\A[/!][\w:-]+(?:\s|\Z)")
# Claude Code's stand-ins for pasted text and images, not the author's words.
_HISTORY_PLACEHOLDER = re.compile(r"\[(?:Pasted text|Image) #\d+[^\]]*\]")
# Below this a timestamp is in seconds, not milliseconds (1e11 ms is March 1973).
_MS_THRESHOLD = 1e11


def _paths(refs: Iterable[str], suffixes: tuple[str, ...]) -> Iterator[Path]:
    for ref in refs:
        path = Path(os.path.expanduser(ref))
        if path.is_dir():
            yield from sorted(
                p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in suffixes
            )
        elif path.is_file():
            yield path
        else:
            raise PenlikeError(f"{ref}: no such file or folder")


def _addresses(value: Any) -> list[str]:
    from email.utils import getaddresses

    return [addr.lower() for _, addr in getaddresses([str(value or "")]) if addr]


def _own_parts(message: Any) -> Iterator[Any]:
    """The parts of a message that its sender wrote: attached messages are not descended into."""
    if message.get_content_type() == "message/rfc822":
        return
    if message.is_multipart():
        for part in message.get_payload():
            yield from _own_parts(part)
    else:
        yield message


def _message_text(message: Any) -> str:
    """The plain-text body of an email message; HTML-only mail is reduced to its text."""
    import html as _html

    plain, rich = [], []
    for part in _own_parts(message):
        if part.get_content_maintype() != "text" or part.get_filename():
            continue
        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        charset = part.get_content_charset() or "utf-8"
        try:
            body = payload.decode(charset, errors="replace")
        except LookupError:
            body = payload.decode("utf-8", errors="replace")
        (plain if part.get_content_subtype() == "plain" else rich).append(body)
    if plain:
        return "\n".join(plain)
    text = "\n".join(rich)
    # Webmail wraps what is being answered in a marked block; all of it goes.
    text = re.split(
        r"(?i)<(?:div|blockquote)[^>]*class=\"[^\"]*(?:gmail_quote|moz-cite-prefix|yahoo_quoted)",
        text,
    )[0]
    text = re.sub(r"(?is)<(script|style|blockquote).*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", text)
    return _html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")


def _page_date(html: str) -> str | None:
    """The publication date a page states in its metadata, else None (never guessed)."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    found = [
        tag.get("content")
        for name in _DATE_META
        for tag in soup.find_all("meta", attrs={"property": name})
        + soup.find_all("meta", attrs={"name": name})
        + soup.find_all("meta", attrs={"itemprop": name})
    ]
    # A <time> counts only where it dates the article, not a sidebar or a comment.
    found += [t.get("datetime") for t in soup.find_all("time", attrs={"itemprop": "datePublished"})]
    article = soup.find("article")
    if article is not None and (stamp := article.find("time")) is not None:
        found.append(stamp.get("datetime"))
    for value in found:
        try:
            date = parse_date(value) if value else None
        except PenlikeError:
            continue
        if date:
            return date
    return None


def _pattern(name: str, value: str | None) -> re.Pattern | None:
    """``value`` compiled as a multi-line regex; a bad one is an error naming the option."""
    if value is None or value == "":
        return None
    if not isinstance(value, str):  # --option values are read as JSON: 2023 is a number
        raise PenlikeError(f"{name} is a regular expression, written as text; got {value!r}")
    try:
        return re.compile(value, re.M)
    except re.error as error:
        raise PenlikeError(f"{name} is not a regular expression ({error}): {value!r}") from None


def trim_text(
    text: str,
    *,
    drop_through: str | None = None,
    cut_from: str | None = None,
    drop_lines: str | None = None,
) -> str:
    """Remove what is not the author's: a head, a tail, or lines, each named by a regex.

    ``drop_through`` drops the text up to and including the first match (a reader's
    question and its attribution that open a page); ``cut_from`` drops the tail from
    the first match (a book promo, a byline, an edit note); ``drop_lines`` drops every
    line that matches. A pattern that matches nothing changes nothing.

    >>> trim_text("Q?\\n-- reader\\nThe essay.\\nMore.\\nBuy my book\\nterms", drop_through=r"^-- reader\\n",
    ...           cut_from=r"^Buy my book", drop_lines=r"^More")
    'The essay.'
    """
    head, tail, lines = (
        _pattern("drop_through", drop_through),
        _pattern("cut_from", cut_from),
        _pattern("drop_lines", drop_lines),
    )
    if head and (found := head.search(text)):
        text = text[found.end() :]
    if tail and (found := tail.search(text)):
        text = text[: found.start()]
    if lines:
        text = "\n".join(line for line in text.split("\n") if not lines.search(line))
    return text.strip()


def _article_words(html: str) -> int:
    """Words in the page's own ``<article>``/``<main>`` element (0 when it has none)."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    nodes = [*soup.find_all(["article", "main"]), *soup.find_all(attrs={"role": "main"})]
    # the largest: a teaser card or a reader's comment is often an <article> of its own
    return max((len(node.get_text(" ").split()) for node in nodes), default=0)


def page_doc(
    html: str,
    *,
    url: str = "",
    ref: str = "",
    drop_through: str | None = None,
    cut_from: str | None = None,
    drop_lines: str | None = None,
    min_body_words: int | None = None,
) -> dict[str, Any] | None:
    """A web page as a document: its main article only, with title and stated date.

    Site chrome (navigation, sidebars, footers) is removed by ``citeget``'s
    main-content extraction (the ``web`` extra). The date comes from the page's
    metadata (``article:published_time``, ``<time datetime>``) or is left out.

    ``drop_through``, ``cut_from`` and ``drop_lines`` (regexes, see :func:`trim_text`)
    remove text that is not the author's. ``min_body_words`` guards against the case
    where the extractor finds no article and returns the whole page (menus, share
    buttons, readers' comments): when the page's own ``<article>`` (or ``<main>``)
    has fewer than that many words and the extracted text is more than twice as long
    as it, the text is not the article and the page is skipped with a warning
    (``None``). A page with no such element is never skipped by this check.
    """
    try:
        from citeget.fetch import html_to_markdown, page_title
    except ImportError:
        raise PenlikeError(f"reading web pages needs citeget: {_WEB_EXTRA}") from None
    text = html_to_markdown(html, source_url=url, content="main", include_links=False)
    text = re.sub(r"^\s*<!--.*?-->\s*", "", text, flags=re.S)  # citeget's provenance line
    if min_body_words:
        article = _article_words(html)
        if (
            article
            and article < min_body_words
            and len(text.split()) > _WHOLE_PAGE_FACTOR * article
        ):
            warnings.warn(
                f"{url or ref or 'page'}: the main-article extraction looks like the whole "
                f"page (menus, comments) and its own article has under {min_body_words} "
                "words. Skipped.",
                stacklevel=3,
            )
            return None
    before = text.strip()
    text = trim_text(text, drop_through=drop_through, cut_from=cut_from, drop_lines=drop_lines)
    if not text.strip():
        if before:
            warnings.warn(
                f"{url or ref or 'page'}: drop_through / cut_from / drop_lines removed "
                "all of its text. Skipped.",
                stacklevel=3,
            )
        return None
    doc = {
        "text": text,
        "channel": "document",
        "kind": "document",
        "title": page_title(html) or "",
        "ref": ref or url,
        **({"url": url} if url else {}),
    }
    date = _page_date(html)
    return {**doc, "date": date} if date else doc


def _html_file_doc(path: Path) -> dict[str, Any] | None:
    doc = page_doc(path.read_text(encoding="utf-8", errors="replace"), ref=str(path))
    if doc and not doc["title"]:
        doc["title"] = path.stem
    return doc


def _pdf_doc(path: Path) -> dict[str, Any] | None:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise PenlikeError(f"{path}: reading PDFs needs pypdf: {_PDF_EXTRA}") from None
    pages = [page.extract_text() or "" for page in PdfReader(str(path)).pages]
    text = "\n\n".join(pages)
    if len(text.split()) < _MIN_PDF_WORDS_PER_PAGE * max(len(pages), 1):
        warnings.warn(
            f"{path}: no text layer ({len(text.split())} words on {len(pages)} "
            "page(s)); a scan needs OCR first. Skipped.",
            stacklevel=3,
        )
        return None
    return {
        "text": text,
        "channel": "document",
        "kind": "document",
        "title": path.stem,
        "ref": str(path),
    }


def _fetch_html(url: str, *, timeout: int = _WEB_TIMEOUT) -> str | None:
    """The HTML at ``url``, through citeget's guard on private destinations; None if not HTML."""
    try:
        from citeget import netguard
    except ImportError:
        raise PenlikeError(f"the web sourcer needs citeget: {_WEB_EXTRA}") from None
    response = netguard.get(url, timeout=timeout)
    response.raise_for_status()
    content_type = response.headers.get("content-type", "html").lower()
    if "html" not in content_type:
        return None
    if "charset" not in content_type:  # requests would assume ISO-8859-1
        response.encoding = response.apparent_encoding
    return response.text


def _urls(refs: Iterable[str]) -> Iterator[str]:
    """URLs given directly, or listed one per line in a file (a ``#`` line is a comment)."""
    for ref in refs:
        if re.match(r"(?i)https?://", ref):
            yield ref
            continue
        path = Path(os.path.expanduser(ref))
        if not path.is_file():
            raise PenlikeError(f"{ref}: neither a URL nor a file of URLs")
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                yield line


def _article_key(url: str) -> str:
    """``url`` without the query parameters that number an article's pages."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    parts = urlsplit(url)
    query = sorted((k, v) for k, v in parse_qsl(parts.query) if k not in _PAGE_PARAMS)
    return urlunsplit(parts._replace(query=urlencode(query)))


def _join_pages(docs: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """One document per article: *consecutive* pages of the same article joined in order.

    The key drops the page parameters and sorts the rest, so ``?id=7&page=2`` and
    ``?page=3&id=7`` are one article. List an article's pages together.
    """
    from itertools import groupby

    for key, group in groupby(docs, key=lambda d: _article_key(d["url"])):
        pages = list(group)
        first = pages[0]
        if len(pages) == 1:
            yield first
            continue
        yield {
            **first,
            "text": "\n\n".join(p["text"] for p in pages),
            "url": key,
            "ref": key,
        }


_REFUSED = re.compile(
    r"(?i)connection (?:was )?(?:refused|reset|aborted)|reset by peer|remote end closed|RemoteDisconnected"
)


def _refusal(error: Exception, url: str) -> str | None:
    """A plain sentence when ``error`` is the site turning us away (not retried), else ``None``.

    A mistyped domain, an expired certificate or a timeout are not refusals and get
    the generic message.
    """
    status = getattr(getattr(error, "response", None), "status_code", None)
    if status == 429:
        return (
            f"{url}: the site says too many requests (429). Wait, and gather again "
            "with --option pause=5 (seconds between pages). Skipped."
        )
    if status == 403:
        return f"{url}: the site refused the request (403). It is not retried: use other pages. Skipped."
    refused = isinstance(error, (ConnectionRefusedError, ConnectionResetError))
    if refused or _REFUSED.search(f"{type(error).__name__} {error}"):
        return (
            f"{url}: the site refused the connection. It is not retried: it may block "
            "fetchers for a while, so use other pages or try later. Skipped."
        )
    return None


def web(
    *refs: str,
    join_pages: bool = False,
    timeout: int = _WEB_TIMEOUT,
    get: Callable[[str], str | None] | None = None,
    pause: float = 0,
    drop_through: str | None = None,
    cut_from: str | None = None,
    drop_lines: str | None = None,
    min_body_words: int | None = None,
    sleep: Callable[[float], Any] = time.sleep,
    **_: Any,
) -> Iterator[dict[str, Any]]:
    """Published web pages, by URL or from files listing URLs: the main article of each.

    Each page goes through :func:`page_doc` (site chrome removed, date only when
    the page states one; the ``web`` extra). ``join_pages`` (``--option
    join_pages=true``) joins consecutive pages of one article (URLs differing only
    in ``currentPage`` or ``page``) into one text. A page that cannot be fetched
    is skipped with a warning; a site that refuses the connection is said so, once
    per page and never retried. ``get`` replaces the fetcher (``url -> html``).

    Options (``--option name=value``), all off by default:

    - ``pause``: seconds to wait between pages (a site that answers 429 to quick runs).
    - ``drop_through``, ``cut_from``, ``drop_lines``: regexes that remove text that is
      not the author's (see :func:`trim_text`).
    - ``min_body_words``: skip a page whose extraction looks like the whole page
      (see :func:`page_doc`).
    """
    try:
        seconds = float(timeout)
    except (TypeError, ValueError):
        raise PenlikeError(f"timeout must be a number of seconds, got {timeout!r}") from None
    try:
        wait = float(pause)
        if isinstance(min_body_words, bool) or (
            isinstance(min_body_words, float) and not min_body_words.is_integer()
        ):
            raise ValueError
        words = int(min_body_words) if min_body_words not in (None, "") else None
    except (TypeError, ValueError):
        raise PenlikeError(
            f"pause is a number of seconds and min_body_words a whole number, got "
            f"pause={pause!r}, min_body_words={min_body_words!r}"
        ) from None
    if not math.isfinite(wait) or wait < 0:
        raise PenlikeError(f"pause must be a finite number of seconds, not negative, got {pause!r}")
    trim = dict(drop_through=drop_through, cut_from=cut_from, drop_lines=drop_lines)
    for name, value in trim.items():
        _pattern(name, value)  # a bad regex fails now, before the first request
    fetch = get or (lambda url: _fetch_html(url, timeout=seconds))

    def pages() -> Iterator[dict[str, Any]]:
        first = True
        for url in _urls(refs):
            if wait and not first:
                sleep(wait)
            first = False
            try:
                html = fetch(url)
                doc = (
                    None if html is None else page_doc(html, url=url, min_body_words=words, **trim)
                )
            except PenlikeError:
                raise
            except Exception as error:  # one bad page must not end the whole gather
                warnings.warn(
                    _refusal(error, url) or f"{url}: not read ({error}). Skipped.", stacklevel=3
                )
                continue
            if html is None:
                warnings.warn(f"{url}: not an HTML page. Skipped.", stacklevel=3)
            elif doc:
                yield doc

    if str(join_pages).lower() in ("1", "true", "yes"):
        yield from _join_pages(pages())
    else:
        yield from pages()  # lazily, so a gather with a limit stops fetching


def _email_doc(message: Any, *, me: Iterable[str], ref: str) -> dict[str, Any] | None:
    sender = _addresses(message.get("From"))
    labels = str(message.get("X-Gmail-Labels") or "")
    mine = {m.lower() for m in me}
    is_self: bool | None = None
    if mine:
        is_self = bool(sender) and sender[0] in mine
    elif re.search(r"(?i)\bsent\b", labels):
        is_self = True
    text = _message_text(message)
    if not text.strip():
        return None
    try:
        date = parse_date(message.get("Date"))
    except PenlikeError:
        date = None
    return {
        "text": text,
        "date": date,
        "channel": "email",
        "kind": "message",
        "title": str(message.get("Subject") or ""),
        "author": sender[0] if sender else "",
        "is_self": is_self,
        "to": _addresses(message.get("To")),
        "cc": _addresses(message.get("Cc")),
        "reply": bool(message.get("In-Reply-To")),
        "ref": ref,
    }


def files(*refs: str, me: Iterable[str] = (), **_: Any) -> Iterator[dict[str, Any]]:
    """Text files and folders of them (``.txt``, ``.md``, ``.rst``, ``.html``, ``.pdf``), and ``.eml`` messages.

    A folder is read recursively. A text file is one document; it has no date (a
    file's modification time says when it was copied, not when it was written) and
    no addressee, so it is filed as a ``document``. An ``.html`` file is reduced to
    its main article, dated only when the page says so (see :func:`page_doc`; the
    ``web`` extra). A ``.pdf`` is read from its text layer (the ``pdf`` extra); one
    without, such as a scan, is skipped with a warning.
    """
    from email import message_from_bytes

    for path in _paths(refs, (*_TEXT_SUFFIXES, *_HTML_SUFFIXES, ".pdf", ".eml")):
        suffix = path.suffix.lower()
        if suffix in (".eml", ".pdf", *_HTML_SUFFIXES):
            if suffix == ".eml":
                doc = _email_doc(message_from_bytes(path.read_bytes()), me=me, ref=str(path))
            else:
                try:
                    doc = _pdf_doc(path) if suffix == ".pdf" else _html_file_doc(path)
                except PenlikeError:
                    raise
                except Exception as error:  # one damaged file must not end the gather
                    warnings.warn(f"{path}: not read ({error}). Skipped.", stacklevel=2)
                    continue
            if doc:
                yield doc
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if text.strip():
            yield {
                "text": text,
                "channel": "document",
                "kind": "document",
                "title": path.stem,
                "ref": str(path),
            }


def jsonl(*refs: str, **_: Any) -> Iterator[dict[str, Any]]:
    """JSON Lines files, one document per line: the interchange format for custom sources.

    Anything that can write ``{"text": ..., "date": ..., "to": [...]}`` lines can feed
    a model, in any language and by any means.
    """
    for path in _paths(refs, (".jsonl", ".ndjson")):
        with path.open(encoding="utf-8") as lines:
            for number, line in enumerate(lines, 1):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as error:
                    raise PenlikeError(f"{path}:{number}: not JSON ({error.msg})") from None
                record.setdefault("ref", f"{path}:{number}")
                yield record


def mbox(*refs: str, me: Iterable[str] = (), **_: Any) -> Iterator[dict[str, Any]]:
    """Mailbox archives in mbox format, such as a mail export from a webmail provider.

    Pass the author's own addresses as ``me`` so that only what they sent is kept.
    Without it, messages carrying a "Sent" label are taken as the author's and the
    rest are left undecided.
    """
    import mailbox

    for path in _paths(refs, (".mbox", "")):
        box = mailbox.mbox(str(path), create=False)
        try:
            for index, message in enumerate(box):
                doc = _email_doc(message, me=me, ref=f"{path}#{index}")
                if doc:
                    yield doc
        finally:
            box.close()


def _message_key(message: Any) -> Any:
    """What tells a message from the others: its id, or what it says when it has none."""
    return message.id or (message.sent_at, message.author.native_id, message.text)


def _newest_first(read: Callable[..., list], ref: str, *, limit: int | None, **options) -> Iterator:
    """The messages of a conversation, the newest first, a longer stretch at a time.

    A channel gives its most recent messages up to a number. How many of them are kept
    (by author, by date, as new) is for the caller to say, so when it comes back for more,
    twice as many are read, until the conversation has no more. When a longer read fails
    (a rate limit), what was read before stands, and a warning says so.
    """
    if not limit:
        yield from read(ref, limit=None, **options)
        return
    seen: set[Any] = set()
    while True:
        try:
            batch = read(ref, limit=limit, **options)
        except Exception as error:
            if not seen:
                raise
            warnings.warn(f"{ref}: stopped at {len(seen)} messages ({error})", stacklevel=2)
            return
        fresh = [m for m in reversed(batch) if _message_key(m) not in seen]
        seen.update(map(_message_key, fresh))
        yield from fresh
        if len(batch) < limit or not fresh:
            return
        limit *= 2


def correspond(
    *refs: str,
    since: str | None = None,
    limit: int | None = None,
    me: Iterable[str] = (),
    registry: Any = None,
    **_: Any,
) -> Iterator[dict[str, Any]]:
    """Conversations read through ``correspond``, the facade over communication channels.

    Each reference is a correspond conversation reference, for example
    ``github:owner/repo#12`` or ``email:``. Any channel registered with correspond
    works, including one you add yourself. Needs ``pip install 'penlike[correspond]'``.
    ``limit`` is how many messages are read at first: whoever iterates further is given
    older ones, so stop at the number you want, as ``gather`` does.

    A message is the author's when the channel says so, or when its sender is one of
    ``me``: a channel read through a bot's account knows only the bot as itself.
    """
    mine = {str(m).lower().removeprefix("@") for m in me}
    try:
        import correspond as _correspond
    except ImportError:
        raise PenlikeError(
            "the correspond sourcer needs the correspond package:\n"
            "    pip install 'penlike[correspond]'"
        ) from None
    if not refs:
        raise PenlikeError(
            "give at least one conversation reference, for example github:owner/repo#12"
        )
    for ref in refs:
        read = _correspond.read
        for message in _newest_first(read, ref, limit=limit, since=since, registry=registry):
            native = dict(message.native or {})
            channel = message.conversation.channel
            yield {
                "text": message.text,
                "date": message.sent_at,
                "channel": channel,
                "kind": "reply" if message.reply_to else "message",
                "title": str(native.get("subject") or native.get("title") or ""),
                "author": message.author.handle or message.author.native_id,
                "is_self": bool(message.author.is_self) or bool(mine & _names_of(message.author)),
                "to": native.get("to") or [],
                "cc": native.get("cc") or [],
                "audience": "public" if channel == "github" else None,
                "reply": message.reply_to is not None,
                "url": message.url or "",
                "ref": str(ref),
            }


def _names_of(author: Any) -> set[str]:
    """What a channel calls the sender of a message: a handle, an address, a number."""
    names = {str(n).lower() for n in (author.handle, author.native_id) if n}
    return names | {name.removeprefix("@") for name in names}


_GITHUB_FIELDS = "body createdAt url author { login }"
_GITHUB_THREAD = "__typename title " + _GITHUB_FIELDS + " repository { nameWithOwner isPrivate }"
_GITHUB_QUERIES = {
    "ISSUE": """
query($q: String!, $n: Int!, $after: String) {
  search(query: $q, type: ISSUE, first: $n, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes {
      ... on Issue { %(thread)s comments(first: 100) { nodes { %(fields)s } } }
      ... on PullRequest { %(thread)s comments(first: 100) { nodes { %(fields)s } } }
    }
  }
}"""
    % {"thread": _GITHUB_THREAD, "fields": _GITHUB_FIELDS},
    "DISCUSSION": """
query($q: String!, $n: Int!, $after: String) {
  search(query: $q, type: DISCUSSION, first: $n, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes {
      ... on Discussion { %(thread)s comments(first: 50) { nodes { %(fields)s
        replies(first: 50) { nodes { %(fields)s } } } } }
    }
  }
}"""
    % {"thread": _GITHUB_THREAD, "fields": _GITHUB_FIELDS},
}
_GITHUB_KINDS = {"Issue": "issue", "PullRequest": "pull-request", "Discussion": "discussion"}


def _github_docs(node: dict[str, Any], login: str) -> Iterator[dict[str, Any]]:
    repo = node.get("repository") or {}
    thread = _GITHUB_KINDS.get(node.get("__typename", ""), "thread")
    common = {
        "channel": "github",
        "audience": "few" if repo.get("isPrivate") else "public",
        "title": node.get("title") or "",
        "ref": repo.get("nameWithOwner") or "",
    }

    def doc(item: dict[str, Any], *, reply: bool) -> dict[str, Any] | None:
        author = ((item.get("author") or {}).get("login") or "").lower()
        if author != login.lower() or not (item.get("body") or "").strip():
            return None
        return {
            **common,
            "text": item["body"],
            "date": item.get("createdAt"),
            "url": item.get("url") or "",
            "author": author,
            "is_self": True,
            "reply": reply,
            "kind": f"{thread}-reply" if reply else thread,
        }

    first = doc(node, reply=False)
    if first:
        yield first
    for comment in ((node.get("comments") or {}).get("nodes")) or []:
        found = doc(comment, reply=True)
        if found:
            yield found
        for reply in ((comment.get("replies") or {}).get("nodes")) or []:
            found = doc(reply, reply=True)
            if found:
                yield found


def github(
    *refs: str,
    since: str | None = None,
    until: str | None = None,
    limit: int | None = None,
    kinds: Iterable[str] = ("discussion", "issue"),
    run: Callable[..., Any] = subprocess.run,
    **_: Any,
) -> Iterator[dict[str, Any]]:
    """What one GitHub user wrote: discussions, issues, pull requests and comments on them.

    Each reference is a login, optionally narrowed to a repository or an owner:
    ``octocat``, ``octocat@owner/repo``, ``octocat@owner``. It goes through the
    ``gh`` command line tool and its login, so private repositories the login can
    read are included.

    Limits: GitHub search returns at most 1000 threads per query; the first 100
    comments of a thread are read (50 for a discussion, with 50 replies each);
    review comments on the lines of a pull request are not read. ``kinds`` keeps
    ``discussion``, ``issue`` (which includes pull requests) or both.
    """
    if not shutil.which("gh") and run is subprocess.run:
        raise PenlikeError("the github sourcer needs the GitHub CLI: https://cli.github.com")
    if not refs:
        raise PenlikeError("give the login to collect, for example: github octocat")
    # Only `until` narrows the search: a thread's creation date bounds the dates of
    # everything in it from below, so `since` would drop later comments on older threads.
    window = f" created:*..{parse_date(until)[:10]}" if until else ""
    wanted = {k.strip().lower() for k in ([kinds] if isinstance(kinds, str) else kinds)}
    wanted = {k for kind in wanted for k in kind.split(",") if k}
    unknown = wanted - {"discussion", "issue"}
    if unknown or not wanted:
        raise PenlikeError(
            f"kinds must be 'discussion', 'issue' or both; got {sorted(unknown) or 'nothing'}"
        )
    types = [t for t in ("DISCUSSION", "ISSUE") if t.lower() in wanted]
    seen: set[str] = set()
    for ref in refs:
        login, _, scope = ref.partition("@")
        scoped = ""
        if scope:
            scoped = f" repo:{scope}" if "/" in scope else f" user:{scope}"
        for search_type in types:
            for role in ("author", "commenter"):
                query = f"{role}:{login}{scoped}{window}"
                after = None
                while True:
                    command = [
                        "gh", "api", "graphql",
                        "-f", f"query={_GITHUB_QUERIES[search_type]}",
                        "-f", f"q={query}",
                        "-F", f"n={_GITHUB_PAGE_SIZE}",
                    ]  # fmt: skip
                    if after:
                        command += ["-f", f"after={after}"]
                    done = run(command, capture_output=True, text=True)
                    if done.returncode:
                        raise PenlikeError(
                            f"gh failed on {query!r}: {(done.stderr or '').strip()[:300]}"
                        )
                    search = json.loads(done.stdout)["data"]["search"]
                    for node in search["nodes"]:
                        for doc in _github_docs(node or {}, login):
                            if doc["url"] in seen:
                                continue
                            seen.add(doc["url"])
                            yield doc
                    if not search["pageInfo"]["hasNextPage"]:
                        break
                    after = search["pageInfo"]["endCursor"]


def claude_sessions(
    *refs: str,
    drop_briefs: bool = True,
    brief_markers: Iterable[str] = _HISTORY_BRIEF_MARKERS,
    **_: Any,
) -> Iterator[dict[str, Any]]:
    """What the author typed to a coding agent, from saved Claude Code session logs.

    This is how a person writes to an agent, which is rarely how they write to
    people. It gets its own register (``agent``) and should not be the basis of a
    model meant for writing to humans.

    What a machine wrote is left out: the summary that a long session goes on from, and
    (``drop_briefs``, ``brief_markers``, as for ``history``) briefs from another agent.
    A warning says how many briefs were left out, since a long prompt may look like one.
    """
    markers = _markers(brief_markers)
    roots = refs or (_DEFAULT_SESSIONS_DIR,)
    briefs = 0

    def tell() -> None:
        if briefs:
            warnings.warn(
                f"left out {briefs} prompt(s) that look like briefs from another agent; "
                "to keep them: --option drop_briefs=false",
                stacklevel=3,
            )

    try:
        for path in _paths(roots, (".jsonl",)):
            with path.open(encoding="utf-8", errors="replace") as lines:
                for line in lines:
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(record, dict) or record.get("type") != "user":
                        continue
                    if any(record.get(flag) for flag in _SESSION_MACHINE_FLAGS):
                        continue
                    content = (record.get("message") or {}).get("content")
                    if isinstance(content, list):
                        content = "\n".join(
                            block.get("text", "")
                            for block in content
                            if isinstance(block, dict) and block.get("type") == "text"
                        )
                    if not isinstance(content, str) or not content.strip():
                        continue
                    if content.lstrip().startswith(("<", "[")) or "<system-reminder>" in content:
                        continue  # harness wrappers, pasted tool output, interruptions
                    if content.lstrip().startswith(_SESSION_SUMMARY_START):
                        continue
                    if drop_briefs and _is_brief(content.strip(), markers):
                        briefs += 1
                        continue
                    yield {
                        "text": content,
                        "date": record.get("timestamp"),
                        "channel": "agent",
                        "kind": "prompt",
                        "audience": "agent",
                        "is_self": True,
                        "ref": str(path),
                    }
    except GeneratorExit:  # the reader has enough texts, and is told as well
        tell()
        raise
    tell()


def _history_label(path: Path, labels: Mapping[str, str] | None) -> str:
    for key, label in (labels or {}).items():
        if Path(os.path.expanduser(key)).resolve() == path.resolve():
            return str(label)
    if path.name == _HISTORY_FILENAME:
        parent = path.resolve().parent.name.lstrip(".")
        if parent:
            return parent
    return path.stem


def _markers(given: str | Iterable[str]) -> tuple[str, ...]:
    """The markers in lower case; one string is one marker, not its letters."""
    return tuple(m.lower() for m in ([given] if isinstance(given, str) else given) if m)


def _is_brief(text: str, markers: tuple[str, ...]) -> bool:
    if any(m in text.lower() for m in markers):
        return True
    return bool(_HISTORY_BRIEF_START.match(text)) and len(text.split()) >= _HISTORY_BRIEF_MIN_WORDS


def history(
    *refs: str,
    drop_commands: bool = True,
    drop_briefs: bool = True,
    brief_markers: Iterable[str] = _HISTORY_BRIEF_MARKERS,
    labels: Mapping[str, str] | None = None,
    **_: Any,
) -> Iterator[dict[str, Any]]:
    """What the author typed to a coding agent, from Claude Code's prompt history, across machines.

    Unlike ``claude_sessions``, which digs prompts out of session transcripts, this
    reads the prompt history file itself (``history.jsonl``): it needs no wrapper
    filtering, and it outlives the transcripts that servers purge. Pass one history
    file per machine. Each file's label (``labels[path]``, else the parent folder for
    ``history.jsonl``, else the file name) starts the ``ref``, which is
    ``<label>:<session id>``, one per session as for ``claude_sessions``.

    Long pastes are stored apart and replaced in the text by placeholders such as
    ``[Pasted text #1 +40 lines]``, which are removed here; a short paste is part of
    the text and stays. Filters, each switchable: slash and bang commands
    (``drop_commands``); agent-written dispatch briefs, which contain one of
    ``brief_markers`` or open by naming the agent's role and run long
    (``drop_briefs``). Short prompts are dropped by ``gather``'s ``min_words``.

    Typed prompts often hold pasted passwords and keys. When ``config2py`` is
    installed, the first prompt read that looks like it holds a credential raises
    a warning; the texts are kept, so screen the corpus before building a model.
    """
    markers = _markers(brief_markers)
    try:
        from config2py import has_secret
    except ImportError:
        has_secret = None
    warned = False
    for path in _paths(refs or (_DEFAULT_HISTORY_FILE,), (".jsonl",)):
        label = _history_label(path, labels)
        with path.open(encoding="utf-8", errors="replace") as lines:
            for line in lines:
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(record, dict):
                    continue
                text, stamp = record.get("display"), record.get("timestamp")
                if not isinstance(text, str):
                    continue
                if isinstance(stamp, bool) or not isinstance(stamp, (int, float)):
                    continue
                text = _HISTORY_PLACEHOLDER.sub("", text).strip()
                if not text:
                    continue
                if drop_commands and _HISTORY_COMMAND.match(text):
                    continue
                if drop_briefs and _is_brief(text, markers):
                    continue
                if not warned:
                    if has_secret is None:
                        warned = True
                        warnings.warn(
                            "history: pasted credentials were not screened; "
                            "installing config2py enables the check",
                            UserWarning,
                            stacklevel=2,
                        )
                    elif has_secret(text):
                        warned = True
                        warnings.warn(
                            "history: a prompt read looks like it holds a credential, and "
                            "others may; the texts were kept, so screen the corpus before "
                            "building a model",
                            UserWarning,
                            stacklevel=2,
                        )
                seconds = stamp / 1000 if stamp >= _MS_THRESHOLD else stamp
                date = datetime.fromtimestamp(seconds, timezone.utc).isoformat()
                session = record.get("sessionId")
                yield {
                    "text": text,
                    "date": date,
                    "channel": "agent",
                    "kind": "prompt",
                    "audience": "agent",
                    "is_self": True,
                    "ref": f"{label}:{session}"
                    if isinstance(session, str) and session
                    else f"{label}:{date}",
                }


#: The built-in sourcers, by the name used on the command line.
SOURCERS: dict[str, Callable[..., Iterable[dict[str, Any]]]] = {
    "files": files,
    "jsonl": jsonl,
    "mbox": mbox,
    "correspond": correspond,
    "github": github,
    "claude-sessions": claude_sessions,
    "history": history,
    "web": web,
}


def resolve_sourcer(source: str | Callable) -> Callable[..., Iterable[dict[str, Any]]]:
    """Find the sourcer a name refers to: built-in, ``module:function``, or ``file.py:function``.

    >>> resolve_sourcer("files") is files
    True
    >>> resolve_sourcer("json:loads").__name__
    'loads'
    """
    if callable(source):
        return source
    if source in SOURCERS:
        return SOURCERS[source]
    if ":" not in source:
        raise PenlikeError(
            f"no sourcer named {source!r}. Built in: {', '.join(sorted(SOURCERS))}. "
            "A custom one is referenced as module:function or path/to/file.py:function"
        )
    location, _, attribute = source.rpartition(":")
    try:
        if location.endswith(".py"):
            path = Path(os.path.expanduser(location))
            spec = importlib.util.spec_from_file_location(path.stem, path)
            if spec is None or spec.loader is None:
                raise ImportError(f"cannot load {path}")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        else:
            module = importlib.import_module(location)
        return getattr(module, attribute)
    except (ImportError, AttributeError, OSError) as error:
        raise PenlikeError(f"cannot load the sourcer {source!r}: {error}") from None


def requirements() -> dict[str, dict[str, Any]]:
    """For each built-in sourcer: what it reads, and whether it can run here."""
    have_correspond = importlib.util.find_spec("correspond") is not None
    have_gh = shutil.which("gh") is not None
    ready = {
        "correspond": (have_correspond, "pip install 'penlike[correspond]'"),
        "web": (importlib.util.find_spec("citeget") is not None, _WEB_EXTRA),
        "github": (
            have_gh,
            "install the GitHub CLI (https://cli.github.com) and run: gh auth login",
        ),
    }
    out = {}
    for name, function in SOURCERS.items():
        ok, fix = ready.get(name, (True, ""))
        out[name] = {
            "reads": (function.__doc__ or "").strip().split("\n")[0],
            "ready": ok,
            **({} if ok else {"to_enable": fix}),
        }
    return out
