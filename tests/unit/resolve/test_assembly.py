"""Unit tests for `centralia.resolve.assembly`."""

from __future__ import annotations

from centralia.resolve.assembly.emphasis import fold_broken_emphasis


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
