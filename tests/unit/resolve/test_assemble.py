"""Unit tests for `centralia.resolve.assemble`.

The lines stand in for the PDF's. For `_join`, `line_markup` is patched to
return each line's markup as `footnotes.line_markup` rebuilds it, so the
join is tested on the markup a real paper gives it. For `_joined_byline`,
each line carries only its text, read with its court's own byline grammar.
"""

from __future__ import annotations

from collections import Counter
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from centralia.courts import get_profile
from centralia.resolve import assemble
from centralia.resolve.bylines import BylineParser, normalize_opinion_type

if TYPE_CHECKING:
    from collections.abc import Callable

    from centralia.resolve.bylines import Byline

    MarkupLines = Callable[..., list[SimpleNamespace]]


@pytest.fixture
def markup_lines(monkeypatch: pytest.MonkeyPatch) -> MarkupLines:
    """Build stand-in lines whose markup is given.

    Args:
        monkeypatch: Patches `assemble.line_markup` to read the stand-ins.

    Returns:
        A function from markup strings (all on one page) to lines.
    """
    monkeypatch.setattr(
        "centralia.resolve.assemble.line_markup",
        lambda line: line.markup,
    )

    def build(*markups: str) -> list[SimpleNamespace]:
        """Build one stand-in line per markup string.

        Args:
            *markups: Each line's markup, top to bottom.

        Returns:
            The lines, all on page 1.
        """
        return [SimpleNamespace(markup=text, page=1) for text in markups]

    return build


class TestJoinFootnoteMarks:
    """`_join` reads a broken word through the footnote mark after it."""

    def test_keeps_a_compound_and_its_mark(
        self,
        markup_lines: MarkupLines,
    ) -> None:
        """United States v. Crow (ca10): 'cross-' / 'examining.' + note 2."""
        lines = markup_lines(
            "the government's cross-",
            "examining.<footnotemark>2</footnotemark> The court",
        )
        joined = assemble._join(lines, Counter())
        assert joined == (
            "the government's cross-examining."
            "<footnotemark>2</footnotemark> The court"
        )

    def test_joins_a_broken_word_and_keeps_its_mark(
        self,
        markup_lines: MarkupLines,
    ) -> None:
        """United States v. Wooden (ca7): 'methampheta-' / 'mine.' + note 7."""
        lines = markup_lines(
            "of dl-methampheta-",
            "mine.<footnotemark>7</footnotemark> He",
        )
        joined = assemble._join(lines, Counter({"methamphetamine": 124}))
        assert joined == (
            "of dl-methamphetamine.<footnotemark>7</footnotemark> He"
        )


class TestFoldBrokenEmphasis:
    """`_fold_broken_emphasis` rejoins an emphasized word broken in two."""

    def test_folds_a_word_broken_at_a_page_turn(self) -> None:
        """Curry v. Warden (ca11): '<em>v. Da-</em>' / '<em>vis</em>'."""
        previous = "See <em>United States v. Da-</em>"
        folded = assemble._fold_broken_emphasis(previous, "<em>vis</em>")
        assert folded == ("See <em>United States v. Da-", "vis</em>")

    def test_leaves_runs_that_do_not_continue(self) -> None:
        """A hyphen closing an italic run before a roman word stays put."""
        previous = "the <em>pre-</em>"
        folded = assemble._fold_broken_emphasis(previous, "and post-trial")
        assert folded == (previous, "and post-trial")


def join_byline(
    court: str,
    *texts: str,
) -> tuple[Byline | None, str | None, int]:
    """Read the byline that opens the first of these lines.

    Args:
        court: The court whose byline grammar reads the lines.
        *texts: Each line's text, top to bottom.

    Returns:
        The joiner's ``(byline, source_text, lines_consumed)``.
    """
    lines = [SimpleNamespace(plain=text) for text in texts]
    return assemble._joined_byline(
        lines,
        0,
        parser=BylineParser(get_profile(court).byline),
        byline_text=lambda line: line.plain,
    )


class TestJoinedByline:
    """`_joined_byline` reads a byline and stops where the body starts."""

    def test_reads_one_closed_line(self) -> None:
        """Starbucks v. McKinney (scotus): Thomas's one-line byline."""
        _, text, count = join_byline(
            "scotus",
            "JUSTICE THOMAS delivered the opinion of the Court.",
            "The National Labor Relations Board can bring in-house",
        )
        assert (text, count) == (
            "JUSTICE THOMAS delivered the opinion of the Court.",
            1,
        )

    def test_finds_no_byline_in_the_body(self) -> None:
        """A body line opens no byline."""
        joined = join_byline(
            "scotus",
            "Title I of the Americans with Disabilities Act bars em-",
            "ployers from discriminating against a qualified individ-",
        )
        assert joined == (None, None, 0)

    def test_closes_up_a_line_break_hyphen(self) -> None:
        """Allen v. Milligan (scotus): 'dis-' / 'senting.'."""
        _, text, count = join_byline(
            "scotus",
            "JUSTICE ALITO, with whom JUSTICE GORSUCH joins, dis-",
            "senting.",
            "Based on a flawed understanding of the framework",
        )
        assert (text, count) == (
            "JUSTICE ALITO, with whom JUSTICE GORSUCH joins, dissenting.",
            2,
        )


class TestWrappedBylines:
    """Wrapped SCOTUS bylines are read whole, and run-in ones are not."""

    def test_takes_a_fifth_line(self) -> None:
        """Stanley v. City of Sanford (scotus): Gorsuch's ends on 'join.'."""
        _, text, count = join_byline(
            "scotus",
            "JUSTICE GORSUCH announced the judgment of the Court",
            "and delivered the opinion of the Court with respect to Parts",
            "I and II, and an opinion with respect to Part III, in which",
            "JUSTICE ALITO, JUSTICE SOTOMAYOR, and JUSTICE KAGAN",
            "join.",
            "Title I of the Americans with Disabilities Act bars em-",
        )
        assert (text, count) == (
            (
                "JUSTICE GORSUCH announced the judgment of the Court and"
                " delivered the opinion of the Court with respect to Parts I"
                " and II, and an opinion with respect to Part III, in which"
                " JUSTICE ALITO, JUSTICE SOTOMAYOR, and JUSTICE KAGAN join."
            ),
            5,
        )

    def test_takes_a_lower_case_runover(self) -> None:
        """Stanley v. City of Sanford (scotus): 'dissenting' / 'in part.'."""
        byline, _, count = join_byline(
            "scotus",
            "JUSTICE SOTOMAYOR, concurring in part and dissenting",
            "in part.",
            "I join Parts III and IV, except footnote 12, of the dissent",
        )
        assert (byline.kind, count) == (
            "concurring in part and dissenting in part",
            2,
        )

    def test_reads_a_long_kind_clause(self) -> None:
        """Starbucks v. McKinney (scotus): Jackson's 72-character clause."""
        byline, _, count = join_byline(
            "scotus",
            "JUSTICE JACKSON, concurring in part, concurring in the",
            "judgment, and dissenting in part.",
            "When Congress entrusts to an equity court the enforce-",
        )
        assert (normalize_opinion_type(byline.kind), count) == (
            "concurring-in-part-and-dissenting-in-part",
            2,
        )

    def test_ends_at_a_marked_period(self) -> None:
        """Allen v. Milligan (scotus): Roberts's ends on 'III-B-1.*'."""
        _, text, count = join_byline(
            "scotus",
            "CHIEF JUSTICE ROBERTS delivered the opinion of the",
            "Court, except as to Part III-B-1.*",
            "In January 2022, a three-judge District Court sitting in",
        )
        assert (text, count) == (
            (
                "CHIEF JUSTICE ROBERTS delivered the opinion of the Court,"
                " except as to Part III-B-1.*"
            ),
            2,
        )

    def test_leaves_a_run_in_body_alone(self) -> None:
        """Commonwealth v. Psikarakis (mass): body on Wendlandt's line."""
        byline, text, count = join_byline(
            "mass",
            "WENDLANDT, J. (dissenting).  Because neither stare decisis",
            "nor our canons of construction require the court's novel",
        )
        assert (text[: byline.end], count) == (
            "WENDLANDT, J. (dissenting).",
            1,
        )
