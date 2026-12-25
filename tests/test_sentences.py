"""Where one sentence ends and the next starts, in the writing of any language and habit."""

import pytest

from penlike.features import measure, sentences_of


@pytest.mark.parametrize(
    "sentences",
    [
        ["It works.", "Does it?", "Yes!", "3 of them do."],
        ["Il est parti.", "Était-il fâché ?", "À demain."],
        ["Det regner.", "Åben døren.", "Ærligt talt!", "Østenvind."],
        ["Мы закончили.", "Это хорошо?", "Да!"],
        ["Τελειώσαμε.", "Είναι καλό.", "Ναι!"],
        ["Terminamos.", "¿Está bien?", "¡Sí!", "Vale."],
        ["Er ging.", "„Warum?", "Niemand weiß es."],
        ["Sie blieb.", "»Nein, sagte er.", "Er ging."],
        ["Elle resta.", "« Écoute, dit-il.", "Oui."],
        ["סיימנו.", "זה טוב?", "כן!"],
    ],
)
def test_a_sentence_starts_with_any_letter(sentences):
    assert sentences_of(" ".join(sentences)) == sentences


@pytest.mark.parametrize(
    "sentences",
    [
        ["ok so that broke.", "it's the cache.", "can you look?", "thanks!"],
        ["We shipped it.", "nobody noticed.", "odd, really.", "I think so."],
        ["ok.", "sure."],
        ["мы закончили.", "это хорошо?", "да!"],
        ["¿vienes?", "¡claro!", "mañana voy."],
    ],
)
def test_a_writer_who_starts_in_lower_case(sentences):
    text = " ".join(sentences)
    assert sentences_of(text) == sentences
    lower = sum(s.lstrip("¿¡")[0].islower() for s in sentences) / len(sentences)
    assert measure(text)["scalars"]["lowercase_start_share"] == round(lower, 4)


@pytest.mark.parametrize(
    "sentences",
    [
        ["We use tools, e.g. this one."],
        ["Bring pens, paper etc. and a map."],
        ["It cost approx. five pounds incl. tax."],
        ["Well... maybe.", "Hm… perhaps."],
        ["He asked why? and left.", "She stayed."],
        ["Vi mødes den 3. marts kl. ti."],
        ["kom kl. ti.", "se bl.a. nr. fem.", "vi ses den 3. marts."],
    ],
)
def test_a_lower_case_letter_after_a_mark_inside_a_sentence(sentences):
    assert sentences_of(" ".join(sentences)) == sentences


@pytest.mark.parametrize(
    "text, count",
    [
        ('"Where are you going?" she asked.\n\n"Home!" he said.\n\n"Why?" asked Bo.', 3),
        ("- Acme Inc. is late with the parts\n- Bolt Ltd. is fine\n- Ada writes to both", 3),
        ("I called Acme Inc. about it. I wrote to Bolt Ltd. too. I think they know.", 3),
        ("I asked why? and left.", 1),
        ("I wrote to Bolt Ltd. too.\n\nIch war im jan. dort.", 2),
        ("Hi Ada,\n\nI'm free on Tue. or Wed. after lunch. Does that suit you?", 3),
        ("It is at Bolt? or not. It may be? or so. It was.", 3),
        ("# Why? and how\n\nThe rest follows. It is short.", 3),
        ("Die Fa. ist zu.\n\nMi depto. es chico.\n\nMon tél. est cassé.", 3),
    ],
)
def test_a_text_with_its_capitals_is_split_at_capitals(text, count):
    assert len(sentences_of(text)) == count
    assert measure(text)["scalars"]["lowercase_start_share"] == 0.0


@pytest.mark.parametrize(
    "sentences",
    [
        ['he asked "why?" and then left.', "fine by me."],
        ["he asked “why?” and then left.", "fine by me."],
        ["we tried (twice!) and gave up.", "no luck."],
        ["it was slow... really slow.", "so we stopped."],
        ["it was slow… really slow.", "so we stopped."],
        ["she knows, and so do i.", "we left."],
        ["you mean the co?", "yes."],
        ["we took plan b. as he said.", "it went fine."],
        ["it starts on the 10. marts or so.", "no.", "ok?"],
    ],
)
def test_what_goes_on_after_a_mark_in_lower_case_writing(sentences):
    assert sentences_of(" ".join(sentences)) == sentences


def test_the_habit_shows_past_a_greeting_and_a_signature():
    text = (
        "Hi Mira,\n\nok so I looked at the log. it's the cache, I think. can you restart it?\n"
        "\nI'll check again tonight. don't worry about the rest.\n\nCheers,\nQuinn"
    )
    assert sentences_of(text) == [
        "Hi Mira,",
        "ok so I looked at the log.",
        "it's the cache, I think.",
        "can you restart it?",
        "I'll check again tonight.",
        "don't worry about the rest.",
        "Cheers, Quinn",
    ]


@pytest.mark.parametrize("quoted", ['"Nein."', "“Nein.”", "«Nein.»", "»Nein.«", "(Nein.)"])
def test_a_sentence_after_a_closed_quote(quoted):
    assert len(sentences_of(f"Er kam. {quoted} Sie blieb.")) == 3


def test_titles_and_names_on_their_lines_say_nothing_of_the_habit():
    text = "Notes\n\nMonday\n\nBo Holm\n\nAda Lund\n\nwe met. it went fine."
    assert sentences_of(text)[-2:] == ["we met.", "it went fine."]


@pytest.mark.parametrize(
    "text",
    [
        "Hej Bo,\n\nkan du evt. sende den inkl. moms? Det haster.\n\nHilsen\nAda",
        "Hallo Bo,\n\nanbei die Liste inkl. der Kosten. Melde dich.\n\nGruß\nAda",
    ],
)
def test_the_line_after_a_greeting_says_nothing_of_the_habit(text):
    assert len(sentences_of(text)) == 4


def test_as_many_capitals_as_lower_case_starts_is_no_habit():
    assert len(sentences_of("We left. it rained. Nobody came. it was fine.")) == 2


def test_the_marks_that_open_a_sentence_are_not_its_first_letter():
    assert measure("«Да!» «Нет.»")["scalars"]["lowercase_start_share"] == 0.0
    assert measure("“ok.” ¿vienes? «sí»")["scalars"]["lowercase_start_share"] == 1.0


def test_a_new_line_is_a_boundary_whatever_follows():
    assert sentences_of("It ends.\n\nand goes on\n\n- item") == [
        "It ends.",
        "and goes on",
        "- item",
    ]
