"""_joined_byline unit tests: hand-built lines, no corpus.

Each case copies a record's printed lines, so a failure names the byline it
stands for without needing the PDF. The regression cases are the wrapped
SCOTUS bylines fixed in PR #74; the run-in case guards the lower-case
runover rule from taking body text.
"""

from __future__ import annotations

import pytest

from centralia.courts import get_profile
from centralia.pdfio.model import Line
from centralia.resolve.assemble import _joined_byline
from centralia.resolve.bylines import BylineParser, normalize_opinion_type


def _lines(*texts: str) -> list[Line]:
    """One line per printed row, stacked down a 13pt lead."""
    lines = []
    for row, text in enumerate(texts):
        top = 100.0 + 13 * row
        chars = [{"text": ch, "size": 11.0, "fontname": "CenturySchoolbook",
                  "x0": 156.0 + 5 * k, "x1": 161.0 + 5 * k,
                  "top": top, "bottom": top + 11}
                 for k, ch in enumerate(text)]
        lines.append(Line(id=row, page=1, x0=156.0, x1=156.0 + 5 * len(text),
                          top=top, bottom=top + 11, chars=chars))
    return lines


def _join(court: str, *texts: str):
    """Run the joiner from the first line, with the court's own grammar."""
    return _joined_byline(_lines(*texts), 0,
                          parser=BylineParser(get_profile(court).byline),
                          byline_text=lambda line: line.plain.strip())


def test_one_closed_line_is_the_whole_byline():
    byline, text, count = _join(
        "scotus",
        "JUSTICE THOMAS delivered the opinion of the Court.",
        "The National Labor Relations Board can bring in-house")
    assert (byline.name, byline.kind, count) == ("THOMAS", None, 1)
    assert text == "JUSTICE THOMAS delivered the opinion of the Court."


def test_body_line_is_no_byline():
    assert _join(
        "scotus",
        "Title I of the Americans with Disabilities Act bars em-",
        "ployers from “discriminat[ing] against a qualified individ-",
    ) == (None, None, 0)


def test_line_break_hyphen_closes_up():
    _, text, count = _join(
        "scotus",
        "JUSTICE ALITO, with whom JUSTICE GORSUCH joins, dis-",
        "senting.",
        "Based on a flawed understanding of the framework")
    assert count == 2
    assert text == "JUSTICE ALITO, with whom JUSTICE GORSUCH joins, dissenting."


# (printed byline lines, joined byline, opinion type). The body's first line
# follows each byline, and must not be taken.
WRAPPED = {
    "stanley-gorsuch-five-lines": (
        ["JUSTICE GORSUCH announced the judgment of the Court",
         "and delivered the opinion of the Court with respect to Parts",
         "I and II, and an opinion with respect to Part III, in which",
         "JUSTICE ALITO,  JUSTICE SOTOMAYOR,  and JUSTICE KAGAN",
         "join."],
        ("JUSTICE GORSUCH announced the judgment of the Court and delivered"
         " the opinion of the Court with respect to Parts I and II, and an"
         " opinion with respect to Part III, in which JUSTICE ALITO,  JUSTICE"
         " SOTOMAYOR,  and JUSTICE KAGAN join."),
        "majority"),
    "stanley-sotomayor-lowercase-runover": (
        ["JUSTICE SOTOMAYOR, concurring in part and dissenting",
         "in part."],
        "JUSTICE SOTOMAYOR, concurring in part and dissenting in part.",
        "concurring-in-part-and-dissenting-in-part"),
    "starbucks-jackson-long-kind-clause": (
        ["JUSTICE JACKSON, concurring in part, concurring in the",
         "judgment, and dissenting in part."],
        ("JUSTICE JACKSON, concurring in part, concurring in the judgment,"
         " and dissenting in part."),
        "concurring-in-part-and-dissenting-in-part"),
    "allen-roberts-footnote-mark": (
        ["CHIEF JUSTICE ROBERTS delivered the opinion of the",
         "Court, except as to Part III–B–1.*"],
        ("CHIEF JUSTICE ROBERTS delivered the opinion of the Court, except"
         " as to Part III–B–1.*"),
        "majority"),
}


@pytest.mark.parametrize(("printed", "expected", "opinion_type"),
                         WRAPPED.values(), ids=WRAPPED.keys())
def test_wrapped_byline_is_read_whole(printed, expected, opinion_type):
    byline, text, count = _join(
        "scotus", *printed, "the first line of the body, in lower case")
    assert text == expected
    assert count == len(printed)
    assert normalize_opinion_type(byline.kind) == opinion_type


def test_run_in_byline_takes_no_body_line():
    """The body runs on in the byline's row, so its lower-case next line is
    body, not runover (mass/commonwealth_v._psikarakis, Wendlandt)."""
    byline, text, count = _join(
        "mass",
        "WENDLANDT, J. (dissenting).  Because neither stare decisis",
        "nor our canons of construction require the court's novel")
    assert count == 1
    assert text[:byline.end] == "WENDLANDT, J. (dissenting)."
