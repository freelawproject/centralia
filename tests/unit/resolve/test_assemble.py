"""Unit tests for `centralia.resolve.assemble._join`.

The lines stand in for the PDF's: `line_markup` is patched to return each
line's markup as `footnotes.line_markup` rebuilds it, so the join is tested
on the markup a real paper gives it.
"""

from __future__ import annotations

from collections import Counter
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from centralia.resolve import assemble

if TYPE_CHECKING:
    from collections.abc import Callable

    MarkupLines = Callable[..., list[SimpleNamespace]]


@pytest.fixture
def markup_lines(monkeypatch: pytest.MonkeyPatch) -> MarkupLines:
    """Build stand-in lines whose markup is given.

    Args:
        monkeypatch: Patches `assemble.line_markup` to read the stand-ins.

    Returns:
        A function from markup strings (all on one page) to lines.
    """
    monkeypatch.setattr(assemble, "line_markup", lambda line: line.markup)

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
