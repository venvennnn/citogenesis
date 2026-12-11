"""Citation and sentence tests. The wikitext here is a fixture, not a Wikipedia claim."""

from cito.wikitext import claim_sentence, phrase_in_wikitext, sentence_is_sourced

PAGE = """
Coatis are mammals in the raccoon family.
They are also known as the Brazilian aardvark<ref name="press" />.
A later sentence stands alone.

<ref name="press">{{cite news |url=https://example.com/coati |title=Wild coatis
|newspaper=The Daily Telegraph |date=21 June 2010}}</ref>
"""


def test_phrase_matches_raw_and_markup() -> None:
    assert phrase_in_wikitext("the Brazilian  aardvark", "brazilian aardvark")
    assert phrase_in_wikitext("also known as the [[Brazilian aardvark]]", "Brazilian aardvark")
    assert not phrase_in_wikitext("only a coati", "Brazilian aardvark")


def test_named_ref_resolves_and_extracts_fields() -> None:
    found = claim_sentence(PAGE, "Brazilian aardvark")
    assert found is not None
    assert found.sourced is True
    assert found.citations[0].url == "https://example.com/coati"
    assert found.citations[0].outlet == "The Daily Telegraph"
    assert found.citations[0].date == "21 June 2010"
    assert sentence_is_sourced(PAGE, "Brazilian aardvark")


def test_unsourced_sentence() -> None:
    text = "They are also known as the Brazilian aardvark. A citation comes later."
    found = claim_sentence(text, "Brazilian aardvark")
    assert found is not None
    assert found.sourced is False
    assert found.citations == []
    assert found.sentence.startswith("They are also known")


def test_ref_after_the_previous_sentence_does_not_source_the_claim() -> None:
    text = (
        "The closest relatives are the olingos."
        "<ref>{{cite journal |doi=10.1000/example |title=Phylogeny}}</ref>\n\n"
        "They are also known as the Brazilian aardvark.\n\n"
        "A tail follows."
    )
    found = claim_sentence(text, "Brazilian aardvark")
    assert found is not None
    assert found.sourced is False
    assert found.citations == []
    other = claim_sentence(text, "olingos")
    assert other is not None
    assert other.sourced is True
    assert other.citations[0].doi == "10.1000/example"


def test_ref_immediately_after_the_claim_belongs_to_it() -> None:
    text = (
        "They are also known as the Brazilian aardvark."
        "<ref>{{cite news |url=https://example.com/a |title=A |date=21 June 2010}}</ref> Next."
    )
    found = claim_sentence(text, "Brazilian aardvark")
    assert found is not None
    assert found.sourced is True
    assert found.citations[0].url == "https://example.com/a"


def test_citation_needed_is_not_a_source() -> None:
    text = 'Once, he slapped the monarch on the bum.{{Citation needed}} Later.'
    found = claim_sentence(text, "slapped the monarch on the bum")
    assert found is not None
    assert found.sourced is False
    assert found.citations == []


def test_template_is_not_a_sentence_boundary() -> None:
    text = "Before. The value is {{convert|1.5|m}} and then the Brazilian aardvark appears. After."
    found = claim_sentence(text, "Brazilian aardvark")
    assert found is not None
    assert "Brazilian aardvark" in found.sentence
    assert found.before == "Before."
    assert found.after == "After."
