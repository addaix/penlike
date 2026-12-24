"""Greetings and closing lines: the names in them are masked, and every form is known."""

import pytest

from penlike import features
from penlike.profile import build_profile, compare


def _mail(closing, greeting="Hi Ada,"):
    return f"{greeting}\n\nThe harbour plan is ready and the tide tables are in it.\n\n{closing}\nQuinn"


def _form_faults(draft, profile):
    found = compare(features.measure(draft), profile)["discrepancies"]
    return [d for d in found if d["kind"] == "form"]


@pytest.mark.parametrize(
    ("line", "form"),
    [
        ("Thanks, Ada", "Thanks, <name>"),
        ("Thanks Ada!", "Thanks <name>!"),
        ("Thank you Åse,", "Thank you <name>,"),
        ("Cheers Émile Orr,", "Cheers <name>,"),
        ("Best, Ørjan", "Best, <name>"),
        ("Many Thanks,", "Many Thanks,"),
        ("Thanks Again,", "Thanks Again,"),
        ("All the Best,", "All the Best,"),
        ("Best Regards,", "Best Regards,"),
        ("Kind Regards", "Kind Regards"),
        ("Best Wishes", "Best Wishes"),
        ("Yours Sincerely,", "Yours Sincerely,"),
        ("Thank You", "Thank You"),
        ("thanks in advance!", "thanks in advance!"),
    ],
)
def test_the_name_in_a_closing_line_is_masked(line, form):
    assert features.measure(_mail(line))["signoff"] == form
    assert features.signoff_form(form) == form


@pytest.mark.parametrize("name", ["Åse", "Émile Orr", "Żaneta", "Ольга", "Ada"])
def test_a_greeting_masks_a_name_in_any_alphabet(name):
    assert features.measure(_mail("Cheers,", f"Hi {name},"))["greeting"] == "Hi <name>,"
    assert features.measure(_mail("Cheers,", f"{name},"))["greeting"] == "<name>,"


def test_a_closing_to_another_reader_is_one_the_author_uses():
    profile = build_profile([features.measure(_mail("Thanks, Ada"))] * 3)
    assert profile["signoffs"] == [["Thanks, <name>", 3]]
    assert not _form_faults(_mail("Thanks, Grace"), profile)
    assert _form_faults(_mail("Yours sincerely,"), profile)


def test_a_form_past_the_twelfth_is_still_known():
    greetings = [f"Hi{'!' * n} Ada," for n in range(15)]
    texts = [_mail("Cheers" + "!" * n, g) for n, g in enumerate(greetings) for _ in range(20 - n)]
    profile = build_profile([features.measure(t) for t in texts])
    assert len(profile["greetings"]) == len(profile["signoffs"]) == 15
    assert not _form_faults(_mail("Cheers" + "!" * 14, greetings[-1]), profile)


def test_a_profile_that_holds_names_from_before_is_still_compared():
    profile = build_profile([features.measure(_mail("Cheers,"))] * 3)
    profile["signoffs"], profile["greetings"] = [["Thanks, Ada", 2]], [["Dear Åse,", 2]]
    assert not _form_faults(_mail("Thanks, Grace", "Dear Ada,"), profile)
    (fault,) = _form_faults(_mail("Cheers,", "Dear Ada,"), profile)
    assert fault["usual"] == ["Thanks, <name>"] and "Ada" not in fault["message"]
