"""What a source gives a model: the author's own texts, and as many as were asked for."""

import json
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
    assert [d["text"] for d in sourcers.claude_sessions(path)] == typed
    assert len(list(sourcers.claude_sessions(path, drop_briefs=False))) == 4
    assert len(list(sourcers.claude_sessions(path, brief_markers=()))) == 3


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
