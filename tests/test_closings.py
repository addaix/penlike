"""Greetings and closing lines: the names in them are masked, and every form is known."""

import pytest

from penlike import features
from penlike.profile import blend_profiles, build_profile, compare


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
        ("Thanks, Ada!", "Thanks, <name>!"),
        ("Thanks, Ada.", "Thanks, <name>."),
        ("Cheers, Ada,", "Cheers, <name>,"),
        ("Thanks again Ada", "Thanks again <name>"),
        ("Thanks so much Ada!", "Thanks so much <name>!"),
        ("Best Ada,", "Best <name>,"),
        ("Take care Ada,", "Take care <name>,"),
        ("Thanks Ada and Grace,", "Thanks <name>,"),
        ("Thanks Ada :)", "Thanks <name> :)"),
        ("Best, J. Orr", "Best, <name>"),
        ("Thanks, E\u0301mile", "Thanks, <name>"),
        ("Thanks, \u1ea4n", "Thanks, <name>"),
        ("Thanks, Hope", "Thanks, <name>"),
        ("Thanks -Ada", "Thanks -<name>"),
        ("Thanks --Ada", "Thanks --<name>"),
        ("Cheers,-Quinn", "Cheers,-<name>"),
        ("Thanks, Mary-Jane", "Thanks, <name>"),
        ("Thanks again-Ada", "Thanks again-<name>"),
        ("Best regards-Ada", "Best regards-<name>"),
        ("Cheers :D", "Cheers :D"),
        ("Cheers :D Ada", "Cheers :D <name>"),
        ("Hope this helps!", "Hope this helps!"),
        ("Yours Faithfully,", "Yours Faithfully,"),
        ("Best Of Luck", "Best Of Luck"),
        ("Thanks For Everything", "Thanks For Everything"),
        ("Thanks! Best", "Thanks! Best"),
        ("Cheers! Talk Soon", "Cheers! Talk Soon"),
        ("Thanks, Everyone", "Thanks, Everyone"),
        ("Thanks, All", "Thanks, All"),
        ("Thanks A Lot!", "Thanks A Lot!"),
        ("Later Today", "Later Today"),
        ("Thanks! Hope this helps", "Thanks! Hope this helps"),
        ("Cheers Ada! Hope That Helps", "Cheers <name>! Hope That Helps"),
        ("Thanks! Hope", "Thanks! <name>"),
        ("Cheers XD", "Cheers XD"),
        ("Cheers xD Ada", "Cheers xD <name>"),
        ("Cheers XDDD", "Cheers XDDD"),
        ("Thanks Ada. XD", "Thanks <name>. <name>"),
        ("Cheers, XD", "Cheers, <name>"),
        ("Cheers,  XD", "Cheers,  <name>"),
        ("Cheers, *XD*", "Cheers, *<name>*"),
        ("Cheers, (XD)", "Cheers, (<name>)"),
        ("Cheers, Ada & XD", "Cheers, <name>"),
        ("Cheers XD'Angelo", "Cheers <name>"),
        ("Thanks Ada! XD", "Thanks <name>! XD"),
        ("Thanks! Cheers XD", "Thanks! Cheers XD"),
        ("Thanks, dall'Oglio", "Thanks, <name>"),
        ("Thanks, Best-Orr", "Thanks, <name>"),
        ("Thanks, Orr-Best", "Thanks, <name>"),
        ("Thanks -XD", "Thanks -<name>"),
        ("Thanks XDA", "Thanks <name>"),
        ("Thanks, d'Arcy", "Thanks, <name>"),
        ("Thanks Jeanne d’Arcy!", "Thanks <name>!"),
        ("Thanks, dell'Orto", "Thanks, <name>"),
        ("Thanks, _Ada_", "Thanks, _<name>_"),
        ("Thanks, _Ada Orr_!", "Thanks, _<name>_!"),
        ("Thanks, Mate", "Thanks, <name>"),
        ("Thanks, mate", "Thanks, mate"),
    ],
)
def test_the_name_in_a_closing_line_is_masked(line, form):
    assert features.measure(_mail(line))["signoff"] == form
    assert features.signoff_form(form) == form


@pytest.mark.parametrize("name", ["Åse", "Émile Orr", "Żaneta", "Ольга", "Ada"])
def test_a_greeting_masks_a_name_in_any_alphabet(name):
    assert features.measure(_mail("Cheers,", f"Hi {name},"))["greeting"] == "Hi <name>,"
    alone = features.measure(_mail("Cheers,", f"{name},"))["greeting"]
    # one word of Cyrillic and a comma may be a word of the text, as before
    assert alone == ("" if name == "Ольга" else "<name>,")


def test_a_closing_to_another_reader_is_one_the_author_uses():
    profile = build_profile([features.measure(_mail("Thanks, Ada"))] * 3)
    assert profile["signoffs"] == [["Thanks, <name>", 3]]
    assert not _form_faults(_mail("Thanks, Grace"), profile)
    assert _form_faults(_mail("Yours sincerely,"), profile)


def _loud():
    return build_profile([features.measure(_mail("Thanks, Ada!"))] * 3)


def test_a_line_seen_once_is_no_form_to_keep():
    texts = [_mail("Cheers,", f"hey the tide is {'very ' * (n % 3)}w{n}") for n in range(400)]
    profile = build_profile([features.measure(t) for t in texts])
    assert len(profile["greetings"]) == 12


def test_a_blend_shows_no_name_of_an_earlier_profile():
    profile = build_profile([features.measure(_mail("Cheers,"))] * 3)
    profile["greetings"] = [["Hi Åse,", 2], ["Hi Ada,", 1]]
    blended = blend_profiles([("quinn", 1.0, profile)])
    assert blended["greetings"] == [["Hi <name>,", 3]]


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
    assert not _form_faults(_mail("Thanks, Grace!", "Hi Ada,"), _loud())
    (fault,) = _form_faults(_mail("Cheers,", "Dear Ada,"), profile)
    assert fault["usual"] == ["Thanks, <name>"] and "Ada" not in fault["message"]


@pytest.mark.parametrize("name", ["d'Arcy", "_Ada_", "_Ada Orr_", "Jeanne d’Arcy", "Mate"])
def test_a_text_without_its_signature_names_nobody(name):
    text = "The plan is ready.\n\nThe tables are in it."
    assert features.unsigned(f"{text}\n\nCheers, {name}") == f"{text}\n\nCheers,"
    assert features.unsigned(f"{text}\n\n{name}") == text
