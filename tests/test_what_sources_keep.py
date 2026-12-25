"""What a source gives a model: the author's own texts, and as many as were asked for."""

import json
import warnings
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import penlike
from penlike import sourcers

SUMMARY = "This session is being continued from a previous conversation that ran out of context."
BRIEF = "You are sweep-bot (opus, high). " + " ".join(["Work the issues in order."] * 8)


def _session(folder, *records):
    path = folder / "session.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
    return str(path)


def _typed(text, **flags):
    return {"type": "user", "message": {"content": text}, **flags}


def test_sessions_leave_out_what_a_machine_wrote(tmp_path):
    path = _session(
        tmp_path,
        _typed("please rename the loader module"),
        _typed("A summary in other words, of the whole session.", isCompactSummary=True),
        _typed([{"type": "text", "text": SUMMARY + " The summary below covers it."}]),
        _typed(BRIEF),
        _typed("Do it. Reply in at most five lines, please"),
        _typed("You are right, the loader should stay where it is"),
        ["not a record"],
    )
    typed = ["please rename the loader module", "You are right, the loader should stay where it is"]
    with pytest.warns(UserWarning, match=r"left out 2 prompt\(s\)"):
        assert [d["text"] for d in sourcers.claude_sessions(path)] == typed
    assert len(list(sourcers.claude_sessions(path, drop_briefs=False))) == 4
    with pytest.warns(UserWarning, match=r"left out 1 "):
        assert len(list(sourcers.claude_sessions(path, brief_markers=()))) == 3
    with pytest.warns(UserWarning, match=r"left out 2 "):  # one string is one marker
        assert len(list(sourcers.claude_sessions(path, brief_markers="at most five"))) == 2


def test_a_brief_for_the_one_agent_of_a_kind_is_left_out(tmp_path):
    openings = [
        "You are the only agent on",
        "You are the one agent allowed in",
        "You are the last reviewer of",
        "You are the only person on",
        "You are a release agent for",
        "You are a coding agent behind a proxy in",
        "You are a reviewer working ahead of the others in",
        "You are a reviewer two commits behind main in",
        "You are the reviewer a day ahead of the team in",
        "You are a coordinator of a few agents in",
    ]
    path = _session(
        tmp_path, *[_typed(o + " this repository" + " and so on" * 12) for o in openings]
    )
    with pytest.warns(UserWarning, match=r"left out 10 "):
        assert not list(sourcers.claude_sessions(path))


@pytest.mark.parametrize(
    "opening",
    [
        "You are the one who renamed it,",
        "You are a bit fast here,",
        "You are the only person who knows it,",
        "You are the only one that knows it,",
        "You are a few commits behind,",
        "You are a couple of commits behind,",
        "You are a commit behind,",
        "You are a whole release ahead of me,",
        "You are two commits behind,",
        "You are the only human who knows it,",
    ],
)
def test_a_long_prompt_of_the_authors_own_is_kept(tmp_path, recwarn, opening):
    text = opening + " so please look again at the loader" * 6
    path = _session(tmp_path, _typed(text), _typed("a side note", isSidechain=True))
    assert [d["text"] for d in sourcers.claude_sessions(path)] == [text] and not recwarn


@pytest.mark.parametrize("limit", [None, 1, 2])
def test_a_limit_does_not_hide_how_many_briefs_were_left_out(tmp_path, limit):
    typed = [_typed(f"please rename the loader module number {n}") for n in range(2)]
    path = _session(tmp_path, _typed(BRIEF), *typed)
    files = {}
    penlike.new("quinn", files=files)
    result = penlike.gather("quinn", "claude-sessions", [path], limit=limit, files=files)
    assert result["added"] == (limit or 2)
    assert [w for w in result["warnings"] if "left out 1 prompt(s)" in w]


def test_a_source_of_ones_own_can_be_read_on_after_a_limit():
    texts = ({"text": f"The tide table number {n} is on the wall."} for n in range(5))
    files = {}
    penlike.new("quinn", files=files)
    added = [
        penlike.gather("quinn", lambda *a, **k: texts, limit=2, files=files)["added"]
        for _ in range(3)
    ]
    assert added == [2, 2, 1]


def test_a_reading_that_fails_is_told_as_its_own_error(tmp_path):
    path = _session(tmp_path, _typed(BRIEF))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(penlike.PenlikeError, match="no such file"):
            list(sourcers.claude_sessions(path, str(tmp_path / "gone.jsonl")))


@pytest.mark.parametrize("flag", ["isMeta", "isSidechain"])
def test_records_no_one_typed_are_left_out(tmp_path, flag):
    path = _session(tmp_path, _typed("rename the loader"), _typed("other words", **{flag: True}))
    assert len(list(sourcers.claude_sessions(path))) == 1


# -- correspond ----------------------------------------------------------------------

START = datetime(2020, 1, 1, tzinfo=timezone.utc)


def _message(number, handle, *, is_self=False):
    return SimpleNamespace(
        id=f"m{number}",
        conversation=SimpleNamespace(channel="chat"),
        author=SimpleNamespace(handle=handle, native_id=f"U-{handle}", is_self=is_self),
        sent_at=(START + timedelta(days=number)).isoformat(),
        text=f"The tide table number {number} is on the harbour wall.",
        reply_to=None,
        url="",
        native={},
    )


@pytest.fixture
def channel(monkeypatch):
    """A conversation of 40 messages, every second one Quinn's, read through a bot's account."""
    messages = [_message(n, "Quinn" if n % 2 else "mira") for n in range(40)]
    asked = []

    def read(ref, *, since=None, limit=None, registry=None):
        asked.append(limit)
        return messages[-limit:] if limit else list(messages)

    module = pytest.importorskip("correspond")
    monkeypatch.setattr(module, "read", read)
    return SimpleNamespace(messages=messages, asked=asked)


def _gather(files, **options):
    return penlike.gather("quinn", "correspond", ["chat:harbour"], files=files, **options)


def _days(files):
    docs = penlike.ModelStore("quinn", files=files).read_docs()
    return sorted(datetime.fromisoformat(d["date"]).timetuple().tm_yday - 1 for d in docs)


@pytest.mark.parametrize("me", ["quinn", "@quinn", "u-quinn"])
def test_the_authors_own_names_count_on_a_channel_read_by_a_bot(channel, me):
    files = {}
    penlike.new("quinn", me=[me], files=files)
    result = _gather(files)
    assert result["added"] == 20 and result["skipped"] == {"by someone else": 20}


def test_the_limit_counts_what_is_kept(channel):
    files = {}
    penlike.new("quinn", me=["quinn"], files=files)
    assert _gather(files, limit=4)["added"] == 4
    assert _days(files) == [33, 35, 37, 39]  # the most recent ones
    assert _gather(files, limit=4)["added"] == 4  # and the next ones after them
    assert _days(files) == [25, 27, 29, 31, 33, 35, 37, 39]


def test_a_window_in_the_past_is_reached(channel):
    files = {}
    penlike.new("quinn", me=["quinn"], files=files)
    result = _gather(files, limit=5, until="2020-01-12")
    assert result["added"] == 5 and _days(files) == [1, 3, 5, 7, 9][-5:]


def test_reading_ends_with_the_conversation(channel):
    files = {}
    penlike.new("quinn", me=["quinn"], files=files)
    result = _gather(files, limit=1000)
    assert result["added"] == 20 and result["read"] == 40 and channel.asked == [1000]
    channel.asked.clear()
    assert _gather(files, limit=10)["added"] == 0
    assert channel.asked == [10, 20, 40, 80]


def test_a_longer_read_that_fails_keeps_what_was_read(channel, monkeypatch):
    import correspond

    whole = correspond.read

    def limited(ref, *, limit=None, **options):
        if limit and limit > 10:
            raise RuntimeError("rate limit")
        return whole(ref, limit=limit, **options)

    monkeypatch.setattr(correspond, "read", limited)
    files = {}
    penlike.new("quinn", me=["quinn"], files=files)
    result = _gather(files, limit=10)
    assert result["added"] == 5
    assert result["warnings"] == ["chat:harbour: stopped at 10 messages (rate limit)"]
    monkeypatch.setattr(correspond, "read", lambda *a, **k: limited(*a, **{**k, "limit": 99}))
    with pytest.raises(Exception, match="rate limit"):  # nothing was read at all
        _gather(files, limit=10)


def test_messages_without_an_id_are_not_taken_for_one_another(channel):
    for message in channel.messages:
        message.id = ""
    files = {}
    penlike.new("quinn", me=["quinn"], files=files)
    assert _gather(files, limit=15)["added"] == 15


def test_the_newest_come_first_and_the_window_is_passed_on(monkeypatch):
    calls = []

    def read(ref, *, limit, since):
        calls.append((limit, since))
        return [_message(n, "quinn") for n in range(8)][-limit:]

    found = sourcers._newest_first(read, "chat:harbour", limit=3, since="2020-01-01")
    assert [m.id for m in found] == [f"m{n}" for n in (7, 6, 5, 4, 3, 2, 1, 0)]
    assert calls == [(3, "2020-01-01"), (6, "2020-01-01"), (12, "2020-01-01")]


def test_github_goes_on_to_texts_the_model_does_not_have():
    def item(number):
        return {
            "__typename": "Issue",
            "title": "Tides",
            "body": f"The tide table number {number} is on the harbour wall.",
            "createdAt": "2020-05-01T00:00:00Z",
            "url": f"https://example.org/i/{number}",
            "author": {"login": "quinn"},
            "repository": {"nameWithOwner": "example/tides", "isPrivate": False},
        }

    def run(command, **_):
        page = {"nodes": [item(n) for n in range(9)], "pageInfo": {"hasNextPage": False}}
        return SimpleNamespace(
            returncode=0, stderr="", stdout=json.dumps({"data": {"search": page}})
        )

    def source(*refs, **options):
        return sourcers.github(*refs, run=run, kinds="issue", **options)

    files = {}
    penlike.new("quinn", me=["quinn"], files=files)
    for total in (4, 8, 9):
        penlike.gather("quinn", source, ["quinn"], limit=4, files=files)
        assert len(penlike.ModelStore("quinn", files=files).read_docs()) == total
