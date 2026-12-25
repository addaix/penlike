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


def test_a_new_line_is_a_boundary_whatever_follows():
    assert sentences_of("It ends.\n\nand goes on\n\n- item") == [
        "It ends.",
        "and goes on",
        "- item",
    ]
