"""Unit tests for `centralia.resolve.hyphens`: one test per path.

Every break is a real pair of consecutive lines from a SCOTUS or circuit
paper in the corpus, named in the test's docstring. The document's counts
are the counts `geometry.learn_vocabulary` gives on that paper; an empty
``Counter`` stands for a paper that prints the word neither way.
"""

from __future__ import annotations

from collections import Counter

from centralia.resolve.hyphens import compounds, decide, mend

NO_EVIDENCE: Counter[str] = Counter()


class TestCompounds:
    """`compounds`: the corpus's hyphenated words, read from the list."""

    def test_lists_a_chain_whole(self) -> None:
        """'rent-a-car' (Enterprise Rent-A-Car) is listed, not its pieces."""
        assert "rent-a-car" in compounds()
        assert "a-car" not in compounds()

    def test_skips_the_header(self) -> None:
        """The '#' lines that open the file are not compounds."""
        assert not any(word.startswith("#") for word in compounds())


class TestDecideNotABrokenWord:
    """`decide` keeps a break that is not a word broken in two."""

    def test_keeps_a_token_without_a_hyphen(self) -> None:
        """Vidal v. Elster: a page range 'Pp. 3 to 22.' ends on an en dash."""
        text = "(a) When enforcing the First"
        assert decide("3\u201322.", text, NO_EVIDENCE) == "keep"

    def test_keeps_a_break_before_a_digit(self) -> None:
        """Vidal v. Elster: 'until the mid-' / '19th century'."""
        text = "19th century—I do not take"
        assert decide("mid-", text, NO_EVIDENCE) == "keep"

    def test_keeps_a_break_after_a_number(self) -> None:
        """SEC v. Jarkesy: 'the SEC's 90-' / 'year existence'."""
        text = "year existence, the Commission"
        assert decide("90-", text, NO_EVIDENCE) == "keep"


class TestDecideDocumentWords:
    """`decide` follows the form the paper itself prints more often."""

    def test_joins_what_the_paper_prints_whole(self) -> None:
        """Vidal v. Elster: 'the First Amend-' / 'ment'; 66 'amendment'."""
        vocab = Counter({"amendment": 66})
        assert decide("Amend-", "ment.  Pp. 3\u201322.", vocab) == "join"

    def test_keeps_what_the_paper_prints_hyphenated(self) -> None:
        """Vidal v. Elster: 'This common-' / 'law'; 11 'common-law'."""
        vocab = Counter({"common-law": 11})
        text = "law understanding is reflected"
        assert decide("common-", text, vocab) == "keep"

    def test_joins_on_a_tie(self) -> None:
        """Diamond Alternative Energy v. EPA: 'pre-' / 'emption', 3 and 3."""
        vocab = Counter({"preemption": 3, "pre-emption": 3})
        text = "emption waiver that allows it"
        assert decide("pre-", text, vocab) == "join"

    def test_joins_a_chain_the_paper_prints_whole(self) -> None:
        """Starbucks v. McKinney: 'wa-' / 'tered-down'; 1 'watered-down'."""
        vocab = Counter({"watered-down": 1})
        text = "tered-down approach to equity."
        assert decide("wa-", text, vocab) == "join"

    def test_reads_a_word_through_its_footnote_mark(self) -> None:
        """United States v. Wooden (ca7): 'methampheta-' / 'mine.' + note 7."""
        vocab = Counter({"methamphetamine": 124})
        text = "mine.<footnotemark>7</footnotemark>"
        assert decide("dl-methampheta-", text, vocab) == "join"

    def test_counts_a_plain_set_once(self) -> None:
        """Vidal v. Elster: a set of words is evidence too ('amendment')."""
        text = "ment.  Pp. 3\u201322."
        assert decide("Amend-", text, {"amendment"}) == "join"


class TestDecideBreakShape:
    """`decide` reads the shape of a break the paper gives no word for."""

    def test_leaves_a_suspended_hyphen_standing(self) -> None:
        """FDA v. Wages: 'tobacco-' / 'and menthol-flavored products'."""
        text = "and menthol-flavored products."
        assert decide("tobacco-", text, NO_EVIDENCE) == "space"

    def test_keeps_a_break_after_a_chain(self) -> None:
        """Erlinger v. United States: 'such as out-of-' / 'court'."""
        text = "court affidavits or hearsay"
        assert decide("out-of-", text, NO_EVIDENCE) == "keep"

    def test_keeps_a_break_before_a_chain(self) -> None:
        """Gonzalez v. Trevino: 'requirement to on-' / 'the-spot arrests'."""
        text = "the-spot arrests.  The Court"
        assert decide("on-", text, NO_EVIDENCE) == "keep"

    def test_keeps_a_break_after_a_digit(self) -> None:
        """Gutierrez v. Saenz: 'the great 13th-' / 'century charter'."""
        text = "century charter of English"
        assert decide("13th-", text, NO_EVIDENCE) == "keep"

    def test_keeps_a_break_closed_by_a_particle(self) -> None:
        """Shoop v. Cunningham: 'when the would-' / 'be robbers arrived'."""
        text = "be robbers arrived, so Liles\u2019"
        assert decide("would-", text, NO_EVIDENCE) == "keep"

    def test_keeps_a_break_before_a_second_name(self) -> None:
        """Texas v. New Mexico: 'along the Texas-' / 'Mexico border'."""
        text = "Mexico border. The Rio Grande"
        assert decide("Texas-", text, NO_EVIDENCE) == "keep"

    def test_joins_a_name_set_in_capitals(self) -> None:
        """Corner Post v. Board of Governors: 'which ROB-' / 'ERTS, C. J.'."""
        text = "ERTS,  C. J.,  and THOMAS,"
        assert decide("ROB-", text, NO_EVIDENCE) == "join"

    def test_joins_a_name_prefix(self) -> None:
        """Preliminary print 604 U. S.: 'error”); Mc-' / 'Connell v. State'."""
        text = "Connell v. State, 485 P. 2d"
        assert decide("Mc-", text, NO_EVIDENCE) == "join"


class TestDecideCompoundsAndDefault:
    """`decide` consults the corpus's compounds, and otherwise joins."""

    def test_keeps_a_listed_compound(self) -> None:
        """FDA v. Alliance for Hippocratic Medicine: 'in a so-' / 'called'."""
        text = "called healthcare desert, where"
        assert decide("so-", text, NO_EVIDENCE) == "keep"

    def test_keeps_a_listed_compound_before_a_footnote_mark(self) -> None:
        """United States v. Crow (ca10): 'cross-' / 'examining.' + note 2."""
        text = "examining.<footnotemark>2</footnotemark>"
        assert decide("cross-", text, NO_EVIDENCE) == "keep"

    def test_joins_without_evidence(self) -> None:
        """Vidal v. Elster: 'The names clause ex-' / 'cludes from'."""
        text = "cludes from registration “not"
        assert decide("ex-", text, NO_EVIDENCE) == "join"


class TestMend:
    """`mend` joins the next line onto a head ending in a hyphen."""

    def test_leaves_a_head_without_a_hyphen(self) -> None:
        """Vidal v. Elster: a line ending on a page range is left alone."""
        head, text = "ment.  Pp. 3\u201322.", "(a) When enforcing"
        assert mend(head, text, NO_EVIDENCE) is None

    def test_leaves_an_empty_next_line(self) -> None:
        """Vidal v. Elster: 'the First Amend-' with nothing after it."""
        assert mend("not violate the First Amend-", "", NO_EVIDENCE) is None

    def test_drops_the_line_hyphen(self) -> None:
        """Vidal v. Elster: 'The names clause ex-' / 'cludes from'."""
        mended = mend("The names clause ex-", "cludes from", NO_EVIDENCE)
        assert mended == "The names clause excludes from"

    def test_keeps_the_word_hyphen(self) -> None:
        """FDA v. Alliance for Hippocratic Medicine: 'in a so-' / 'called'."""
        mended = mend("even in a so-", "called healthcare desert", NO_EVIDENCE)
        assert mended == "even in a so-called healthcare desert"

    def test_leaves_a_suspended_hyphen_to_the_caller(self) -> None:
        """FDA v. Wages: 'tobacco-' / 'and menthol-flavored products'."""
        head, text = "compared to tobacco-", "and menthol-flavored products."
        assert mend(head, text, NO_EVIDENCE) is None

    def test_places_the_seam_at_the_break(self) -> None:
        """Vidal v. Elster: a page turn inside 'ex-' / 'cludes' sits there."""
        marker = '<pagenumber value="2"/>'
        head, text = "The names clause ex-", "cludes from"
        mended = mend(head, text, NO_EVIDENCE, marker)
        assert mended == f"The names clause ex{marker}cludes from"
