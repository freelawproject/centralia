"""Unit tests for `centralia.resolve.assembly`."""

from __future__ import annotations

from collections import Counter

from centralia import model
from centralia.resolve.assembly.emphasis import fold_broken_emphasis
from centralia.resolve.assembly.flush_merge import flush_merge


class TestFoldBrokenEmphasis:
    """`fold_broken_emphasis` rejoins an emphasized word broken in two."""

    def test_folds_a_word_broken_at_a_page_turn(self) -> None:
        """Curry v. Warden (ca11): '<em>v. Da-</em>' / '<em>vis</em>'."""
        previous = "See <em>United States v. Da-</em>"
        folded = fold_broken_emphasis(previous, "<em>vis</em>")
        assert folded == ("See <em>United States v. Da-", "vis</em>")

    def test_leaves_runs_that_do_not_continue(self) -> None:
        """A hyphen closing an italic run before a roman word stays put."""
        previous = "the <em>pre-</em>"
        folded = fold_broken_emphasis(previous, "and post-trial")
        assert folded == (previous, "and post-trial")


def merge(*blocks: model.Paragraph | model.Blockquote) -> list:
    """Merge blocks by their words alone.

    Args:
        *blocks: A writing's blocks, in reading order.

    Returns:
        The merged blocks.
    """
    return flush_merge(list(blocks), Counter(), lines_by_id={})


def paragraph(page: int, text: str) -> model.Paragraph:
    """Build a paragraph whose one line has its page's number as id.

    Args:
        page: The page it is on.
        text: Its markup.

    Returns:
        The paragraph.
    """
    return model.Paragraph(text=text, prov=model.Prov(page, (page,)))


def blockquote(page: int, text: str) -> model.Blockquote:
    """Build a quotation whose one line has its page's number as id.

    Args:
        page: The page it is on.
        text: Its markup.

    Returns:
        The quotation.
    """
    return model.Blockquote(text=text, prov=model.Prov(page, (page,)))


class TestFlushMerge:
    """`flush_merge` rejoins a sentence that a page turn split in two."""

    def test_marks_the_page_turn_inside_the_sentence(self) -> None:
        """The paragraph keeps its first page and the lines of both."""
        merged = merge(
            paragraph(1, "The court held that the"),
            paragraph(2, "statute applies."),
        )
        assert merged == [
            model.Paragraph(
                text='The court held that the <pagenumber value="2"/> '
                "statute applies.",
                prov=model.Prov(1, (1, 2)),
            ),
        ]

    def test_mends_a_word_broken_at_the_page_turn(self) -> None:
        """'ac-' / 'tivity': the hyphen goes and the marker stays."""
        merged = merge(
            paragraph(1, "the ac-"),
            paragraph(2, "tivity was lawful."),
        )
        assert [block.text for block in merged] == [
            'the ac<pagenumber value="2"/>tivity was lawful.',
        ]

    def test_mends_an_emphasized_word(self) -> None:
        """Curry v. Warden (ca11): '<em>v. Da-</em>' / '<em>vis</em>'."""
        merged = merge(
            paragraph(1, "<em>v. Da-</em>"),
            paragraph(2, "<em>vis</em>, 130 F."),
        )
        assert [block.text for block in merged] == [
            '<em>v. Da<pagenumber value="2"/>vis</em>, 130 F.',
        ]

    def test_marks_each_page_turn_once(self) -> None:
        """Kaczmar (fla): a page's later blocks repeat no marker."""
        merged = merge(
            paragraph(87, "the jury found"),
            paragraph(88, "the aggravating"),
            paragraph(88, "factors proven."),
        )
        assert [block.text for block in merged] == [
            (
                'the jury found <pagenumber value="88"/> the aggravating '
                "factors proven."
            ),
        ]

    def test_reads_an_indented_second_half_as_text(self) -> None:
        """A quotation never opens inside the paragraph's sentence."""
        merged = merge(
            paragraph(1, "The court held that the"),
            blockquote(2, "statute applies."),
        )
        assert [type(block) for block in merged] == [model.Paragraph]

    def test_keeps_a_finished_sentence_apart(self) -> None:
        """A closing mark ends the paragraph, whatever opens the next."""
        blocks = [
            paragraph(1, "It is affirmed."),
            paragraph(2, "and costs are taxed."),
        ]
        assert merge(*blocks) == blocks

    def test_keeps_a_capital_apart_without_the_page_setting(self) -> None:
        """Words alone cannot tell a runover that opens on a capital."""
        blocks = [
            paragraph(1, "See Kirtsaeng v. Smith, 568"),
            paragraph(2, "U. S. 519, 530 (2013)."),
        ]
        assert merge(*blocks) == blocks
