"""Each sourcer on invented input. Nothing here reads a real mailbox, account or session."""

import functools
import json
import mailbox
import sys
import warnings
from email.message import EmailMessage
from types import SimpleNamespace

import pytest

import penlike
from penlike import sourcers

ME = "quinn@example.org"


def _mail(sender, to, body, *, date="Mon, 04 Mar 2019 10:00:00 +0000", reply=False):
    message = EmailMessage()
    message["From"], message["To"], message["Date"] = sender, to, date
    message["Subject"] = "About the release"
    if reply:
        message["In-Reply-To"] = "<earlier@example.org>"
    message.set_content(body)
    return message


def test_mbox_keeps_metadata_and_tells_the_author_from_the_others(tmp_path):
    path = tmp_path / "archive.mbox"
    box = mailbox.mbox(str(path))
    box.add(_mail(ME, "mira@example.org, tomas@example.org", "Shipping on Friday.\n"))
    box.add(_mail("mira@example.org", ME, "Fine by me.\n", reply=True))
    box.close()
    found = list(sourcers.mbox(str(path), me=[ME]))
    assert [d["is_self"] for d in found] == [True, False]
    assert found[0]["to"] == ["mira@example.org", "tomas@example.org"]
    assert found[0]["date"].startswith("2019-03-04") and found[1]["reply"] is True


def test_quoted_replies_are_not_the_authors_words(tmp_path):
    path = tmp_path / "archive.mbox"
    box = mailbox.mbox(str(path))
    body = "Agreed, go ahead.\n\nOn Mon, 4 Mar 2019, Mira wrote:\n> Shall we ship on Friday?\n"
    box.add(_mail(ME, "mira@example.org", body))
    box.close()
    files = {}
    penlike.new("quinn", me=[ME], files=files)
    penlike.gather("quinn", "mbox", [str(path)], min_words=1, files=files)
    (doc,) = penlike.ModelStore("quinn", files=files).read_docs()
    assert doc["text"] == "Agreed, go ahead."


def test_files_reads_folders_and_single_messages(tmp_path):
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "one.md").write_text("A short note about the loader.")
    (tmp_path / "notes" / "skip.bin").write_text("not text")
    (tmp_path / "one.eml").write_bytes(bytes(_mail(ME, "mira@example.org", "See you there.\n")))
    found = list(sourcers.files(str(tmp_path / "notes"), str(tmp_path / "one.eml"), me=[ME]))
    assert [d["channel"] for d in found] == ["document", "email"]
    assert "date" not in found[0]  # a file's modification time is not when it was written


def test_a_missing_path_says_so(tmp_path):
    with pytest.raises(penlike.PenlikeError, match="no such file or folder"):
        list(sourcers.files(str(tmp_path / "nowhere")))


def _github_run(pages):
    calls = []

    def run(command, **_):
        calls.append(command)
        query = next(a for a in command if a.startswith("q="))[2:]
        kind = "DISCUSSION" if "type: DISCUSSION" in command[4] else "ISSUE"
        nodes = pages.get((kind, query.split(":")[0]), [])
        payload = {
            "data": {
                "search": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": nodes}
            }
        }
        return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

    run.calls = calls
    return run


def test_github_keeps_only_what_the_login_wrote():
    def item(login, body, url, **more):
        return {
            "body": body,
            "createdAt": "2020-05-01T00:00:00Z",
            "url": url,
            "author": {"login": login},
            **more,
        }

    thread = item(
        "quinn",
        "How should the loader treat an empty mapping?",
        "https://example.org/d/1",
        __typename="Discussion",
        title="Empty mappings",
        repository={"nameWithOwner": "example/loader", "isPrivate": False},
        comments={
            "nodes": [
                item(
                    "mira",
                    "Raise, I would say.",
                    "https://example.org/d/1#c1",
                    replies={
                        "nodes": [item("quinn", "Agreed, raising.", "https://example.org/d/1#c2")]
                    },
                )
            ]
        },
    )
    run = _github_run({("DISCUSSION", "author"): [thread], ("DISCUSSION", "commenter"): [thread]})
    found = list(sourcers.github("quinn", until="2023-01-01", kinds=["discussion"], run=run))
    assert [d["kind"] for d in found] == ["discussion", "discussion-reply"]
    assert all(d["is_self"] and d["audience"] == "public" for d in found)
    assert any("created:*..2023-01-01" in a for a in run.calls[0])


def test_correspond_is_the_source_seam():
    correspond = pytest.importorskip("correspond")
    testing = pytest.importorskip("correspond.testing")
    fake = testing.demo_channel()
    found = list(sourcers.correspond(f"fake:{testing.DEMO_CONVERSATION}", registry={"fake": fake}))
    assert len(found) == 2 and all(d["channel"] == "fake" for d in found)
    assert {type(d["is_self"]) for d in found} == {bool}
    assert correspond.__name__ == "correspond"


def test_claude_sessions_keeps_what_the_person_typed(tmp_path):
    lines = [
        {"type": "user", "message": {"content": "please rename the loader module"}},
        {"type": "user", "message": {"content": "<system-reminder>ignore</system-reminder>"}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "x"}]}},
        {"type": "assistant", "message": {"content": "Done."}},
    ]
    path = tmp_path / "session.jsonl"
    path.write_text("\n".join(json.dumps(line) for line in lines))
    found = list(sourcers.claude_sessions(str(tmp_path)))
    assert [d["text"] for d in found] == ["please rename the loader module"]
    assert penlike.situate(penlike.normalize_doc(found[0])) == "agent"


def test_a_custom_sourcer_is_a_function_in_a_file(tmp_path):
    (tmp_path / "my_source.py").write_text(
        "def read(*refs, since=None, until=None, limit=None, me=(), **options):\n"
        "    for ref in refs:\n"
        "        yield {'text': f'A line about {ref}, written for the test.',\n"
        "               'channel': 'chat', 'to': ['mira'], 'date': '2018-06-01',\n"
        "               'shout': options.get('shout')}\n"
    )
    files = {}
    penlike.new("quinn", files=files)
    source = f"{tmp_path / 'my_source.py'}:read"
    result = penlike.gather(
        "quinn", source, ["parsers", "stores"], option=["shout=true"], files=files
    )
    assert result["added"] == 2
    docs = penlike.ModelStore("quinn", files=files).read_docs()
    assert {d["flags"]["shout"] for d in docs} == {True}
    penlike.build("quinn", files=files)
    assert set(penlike.registers("quinn", files=files)["registers"]) == {"chat.one"}


def test_a_callable_is_a_sourcer_too():
    def lines(*refs, **_):
        yield {"text": "One text from a function, long enough to keep."}

    files = {}
    penlike.new("notes", kind="corpus", basis="public", files=files)
    assert penlike.gather("notes", functools.partial(lines), files=files)["added"] == 1


def test_dates_bound_what_is_kept(tmp_path):
    path = tmp_path / "dated.jsonl"
    rows = [
        {"text": f"A text dated in {year}, long enough to keep.", "date": f"{year}-06-01"}
        for year in (2015, 2019, 2024)
    ] + [{"text": "A text with no date at all, long enough to keep."}]
    path.write_text("\n".join(json.dumps(r) for r in rows))
    files = {}
    penlike.new("quinn", files=files)
    result = penlike.gather(
        "quinn", "jsonl", [str(path)], since="2016", until="2023-01-01", files=files
    )
    assert result["added"] == 1
    assert result["skipped"] == {"outside the dates": 2, "undated": 1}


def test_what_the_author_did_not_write_is_removed():
    from penlike.base import strip_quoted

    wrapped = (
        "Fine.\n\nOn Mon, 4 Mar 2019 at 10:00, Mira Example <mira@example.org>\nwrote:\n> Shall we?"
    )
    assert strip_quoted(wrapped) == "Fine."
    assert strip_quoted("Gut.\n\nAm 04.03.2019 um 10:00 schrieb Mira:\n> Ja?") == "Gut."
    outlook = "Agreed.\n\nFrom: Mira\nSent: Monday\nTo: Quinn\nSubject: Release\n\nShall we?"
    assert strip_quoted(outlook) == "Agreed."


def test_the_authors_own_prose_is_kept():
    from penlike.base import strip_quoted

    for prose in (
        "Here is the plan.\n\nOn Monday I wrote:\nship it",
        "Two fields matter.\nFrom: the sender\nThat is all.",
        "Above the line.\n_____\nBelow the line.",
    ):
        assert strip_quoted(prose) == prose


def test_html_mail_and_attached_messages(tmp_path):
    from email.message import EmailMessage

    rich = EmailMessage()
    rich["From"], rich["To"] = ME, "mira@example.org"
    rich.set_content(
        "<div>I&#39;m here&nbsp;now &amp; ready.</div>"
        '<div class="gmail_quote">On Monday Mira wrote:<blockquote>secret</blockquote></div>',
        subtype="html",
    )
    assert sourcers._message_text(rich).strip() == "I'm here now & ready."

    inner = _mail("mira@example.org", ME, "Words that the author never wrote.\n")
    outer = _mail(ME, "tomas@example.org", "See the attached note.\n")
    outer.add_attachment(inner)
    assert sourcers._message_text(outer).strip() == "See the attached note."


def test_github_kinds_are_checked():
    run = _github_run({})
    assert list(sourcers.github("quinn", kinds="issue", run=run)) == []
    assert len(run.calls) == 2
    with pytest.raises(penlike.PenlikeError, match="kinds must be"):
        list(sourcers.github("quinn", kinds=["wiki"], run=run))
    list(sourcers.github("quinn", since="2019-01-01", kinds="issue", run=run))
    assert not any("created:" in a for call in run.calls for a in call)


def test_a_sourcer_with_the_wrong_signature_is_explained():
    def bare(path):
        yield {"text": "never reached"}

    files = {}
    penlike.new("quinn", files=files)
    with pytest.raises(penlike.PenlikeError, match="A sourcer is"):
        penlike.gather("quinn", bare, ["x"], files=files)


# --- published writing: .html and .pdf files (saved fixtures, no network) -----

from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def test_html_file_keeps_the_article_and_drops_the_site_chrome():
    pytest.importorskip("citeget")
    (doc,) = sourcers.files(str(FIXTURES / "essay.html"))
    assert doc["title"] == "On Small Tools" and doc["channel"] == "document"
    assert doc["date"].startswith("2014-06-02")
    assert "written in an afternoon" in doc["text"]
    for chrome in ("Subscribe", "Copyright", "About Quinn"):
        assert chrome not in doc["text"]


def test_html_without_a_stated_date_stays_undated(tmp_path):
    pytest.importorskip("citeget")
    page = tmp_path / "note.html"
    page.write_text(
        "<html><body><article><p>" + "A plain sentence. " * 30 + "</p></article></body></html>"
    )
    (doc,) = sourcers.files(str(page))
    assert "date" not in doc and doc["title"] == "note"


def test_pdf_text_layer_is_read():
    pytest.importorskip("pypdf")
    (doc,) = sourcers.files(str(FIXTURES / "essay.pdf"))
    assert "written in an afternoon" in doc["text"] and doc["title"] == "essay"


def test_a_scanned_pdf_warns_and_yields_nothing():
    pytest.importorskip("pypdf")
    with pytest.warns(UserWarning, match="no text layer"):
        assert list(sourcers.files(str(FIXTURES / "scan.pdf"))) == []


def test_a_folder_mixes_text_html_and_pdf(tmp_path):
    pytest.importorskip("citeget")
    pytest.importorskip("pypdf")
    for name in ("essay.html", "essay.pdf"):
        (tmp_path / name).write_bytes((FIXTURES / name).read_bytes())
    (tmp_path / "draft.md").write_text("A short draft.")
    assert len(list(sourcers.files(str(tmp_path)))) == 3


# --- the web sourcer: an injected fetcher serves saved pages (no network) -----


def _page(title, body, *, date=None):
    meta = f'<meta property="article:published_time" content="{date}">' if date else ""
    nav = "<nav><a href='/'>Home</a> <a href='/essays'>Essays</a></nav>"
    return f"<html><head><title>{title}</title>{meta}</head><body>{nav}<article><p>{body}</p></article></body></html>"


def test_web_reads_urls_and_url_files_with_an_injected_fetcher(tmp_path):
    pytest.importorskip("citeget")
    essay = (FIXTURES / "essay.html").read_text()
    pages = {"https://example.org/small-tools": essay, "https://example.org/pdf": None}
    listing = tmp_path / "urls.txt"
    listing.write_text("# essays\nhttps://example.org/small-tools\n\nhttps://example.org/pdf\n")
    with pytest.warns(UserWarning, match="not an HTML page"):
        docs = list(sourcers.web(str(listing), get=pages.get))
    (doc,) = docs
    assert doc["url"] == "https://example.org/small-tools" and doc["title"] == "On Small Tools"
    assert doc["date"].startswith("2014-06-02") and "Subscribe" not in doc["text"]


def test_web_joins_the_pages_of_one_article(tmp_path):
    pytest.importorskip("citeget")
    base = "https://example.org/essay?id=7"
    pages = {
        base: _page("Essay", "First page sentence. " * 30, date="2011-02-03"),
        f"{base}&currentPage=2": _page("Essay", "Second page sentence. " * 30),
        "https://example.org/other": _page("Other", "Another essay sentence. " * 30),
    }
    docs = list(sourcers.web(*pages, get=pages.get, join_pages="true"))
    assert [d["url"] for d in docs] == [base, "https://example.org/other"]
    joined = docs[0]["text"]
    assert joined.index("First page") < joined.index("Second page")
    assert docs[0]["date"].startswith("2011-02-03")
    assert len(list(sourcers.web(*pages, get=pages.get))) == 3


def test_web_skips_a_dead_link_and_rejects_a_bad_ref(tmp_path):
    pytest.importorskip("citeget")

    def broken(url):
        raise OSError("connection refused")

    with pytest.warns(UserWarning, match="refused the connection"):  # said plainly, not retried
        assert list(sourcers.web("https://example.org/gone", get=broken)) == []
    with pytest.raises(penlike.base.PenlikeError, match="neither a URL"):
        list(sourcers.web(str(tmp_path / "missing.txt"), get=broken))


def test_gather_web_dry_run_counts_through_the_verb(tmp_path):
    pytest.importorskip("citeget")
    essay = (FIXTURES / "essay.html").read_text()
    sourcer = functools.partial(sourcers.web, get={"https://example.org/a": essay}.get)
    files = {}
    penlike.new("t-pub", kind="corpus", basis="public", files=files)
    out = penlike.gather("t-pub", sourcer, ["https://example.org/a"], dry_run=True, files=files)
    assert out["added"] == 1 and not penlike.ModelStore("t-pub", files=files).read_docs()


def test_page_date_skips_empty_candidates_and_sidebar_times():
    pytest.importorskip("citeget")
    html = (
        '<html><head><meta property="article:published_time" content="">'
        '<meta name="date" content="2012-05-06"></head><body>'
        '<aside><time datetime="2024-01-01">Recent</time></aside>'
        "<article><p>" + "Words of the essay. " * 30 + "</p></article></body></html>"
    )
    assert sourcers.page_doc(html)["date"].startswith("2012-05-06")
    undated = html.replace('<meta name="date" content="2012-05-06">', "")
    assert "date" not in sourcers.page_doc(undated)  # the sidebar <time> is not the article's


def test_web_rejects_a_bad_timeout_and_gather_reports_skips():
    pytest.importorskip("citeget")
    with pytest.raises(penlike.base.PenlikeError, match="timeout"):
        list(sourcers.web("https://example.org/a", timeout="30s"))
    essay = (FIXTURES / "essay.html").read_text()
    pages = {"https://example.org/a": essay, "https://example.org/b": None}
    files = {}
    penlike.new("t-skip", kind="corpus", basis="public", files=files)
    sourcer = functools.partial(sourcers.web, get=pages.get)
    out = penlike.gather("t-skip", sourcer, list(pages), dry_run=True, files=files)
    assert out["added"] == 1
    assert any("not an HTML page" in w for w in out["warnings"])


# --- history ---------------------------------------------------------------

_MS = 1_700_000_000_000  # 2023-11-14T22:13:20+00:00


def _history_file(path, entries):
    rows = []
    for i, entry in enumerate(entries):
        row = {"timestamp": _MS + i * 1000, "project": "/x", "sessionId": "s"}
        row.update(entry if isinstance(entry, dict) else {"display": entry})
        rows.append(json.dumps(row))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(rows))
    return str(path)


def _fake_config2py(monkeypatch, flagged=()):
    module = SimpleNamespace(has_secret=lambda text: text in flagged)
    monkeypatch.setitem(sys.modules, "config2py", module)


_BRIEF = "You are sweep-bot (opus, high). " + " ".join(["Work the issues in order."] * 8)


def test_history_filters(tmp_path, monkeypatch):
    _fake_config2py(monkeypatch)
    path = tmp_path / "h.jsonl"
    _history_file(
        path,
        [
            "please rename the loader module",
            "/clear",
            "  !ls -la /tmp",
            _BRIEF,
            "Do it. Reply in at most five lines, please",
            "You are right, the loader should stay where it is",
            "/srv/proj/x.py has a bug in the loader",
            {
                "display": "keep what I typed here [Pasted text #1 +40 lines]",
                "pastedContents": {"1": "SECRET PASTE"},
            },
            {"display": "[Image #2]"},
            {"display": ""},
            {"timestamp": _MS},
        ],
    )
    with path.open("a") as out:
        out.write("\nnot json\n")
    found = list(sourcers.history(str(path)))
    assert [d["text"] for d in found] == [
        "please rename the loader module",
        "You are right, the loader should stay where it is",
        "/srv/proj/x.py has a bug in the loader",
        "keep what I typed here",
    ]
    assert "SECRET PASTE" not in json.dumps(found) and "Pasted text" not in json.dumps(found)


def test_history_filters_can_be_turned_off(tmp_path, monkeypatch):
    _fake_config2py(monkeypatch)
    path = _history_file(tmp_path / "h.jsonl", ["/clear", _BRIEF, "Reply in at most five lines"])
    assert len(list(sourcers.history(path, drop_commands=False, drop_briefs=False))) == 3
    assert len(list(sourcers.history(path, brief_markers=()))) == 1  # the marker-only entry stays


def test_history_date_ref_and_register(tmp_path, monkeypatch):
    _fake_config2py(monkeypatch)
    path = _history_file(
        tmp_path / "mac.jsonl",
        [
            "please rename the loader module",
            {"display": "seconds, not ms", "timestamp": _MS // 1000, "sessionId": ""},
        ],
    )
    doc, in_seconds = sourcers.history(path)
    assert doc["date"] == "2023-11-14T22:13:20+00:00"
    assert doc["ref"] == "mac:s", "one ref per session, as claude-sessions does"
    assert in_seconds["date"] == "2023-11-14T22:13:20+00:00"
    assert in_seconds["ref"] == "mac:2023-11-14T22:13:20+00:00", "no session id: the date"
    assert penlike.situate(penlike.normalize_doc(doc)) == "agent"


def test_history_ref_labels(tmp_path, monkeypatch):
    _fake_config2py(monkeypatch)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # what expanduser reads on Windows
    dotted = _history_file(tmp_path / ".claude-iq" / "history.jsonl", ["one two three four"])
    named = _history_file(tmp_path / "tw.jsonl", ["one two three four"])
    mapped = _history_file(tmp_path / "other" / "history.jsonl", ["one two three four"])
    found = list(
        sourcers.history(dotted, named, mapped, labels={"~/other/history.jsonl": "laptop"})
    )
    assert [d["ref"].split(":")[0] for d in found] == ["claude-iq", "tw", "laptop"]


def test_history_warns_but_never_shows_the_text(tmp_path, monkeypatch):
    leaked = "use this token " + "sk-" + "abcdefghijklmnop"
    _fake_config2py(monkeypatch, flagged={leaked})
    path = _history_file(tmp_path / "h.jsonl", [leaked, "a harmless typed prompt"])
    with pytest.warns(UserWarning) as caught:
        found = list(sourcers.history(path))
    assert len(found) == 2 and len(caught) == 1
    message = str(caught[0].message)
    assert "credential" in message and "screen the corpus" in message
    assert "sk-" not in message and "abcdefgh" not in message


def test_history_warns_even_when_gather_stops_early(tmp_path, monkeypatch):
    leaked = "use this token " + "sk-" + "abcdefghijklmnop" + " in the loader config"
    _fake_config2py(monkeypatch, flagged={leaked})
    path = _history_file(
        tmp_path / "h.jsonl", [leaked] + [f"prompt number {i} about the loader" for i in range(5)]
    )
    files = {}
    penlike.new("quinn", files=files)
    result = penlike.gather("quinn", "history", [path], limit=1, files=files)
    assert any("credential" in w for w in result["warnings"])


def test_history_warns_when_config2py_is_missing(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "config2py", None)
    path = _history_file(tmp_path / "h.jsonl", ["a harmless typed prompt"])
    with pytest.warns(UserWarning, match="config2py"):
        assert len(list(sourcers.history(path))) == 1
    empty = _history_file(tmp_path / "e.jsonl", ["/clear"])
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # nothing read, so nothing to warn about
        assert list(sourcers.history(empty)) == []


# --- web sourcer options, from the live run of #8 (saved HTML, no network) ---------


def _wordy(n, word="sentence"):
    return " ".join([f"A {word} of the essay."] * n)


def test_trim_text_drops_head_tail_and_lines_and_rejects_a_bad_regex():
    text = "Reader asks?\n-- Pat\nThe essay.\nShare this\nMore of it.\nBuy my book\nterms apply"
    assert sourcers.trim_text(text, drop_through=r"^-- .*\n") == (
        "The essay.\nShare this\nMore of it.\nBuy my book\nterms apply"
    )
    assert sourcers.trim_text(text, cut_from=r"^Buy my book").endswith("More of it.")
    assert "Share this" not in sourcers.trim_text(text, drop_lines=r"^Share")
    assert sourcers.trim_text(text, drop_through=r"no such text") == text  # no match, no change
    with pytest.raises(penlike.base.PenlikeError, match="cut_from is not a regular expression"):
        sourcers.trim_text(text, cut_from="(")


def test_web_trims_each_page_with_the_options(tmp_path):
    pytest.importorskip("citeget")
    body = f"Pat asks why?<br>-- Pat<br>{_wordy(30)}<br>Buy my book now.<br>Prize draw terms."
    page = _page("Essay", body)
    (doc,) = sourcers.web(
        "https://example.org/a",
        get={"https://example.org/a": page}.get,
        drop_through=r"-- Pat\s*",
        cut_from=r"Buy my book",
    )
    assert doc["text"].count("A sentence of the essay.") == 30
    assert "Pat asks" not in doc["text"] and "Prize draw" not in doc["text"]


def test_web_options_are_checked_before_the_first_request():
    pytest.importorskip("citeget")
    for bad, match in (
        ({"drop_lines": "["}, "drop_lines is not a regular expression"),
        ({"cut_from": 2023}, "cut_from is a regular expression, written as text"),
        ({"drop_through": [1]}, "drop_through is a regular expression"),
        ({"pause": "soon"}, "pause"),
        ({"pause": "-1"}, "not negative"),
        ({"pause": "nan"}, "finite"),
        ({"pause": "inf"}, "finite"),
        ({"min_body_words": True}, "min_body_words"),
        ({"min_body_words": 1.7}, "min_body_words"),
    ):
        with pytest.raises(penlike.base.PenlikeError, match=match):
            list(sourcers.web("https://example.org/a", get={}.get, **bad))


def test_gather_passes_option_strings_to_the_web_sourcer():
    pytest.importorskip("citeget")
    files = {}
    penlike.new("t-opt", kind="corpus", basis="public", files=files)
    pages = {"https://example.org/a": _page("Essay", "Top line.<br>" + _wordy(30) + "<br>Buy my book.")}
    sourcer = functools.partial(sourcers.web, get=pages.get)
    penlike.gather("t-opt", sourcer, ["https://example.org/a"], option=["cut_from=Buy my book", "pause=0"], files=files)
    (doc,) = penlike.ModelStore("t-opt", files=files).read_docs()
    assert "Buy my book" not in doc["text"] and "Top line" in doc["text"]
    with pytest.raises(penlike.base.PenlikeError, match="written as text"):
        penlike.gather("t-opt", sourcer, ["https://example.org/a"], option=["cut_from=2023"], files=files)


def test_trimming_away_all_the_text_warns():
    pytest.importorskip("citeget")
    with pytest.warns(UserWarning, match="removed all of its text"):
        assert sourcers.page_doc(_page("E", _wordy(30)), url="https://example.org/a", drop_through=r"[\s\S]*") is None


def test_web_pauses_between_pages_but_not_before_the_first():
    pytest.importorskip("citeget")
    pages = {f"https://example.org/{n}": _page(f"P{n}", _wordy(30)) for n in range(3)}
    naps = []
    docs = list(sourcers.web(*pages, get=pages.get, pause="2.5", sleep=naps.append))
    assert len(docs) == 3 and naps == [2.5, 2.5]
    naps.clear()
    list(sourcers.web(*pages, get=pages.get, sleep=naps.append))
    assert naps == []


@pytest.mark.parametrize(
    "error",
    [ConnectionResetError("reset by peer"), ConnectionRefusedError(), OSError("Connection aborted.", "RemoteDisconnected")],
)
def test_web_says_when_a_site_refuses_and_does_not_retry_variants(error):
    pytest.importorskip("citeget")

    def refuse(url):
        raise error

    with pytest.warns(UserWarning, match="refused the connection"):
        assert list(sourcers.web("https://example.org/a", get=refuse)) == []


@pytest.mark.parametrize(
    "error", [OSError("Name or service not known"), TimeoutError("timed out"), OSError("certificate verify failed")]
)
def test_a_mistyped_domain_or_bad_certificate_is_not_called_a_refusal(error):
    pytest.importorskip("citeget")

    def broken(url):
        raise error

    with pytest.warns(UserWarning, match="not read") as record:
        list(sourcers.web("https://example.org/a", get=broken))
    assert "refused" not in str(record[0].message)


def test_web_says_403_is_a_refusal():
    pytest.importorskip("citeget")

    class Forbidden(Exception):
        response = type("R", (), {"status_code": 403})()

    def forbidden(url):
        raise Forbidden("403")

    with pytest.warns(UserWarning, match="refused the request \\(403\\)"):
        list(sourcers.web("https://example.org/a", get=forbidden))


def test_web_says_when_a_site_refuses_and_does_not_retry():
    pytest.importorskip("citeget")
    calls = []

    def refuse(url):
        calls.append(url)
        raise ConnectionResetError("reset by peer")

    with pytest.warns(UserWarning, match="refused the connection") as record:
        assert list(sourcers.web("https://example.org/a", get=refuse)) == []
    assert calls == ["https://example.org/a"] and "not retried" in str(record[0].message)


def test_web_names_the_pause_option_on_a_429():
    pytest.importorskip("citeget")

    class TooMany(Exception):
        response = type("R", (), {"status_code": 429})()

    def limited(url):
        raise TooMany("429")

    with pytest.warns(UserWarning, match="pause=5"):
        assert list(sourcers.web("https://example.org/a", get=limited)) == []


def _whole_page(article_words):
    """A page whose 'main' extraction falls back to the whole page: menus, a short article, comments."""
    menu = "".join(f"<li><a href='/{n}'>Menu entry {n} of the site</a></li>" for n in range(40))
    comments = "".join(f"<p>Reader {n} says something at length about it.</p>" for n in range(40))
    return (
        f"<html><head><title>Post</title></head><body><ul>{menu}</ul>"
        f"<div><p>Skip to content</p></div><div>{comments}</div>"
        f"<article><p>{_wordy(article_words)}</p></article></body></html>"
    )


def test_min_body_words_skips_a_page_whose_main_text_is_the_whole_page():
    pytest.importorskip("citeget")
    page = _whole_page(3)
    assert sourcers.page_doc(page, url="https://example.org/p") is not None  # off by default
    with pytest.warns(UserWarning, match="looks like the whole page"):
        assert sourcers.page_doc(page, url="https://example.org/p", min_body_words=50) is None


def test_min_body_words_keeps_a_real_article():
    pytest.importorskip("citeget")
    page = _page("Essay", _wordy(80))
    assert sourcers.page_doc(page, url="https://example.org/p", min_body_words=50) is not None


def test_min_body_words_uses_the_largest_article_not_the_first():
    pytest.importorskip("citeget")
    page = (
        "<html><head><title>Essay</title></head><body><article><p>Related: a teaser.</p></article>"
        f"<main><p>{_wordy(300)}</p></main></body></html>"
    )
    assert sourcers.page_doc(page, url="https://example.org/p", min_body_words=50) is not None


def test_min_body_words_never_skips_a_page_with_no_article_element():
    pytest.importorskip("citeget")
    page = f"<html><head><title>Essay</title></head><body><div><p>{_wordy(10)}</p></div></body></html>"
    assert sourcers.page_doc(page, url="https://example.org/p", min_body_words=500) is not None
