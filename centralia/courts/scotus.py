"""Supreme Court of the United States — profile and its own decisions.

Everything unique to scotus lives here. This file registers scotus's declared
FACTS and answers the named decision points where the Court's typesetting is
the truth. It imports core; it never imports another court file, and no other
court file imports it — so nothing here can affect, or be affected by, any
other court.

What makes scotus its own case: the Court NAMES the section in the running
head of every page ('Syllabus', 'Opinion of the Court', a Justice's name for
each separate writing). Section extent is therefore READ off the page, not
inferred from prose — and the cover repeats the caption apparatus that the
opinion prints again at its own head, so the cover's copy is superfluous.
"""

from __future__ import annotations

import re
from itertools import pairwise
from typing import TYPE_CHECKING

from .. import model as m
from ..audit import strip_tags, unescape_xml
from ..pdfio.rules import TYPED_SEP_ADMIT_GLYPHS, is_typed_rule
from ..profile import CourtProfile
from ..resolve.bylines import BylineGrammar
from ..resolve.evidence import NOTHING, Evidence, decider, provider
from ..resolve.footnotes import line_markup
from ..resolve.furniture import head_band_rows
from ..resolve.headmatter import (_hm_line, _is_banner_row, _is_origin_row,
                                  looks_like_docket)
from ..resolve.hyphens import decide
from . import register

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator

    from ..pdfio.model import Line, PageModel
    from ..resolve.footnotes import FootnoteZones
    from ..resolve.hyphens import Break

register(CourtProfile(
    "scotus", "Supreme Court of the United States",
    byline=BylineGrammar(style="reversed",
                         rev_titles=("JUSTICE", "CHIEF JUSTICE")),
    # The Reporter's syllabus is part of the official report.
    front_matter=("syllabus",),
    # Body 156.2, paragraph indent 167.2, block quotation 178.3 — and in the
    # syllabus, runovers 165.2 against a 174.2 indent. Quotations are set at
    # BODY size on the BODY lead, so nothing but the indent separates a
    # quotation from prose; 2x this is the fence that keeps one out of the
    # other.
    para_indent_min=8.0,
    # 'KALEY CHILES, PETITIONER v. PATTY SALAZAR, IN' / 'HER OFFICIAL
    # CAPACITY AS EXECUTIVE DIRECTOR' / 'OF THE COLORADO DEPARTMENT OF' /
    # 'REGULATORY AGENCIES, ET AL.' is ONE party statement set over four
    # lines; rendered row by row it comes out ragged, and read row by row it
    # yields no parties and half a lower court.
    caption_wraps=True,
    indented_paragraphs=True,
    signatures=False,
))


def _norm(text: str) -> str:
    return " ".join(text.split())


# --------------------------------------------------------------------------
# source.paper — the slip opinion, or the U.S. Reports preliminary print
# --------------------------------------------------------------------------
# The Reporter publishes every decision twice. Everything in THIS file reads
# the slip; the preliminary print shares almost none of its layout (one
# mixed-case caption instead of a caps cover per writing, a syllabus that
# shares its last page, counsel, title-case bylines, a cover page and a
# Reporter's Note) and reads as its own paper, `courts/scotus_prelim.py`.
# The print names itself on page 1: its first row is 'PRELIMINARY PRINT',
# over 'OFFICIAL REPORTS' / 'OF' / 'THE SUPREME COURT'.
_PRELIM_PAPER = "scotus.prelim"


@decider("source.paper", court="scotus")
def source_paper_scotus(model=None, **_):
    if model is None or not model.pages:
        return NOTHING
    rows = [_norm(l.plain) for l in sorted(
        (l for l in model.pages[0].lines if l.plain.strip()),
        key=lambda l: (l.top, l.x0))]
    if (rows and rows[0].upper() == "PRELIMINARY PRINT"
            and any(r.upper().startswith("OFFICIAL REPORTS")
                    for r in rows[:8])):
        return _PRELIM_PAPER
    return NOTHING


# --------------------------------------------------------------------------
# syllabus.pages — the running head names the section
# --------------------------------------------------------------------------

@decider("syllabus.pages", court="scotus")
def syllabus_pages(model, geom, **_):
    """Pages whose head band reads 'Syllabus'.

    Every page carries two head rows at fixed tops: the folio row (case name
    or 'Cite as: …' plus the page number) and, below it, the SECTION NAME.
    The syllabus is exactly the run of pages whose section name is
    'Syllabus'; it ends at the first page naming a writing ('Opinion of the
    Court'), which is where the opinion prints its own headmatter.

    The head band is taken from core's positional measurement, not a fixed
    coordinate: `head_band_rows` learns the tops where sub-body heads repeat.
    The cover's centered 'Syllabus' TITLE sits below that band and is not a
    membership signal — it marks where the syllabus content begins, and the
    rows above it are the cover's apparatus (see `syllabus_trim`).
    """
    body = geom.body_size if geom else 11.0
    rows = head_band_rows(model, body)
    if not rows:
        # A one-page order prints no repeated head — core decides.
        return NOTHING
    return _syllabus_page_numbers(model, geom, rows) or NOTHING


# --------------------------------------------------------------------------
# syllabus.trim — the cover's caption is printed twice
# --------------------------------------------------------------------------

def _seg_text(seg) -> str:
    return _norm(" ".join(line.plain for line in seg.lines))


@decider("syllabus.trim", court="scotus")
def syllabus_trim(segs, syl_pages, **_):
    """The cover's caption block — dropped, because the opinion reprints it.

    Under the banner the cover sets the 'Syllabus' title, the case name, the
    court appealed from and the docket-and-dates row; then the syllabus prose
    begins. The first page of each WRITING prints that same caption again,
    and prints it fuller: party status ('AHMAD ABOUAMMO, PETITIONER'), the
    docket fenced in its own rules, the decision date. Rendering both states
    the caption twice.

    The block is taken as a RUN — every row from the banner down to the
    docket-and-dates row — rather than row by row, because the rows wrap
    ('CERTIORARI TO THE UNITED STATES COURT OF APPEALS FOR' / 'THE NINTH
    CIRCUIT') and a per-row test drops one half and keeps the other. Core
    still mines the run for criteria: the argued date is printed only here.

    The docket is found by LINE, not by segment. The segmenter may set the
    docket row in one segment with the rows above it — the origin's
    runover ('THE SEVENTH CIRCUIT' / 'No. 21–309. Argued …') or an
    original case's posture ('ON EXCEPTIONS TO REPORT OF SPECIAL MASTER' /
    'No. 143, Orig. Argued …') — and the joined text no longer OPENS on
    'No.', so the cover read as having no docket and stayed in the
    syllabus (#60). The docket row must close its segment: a segment that
    runs on past it into prose is not the cover's, and is left alone.
    """
    if not syl_pages:
        return NOTHING
    cover = min(syl_pages)
    rows = [seg for seg in segs if seg.page == cover]
    banner = next((seg for seg in rows if _is_banner_row(_seg_text(seg))),
                  None)
    if banner is None:
        return NOTHING
    top = min(line.top for line in banner.lines)

    def _closes_on_docket(seg) -> bool:
        lines = [line for line in seg.lines if line.plain.strip()]
        return bool(lines) and bool(looks_like_docket(_norm(lines[-1].plain)))

    docket = next((seg for seg in rows
                   if min(line.top for line in seg.lines) > top
                   and (looks_like_docket(_seg_text(seg))
                        or _closes_on_docket(seg))), None)
    if docket is None:
        return NOTHING
    bottom = max(line.top for line in docket.lines)
    # The dates may WRAP: a reargued case runs 'No. 24–109. Argued March
    # 24, 2025—Reargued October 15, 2025—' over onto 'Decided April 29,
    # 2026*', and the runover can be a segment of its own. It belongs to
    # the docket row, and the run extends over it.
    if _seg_text(docket).endswith(("—", "–", "-")):
        runover = next((seg for seg in rows
                        if min(line.top for line in seg.lines) > bottom),
                       None)
        if runover is not None and re.match(
                r"(decided|argued|reargued)\b", _seg_text(runover).lower()):
            bottom = max(line.top for line in runover.lines)
    drop = {id(seg) for seg in rows
            if top <= min(line.top for line in seg.lines) <= bottom}
    return drop or NOTHING


# --------------------------------------------------------------------------
# headmatter.parties — the caption is CAPS, and the pivot is its one hinge
# --------------------------------------------------------------------------
# Ported from the old engine's `_is_caption_row` / `_opens_next_party`: a
# caption row is set entirely in caps, and the single lower-case thing it
# contains is the 'v.' pivot — so removing the pivot and testing for caps
# identifies caption rows without a phrase list. A side that names itself
# CLOSES on its status ('SHAWN MONTGOMERY, PETITIONER'); a bare status row is
# the continuation of the party above it, never a new party.

_BRACKET_DATE = re.compile(r"^\[[^\]]*\d{4}\]$")

_PARTY_STATUS_END = (
    "petitioner", "petitioners", "respondent", "respondents",
    "appellant", "appellants", "appellee", "appellees",
    "applicant", "applicants", "plaintiff", "plaintiffs",
    "defendant", "defendants", "movant", "movants",
)


def _is_caption_row(text: str) -> bool:
    """Caps but for the pivot — the caption's own typesetting."""
    kept = [tok for tok in text.split()
            if tok.strip(".,").lower() not in ("v", "vs")]
    return bool(kept) and not any(c.islower() for c in " ".join(kept))


@decider("headmatter.parties", court="scotus")
def headmatter_parties(rows, **_):
    """The two sides, read off the caption rows.

    The caption WRAPS at the measure ('CISCO SYSTEMS, INC., ET AL.,
    PETITIONERS v.' / 'DOE I, ET AL.'), so no single row carries both sides
    and a row-at-a-time reader finds no pivot at all. Join the caption rows,
    split once at the pivot, and drop each side's closing status word — the
    status names the side's ROLE, not the party.
    """
    # The banner, the docket, the proceeding ('ON WRIT OF CERTIORARI…',
    # 'ON APPLICATION FOR STAY') and the bracketed date are all set in caps
    # too — caps alone is not the caption. Keep the RUN that carries the
    # pivot, and let any apparatus row end it: a consolidated cover stacks
    # one caption per docket, and the sides of the first are the case's.
    def _apparatus(t: str) -> bool:
        low = t.lower()
        return (_is_banner_row(t) or _is_origin_row(t)
                or low.startswith("on ")
                or bool(looks_like_docket(t))
                or bool(_BRACKET_DATE.match(t)))

    run: list[str] = []
    for r in rows:
        r = _norm(r)
        if not r:
            continue
        if _apparatus(r) or not _is_caption_row(r):
            if any(re.search(r"\bv[s]?\.?\b", x, re.I) for x in run):
                break
            run = []
            continue
        run.append(r)
    if not run:
        return NOTHING
    joined = _norm(" ".join(run))
    for pivot in (" v. ", " V. ", " vs. ", " v ", " V "):
        if pivot in joined:
            left, _, right = joined.partition(pivot)
            out = []
            for side in (left, right):
                words = side.strip().rstrip(",. ").split()
                while words and words[-1].strip(",.").lower() \
                        in _PARTY_STATUS_END:
                    words.pop()
                    while words and words[-1].strip(".,").upper() in (
                            "ET", "AL", "ET AL"):
                        words.pop()
                if words:
                    out.append(" ".join(words).rstrip(",. "))
            if len(out) == 2:
                return out
    return NOTHING


# --------------------------------------------------------------------------
# headmatter.read — the writing's own cover, row by row
# --------------------------------------------------------------------------
#
# Every separate writing opens on a fresh page and reprints the same seven
# things in the same order:
#
#     Cite as: 608 U. S. ____ (2026)      1   the running head and the folio
#     Opinion of the Court                    …and the SECTION NAME
#     NOTICE: This opinion is subject to …    the publisher's notice, 7pt
#     SUPREME COURT OF THE UNITED STATES      the banner, 15pt
#     _________________                       a typed rule, 6pt
#     No. 25–5146                             the docket, fenced by rules
#     _________________
#     AHMAD ABOUAMMO, PETITIONER v.           the caption, 11pt, WRAPPING
#     UNITED STATES
#     ON WRIT OF CERTIORARI TO THE UNITED …   where it came from, 9pt
#     APPEALS FOR THE NINTH CIRCUIT
#     [June 11, 2026]                         the decision date, in brackets
#     JUSTICE KAGAN delivered the opinion …   the byline — the writing begins
#
# The document's headmatter is the FIRST such cover; the covers below it
# belong to the writings they open and are never reached, because the run
# ends at the first row that is not apparatus.
#
# WRAP OR NEW ELEMENT IS MEASURABLE, and the measurement is the same one
# core makes for `caption_wraps`: a runover follows its first line by about
# 1.22x the type size, while the next element stands off by ~1.9x. Rows are
# merged on that fact rather than on wording, which is why 'KALEY CHILES,
# PETITIONER v. PATTY SALAZAR, IN' / 'HER OFFICIAL CAPACITY AS EXECUTIVE
# DIRECTOR' / 'OF THE COLORADO DEPARTMENT OF' / 'REGULATORY AGENCIES, ET
# AL.' comes back as one party statement and not four ragged rows.
_WRAP_LEAD = 1.5          # x the type size — above this a new element opens

# The typed rules the Court fences its docket with are underscores, printed
# at 6pt. They are furniture with a shape, not text.
_TYPED_RULE = re.compile(r"^[_\u2014\u2013-]{3,}$")

# The proceeding under review, in the forms the Court prints it: a merits
# opinion says 'ON WRIT OF CERTIORARI TO …', an order 'ON APPLICATION FOR
# STAY', a syllabus cover 'CERTIORARI TO …'. This is a CLOSED vocabulary of
# openers, never a court-name test.
_ORIGIN_OPENERS = ("on writ of certiorari", "on petition for", "on appeal",
                   "on appeals", "on application", "on motion",
                   "on writs of certiorari", "certiorari to", "appeal from",
                   "appeals from", "on request for", "on the application")


def _caption_break(
    head: str,
    tail: str,
    vocab: Collection[str] | None,
) -> Break:
    """Decide what a caption row's end hyphen is.

    The caption is one statement broken at the measure, so its row-end
    hyphen is decided exactly as body text's is (`resolve.hyphens.decide`):
    a word the paper prints whole, or no evidence either way, drops it
    ('ALABAMA DE-' / 'PARTMENT'); a compound or a second name keeps it
    ('THYSSEN-' / 'BORNEMISZA'). Markup and XML entities are read through,
    so a bold row ending '<strong>CON-</strong>' is weighed on its text.

    Args:
        head: The row so far, markup included, ending in the hyphen.
        tail: The next row, markup included.
        vocab: The paper's word counts (`geometry.learn_vocabulary`).

    Returns:
        'join' to drop the hyphen and weld the rows, 'keep' to weld them
        with the hyphen, 'space' to join them with a space: a suspended
        hyphen, or a row with no text.
    """
    head_text = unescape_xml(strip_tags(head)).rstrip()
    tail_text = unescape_xml(strip_tags(tail)).strip()
    if not head_text or not tail_text:
        return "space"
    last_token = head_text.rsplit(maxsplit=1)[-1]
    return decide(last_token, tail_text, vocab)


def _is_origin_opener(text: str) -> bool:
    low = text.lower()
    return any(low.startswith(o) for o in _ORIGIN_OPENERS)


# THE BANNER IS THE LARGEST TYPE ON THE PAGE — 15pt against an 11pt body,
# and nothing else on the cover comes near it. Core's worded test counts
# COURT WORDS, which on this cover also describes the notice's own address
# line ('pio@supremecourt.gov, of any typographical or other formal errors.')
# and the origin's runover ('APPEALS FOR THE NINTH CIRCUIT'); starting the
# walk on either of those read the notice as the masthead. Geometry decides.
_BANNER_OVER_BODY = 2.5           # points the masthead stands above the body


def _is_slip_banner(line, geom) -> bool:
    body = (geom.body_size if geom else 11.0) or 11.0
    text = _norm(line.plain)
    return ((line.size or 0.0) >= body + _BANNER_OVER_BODY
            and bool(text) and not any(c.islower() for c in text))


# 'No. 25–848. Decided June 15, 2026' states the docket AND the date in one
# row; the docket is what stands before the date label.
_DOCKET_HEAD = re.compile(r"\s+(?=(?:Argued|Reargued|Submitted|Decided|"
                          r"Filed)\b)")


def _docket_head(text: str) -> str:
    head = _DOCKET_HEAD.split(text, 1)[0].strip()
    # 'No. 25–848.' closes on the sentence period, 'No. 162, Orig.' on an
    # abbreviation — only the first is punctuation to drop.
    if head.endswith(".") and head[:-1].strip()[-1:].isdigit():
        head = head[:-1].strip()
    return head


# The head band is where the running head prints; the section name sits on
# the row under it. A page that turns a footnote may push that row down a
# line (chiles sets it at 152.1 where its neighbours set it at 139.2), which
# is below the repeated band core measures but plainly still the top of the
# page. The band gives the usual row; the TOP FIFTH of the page gives the
# rest, and no section name is ever set below it.
_TOP_BAND = 0.22          # of the page height


def _syllabus_page_numbers(model, geom, rows=None) -> set:
    """The pages whose head names the section 'Syllabus'.

    The same measurement `syllabus.pages` makes, factored out because the
    reader runs BEFORE core computes the syllabus span — and the reader must
    not touch those pages: their cover is the syllabus's, and `syllabus.trim`
    already answers for it.
    """
    if rows is None:
        rows = head_band_rows(model, geom.body_size if geom else 11.0)
    pages = set()
    for pm in model.pages:
        band = (pm.height or 792.0) * _TOP_BAND
        for line in pm.lines:
            if (round(line.top) in rows or line.top <= band) \
                    and _norm(line.plain).lower().rstrip(" :") == "syllabus":
                pages.add(pm.number)
                break
    return pages


# --------------------------------------------------------------------------
# writing.covers — the caption the Court prints again over every separate
# writing
# --------------------------------------------------------------------------
# A concurrence or a dissent that opens a fresh page opens it the way the
# opinion opened: the masthead, the docket fenced in rules, the parties, the
# origin, and the date the case came down. The Court prints that block once
# per writing, so a record of five papers prints it five times.
#
# Core carves the writings out of one stream, and a caption standing between
# two of them falls to the writing ABOVE it — the block the printer set to
# introduce the dissent came out as the last thing JUSTICE ALITO said (the
# user, 2026-08-25, reading callais). Measured across scotus's 100: 68
# records carry one, 140 captions in all, and never once on a record of a
# single writing.
#
# WHICH COPY IS THE DOCUMENT'S. The first is: `headmatter.read` claims it as
# the cover, and dropping it would take the caption off the record entirely.
# Every later one restates it, so every later one goes — recorded as removed
# (kind 'cover'), never silently.
#
# WHAT ENDS THE RUN. A merits writing's cover closes on the decision date
# alone, in brackets ('[June 30, 2026]'). An ORDER's cover — a per curiam,
# a statement or dissent on a cert denial, a stay, an original-jurisdiction
# order — closes on its docket and date run together ('No. 23–7517.
# Decided December 9, 2024'). Keyed to the bracket alone, every order-style
# cover read as 'no cover' and fell to the writing above it: 30 of 818
# records, 32 covers (#42).
#
# WHAT THAT MUST NOT REACH. The SYLLABUS cover closes on a docket-and-dates
# row too ('No. 24-43. Argued January 13, 2026-Decided June 30, 2026*'),
# and it is `syllabus.trim`'s to drop and the only place the ARGUED date is
# printed. It is kept out twice over: its pages are skipped, and its row
# carries the argued date, which an order's never does (457 syllabus covers,
# every one argued; no writing cover ever is).
_COVER_DATE = re.compile(r"^\[[^\]]{4,40}\]$")
_ARGUED = re.compile(r"\b(argued|reargued|submitted)\b")


def _is_order_docket_row(text: str) -> bool:
    """'No. 23–7517. Decided December 9, 2024' — an order's cover closes on
    its docket and its date in one row. The syllabus cover's row also states
    the argued date, and is never this row."""
    low = text.lower()
    return (bool(looks_like_docket(text))
            and ("decided" in low or "filed" in low)
            and not _ARGUED.search(low))

# A CONSOLIDATED cover states every docket's parties and origin before the
# date, so the run is long: west virginia sets 19 rows over two dockets.
_COVER_SPAN = 48


@decider("writing.covers", court="scotus")
def writing_covers_scotus(model=None, geom=None, **_):
    """Every writing's cover after the first, as rows to remove.

    Returns only `drop`: the Court's own bylines already say where each
    writing begins, so there are no `starts` to declare.
    """
    if model is None:
        return NOTHING
    syl = _syllabus_page_numbers(model, geom)
    runs: list[list[int]] = []
    for pm in model.pages:
        if pm.number in syl:
            continue                      # the syllabus cover is trim's
        rows = sorted((l for l in pm.lines if l.plain.strip()),
                      key=lambda l: l.top)
        # THE MASTHEAD IS THE LARGEST TYPE, not the wordiest row: core's
        # worded test also matches body prose naming this court, and on
        # b._p._j. it found a banner on five pages of argument.
        at = next((i for i, l in enumerate(rows)
                   if _is_slip_banner(l, geom)), None)
        if at is None:
            continue
        end = next((j for j in range(at + 1,
                                     min(at + _COVER_SPAN, len(rows)))
                    if _COVER_DATE.match(_norm(rows[j].plain))
                    or _is_order_docket_row(_norm(rows[j].plain))), None)
        if end is None:
            continue                      # no cover
        runs.append([l.id for l in rows[at:end + 1]])
    if len(runs) < 2:
        return NOTHING                    # one cover is the document's own
    return {"starts": {}, "drop": [i for run in runs[1:] for i in run]}


@decider("headmatter.read", court="scotus")
def read_headmatter_scotus(model, geom, **_):
    """The first writing's cover, read as the apparatus it is.

    The claim is deliberately NARROW: it begins at the banner and ends at the
    first row that is not one of the things the cover prints. Everything
    above the banner — the running head, the folio, the publisher's notice —
    is left to core, which already measures and drops it, and a row this
    reader does not recognize is left to core's shared walk rather than
    guessed at. A claim that is not total is not a claim.
    """
    if not model.pages:
        return NOTHING
    syl = _syllabus_page_numbers(model, geom)
    cover = None
    for pm in model.pages:
        if pm.number in syl:
            continue
        if any(_is_slip_banner(l, geom) for l in pm.lines):
            cover = pm
            break
    if cover is None:
        return NOTHING

    lines = sorted((l for l in cover.lines if l.plain.strip()),
                   key=lambda l: (l.top, l.x0))
    start = next((i for i, l in enumerate(lines)
                  if _is_slip_banner(l, geom)), None)
    if start is None:
        return NOTHING

    from ..geometry import learn_vocabulary
    vocab = learn_vocabulary(model)

    crit: dict = {"headmatter_style": "slip-cover"}
    items: list = []
    consumed: set = set()
    dropped: list = []
    # the row a runover may still join, and what it was read as
    last: tuple | None = None       # (Line, HmLine, role)

    def _emit(line, role: str):
        item = _hm_line(line, cover, geom, indent_rel=True)
        item.role = role
        items.append(item)
        consumed.add(line.id)
        return item

    def _wraps(line, role: str) -> bool:
        """Is this row the runover of the row above it? The court's own
        measure decides — same type size, and no further below it than 1.5x
        that size. A statement set over THREE rows measures each gap from
        the row it actually follows, so the comparison advances with every
        merge; measured from the first row throughout, the third row of
        'ON PETITION FOR A WRIT OF CERTIORARI BEFORE JUDGMENT' / 'TO THE
        UNITED STATES COURT OF APPEALS FOR THE' / 'ELEVENTH CIRCUIT' stands
        2.4x out and reads as a new element.
        A gap of ZERO is the same visual row split at a wide space (a
        consolidated caption sets its docket cell beside the pivot).
        """
        if last is None or last[2] != role:
            return False
        prev = last[0]
        return (abs((line.size or 0.0) - (prev.size or 0.0)) <= 0.4
                and 0 <= line.top - prev.top
                <= _WRAP_LEAD * (line.size or 11.0))

    def _merge(line: Line, item: m.HmLine) -> None:
        """Merge a runover row into the caption row it continues.

        The row's text and its provenance are merged both: a line whose id
        is dropped from the row it joined is consumed and unplaced, and
        comes back as residual content.

        A row broken on a hyphen is welded as `_caption_break` decides: a
        word split at the measure loses the hyphen ('ALABAMA DE-' /
        'PARTMENT OF CORRECTIONS'), a compound or a second name keeps it
        with no space ('THYSSEN-' / 'BORNEMISZA'), and only a suspended
        hyphen, or a row that does not end on one, is followed by a space.

        Args:
            line: The runover row.
            item: The caption row it continues, updated in place.
        """
        text = line_markup(line).strip()
        if text:
            head = item.text.rstrip()
            hyphen_break = (
                _caption_break(head, text, vocab)
                if head.endswith("-")
                else "space"
            )
            if hyphen_break == "join":
                head = head[:-1]
            separator = " " if hyphen_break == "space" else ""
            item.text = f"{head}{separator}{text}"
        line_ids = (*item.prov.line_ids, line.id)
        item.prov = m.Prov(cover.number, line_ids)
        consumed.add(line.id)

    # A READER THAT CLAIMS A REGION INHERITS ITS FURNITURE. Above the
    # banner the cover prints only apparatus — the running head naming the
    # section, the folio beside it, the slip stamp and the Reporter's
    # notice — and every one of those rows is recorded as Dropped rather
    # than passed over: a row left in the stream here is the first thing
    # above the writing, and assembly reads it as the writing's opening.
    body = (geom.body_size if geom else 11.0) or 11.0
    top_band = (cover.height or 792.0) * _TOP_BAND
    for line in lines[:start]:
        text = _norm(line.plain)
        if not text:
            continue
        if line.top <= top_band:
            kind = "folio" if text.strip(" .[]-").isdigit() else "running-head"
        elif (line.size or body) < body - 1.0:
            kind = "notice"
        else:
            kind = "superfluous"
        dropped.append(m.Dropped(text=text,
                                 prov=m.Prov(cover.number, (line.id,)),
                                 kind=kind))
        consumed.add(line.id)

    for line in lines[start:]:
        text = _norm(line.plain)
        if not text:
            continue

        if _TYPED_RULE.match(text):
            items.append(m.Rule(prov=m.Prov(cover.number, (line.id,)),
                                typed=True, span="center"))
            consumed.add(line.id)
            last = None
            continue

        if _is_slip_banner(line, geom):
            last = (line, _emit(line, "court"), "court")
            continue

        # THE DOCKET stands alone between its rules ('No. 25–5146'), and on
        # an order the Court runs the decision date into it ('No. 25–848.
        # Decided June 15, 2026') — the only place that record states it.
        if looks_like_docket(text) and len(text) < 90:
            if not crit.get("docket_number"):
                crit["docket_number"] = _docket_head(text)
            else:
                crit.setdefault("other_dockets", []).append(
                    _docket_head(text))
            _mine_dates(crit, text)
            _emit(line, "docket")
            # A DOCKET ROW THAT STATES THE DATE CLOSES THE COVER, exactly as
            # the bracketed date does on a merits cover — an order runs the
            # two together ('No. 25–51. Decided January 26, 2026') and there
            # is no other closing row. What follows is the writing: 'PER
            # CURIAM.' is set in caps like a party, and read on as one more
            # caption row it took the per curiam's own byline into the
            # headmatter and left the opinion unsigned.
            if _DATE_IN_ROW.search(text):
                break
            last = (line, items[-1], "docket")
            continue

        # THE DECISION DATE CLOSES THE COVER. What the Court prints next is
        # its writing — the byline, or for an unsigned order 'PER CURIAM.'
        # and the disposition. 'PER CURIAM.' is set in caps like a party and
        # was read as one more caption row, which put the writing's own
        # opener in the headmatter.
        if _BRACKET_DATE.match(text):
            if not crit.get("decision_date"):
                crit["decision_date"] = text.strip("[]").strip()
            _emit(line, "date")
            break

        if _is_origin_opener(text) or _is_origin_row(text):
            if last is not None and _wraps(line, "lower-court"):
                _merge(line, last[1])
                last = (line, last[1], "lower-court")
                continue
            last = (line, _emit(line, "lower-court"), "lower-court")
            continue

        # A BARE PIVOT is the ordinary multi-row caption — the Court stacks
        # 'WES ALLEN, ALABAMA SECRETARY OF STATE,' / 'ET AL.' / '25–243  v.'
        # / 'MARCUS CASTER, ET AL.' and the hinge row carries no party at
        # all. Read as 'not a caption' it ended the cover mid-caption.
        _pivot = text.rstrip(".").strip().lower() in ("v", "vs")
        if _pivot or _is_caption_row(text):
            if last is not None and _wraps(line, "caption"):
                _merge(line, last[1])
                last = (line, last[1], "caption")
                continue
            # …and a caption's OWN runover may open with a lower-case word
            # only in the origin, never here: a caps row that follows the
            # origin at wrap distance is the origin's continuation.
            if last is not None and _wraps(line, "lower-court"):
                _merge(line, last[1])
                last = (line, last[1], "lower-court")
                continue
            last = (line, _emit(line, "caption"), "caption")
            continue

        # Anything else ends the cover: the byline, or the Court's own
        # unsigned disposition. Neither is headmatter, and the reader never
        # reaches into a writing.
        break

    # THE ROWS AS THEY WERE READ ARE THE ONE SOURCE. A runover merges into
    # the row it continues, hyphen and all, so a second bookkeeping list of
    # strings drifts from what the render shows the moment a wrap is welded
    # ('ALABAMA DE-' / 'PARTMENT' welded in the row and split in the
    # criteria). The criteria are read back off the items.
    # …and back to PLAIN TEXT first: the markup escapes what the page prints
    # ('M & K EMPLOYEE SOLUTIONS' becomes 'M &amp; K …'), and 'amp' is
    # lower-case, so the caps test that identifies a caption row rejected
    # the row on its own escaping and the case came back with no parties.
    from ..audit import strip_tags as _st
    from ..audit import unescape_xml as _ux

    def _plain(it) -> str:
        return _norm(_ux(_st(it.text)))

    printed = [(getattr(it, "role", ""), _plain(it)) for it in items
               if getattr(it, "text", None)]
    banner_rows = [t for r, t in printed if r == "court"]
    caption_rows = [t for r, t in printed if r == "caption"]
    origin_rows = [t for r, t in printed if r == "lower-court"]
    if not (banner_rows and (caption_rows or crit.get("docket_number"))):
        return NOTHING
    crit["court"] = _norm(" ".join(banner_rows))
    if caption_rows:
        crit["caption"] = caption_rows
        # The WHOLE printed run goes to the party reader, apparatus and all:
        # a consolidated cover stacks one caption per docket, and it is the
        # docket and the 'ON APPLICATION FOR STAY' between them that say
        # where one case ends and the next begins.
        # THE DOCKET CELL SHARES THE PIVOT'S ROW. A consolidated cover sets
        # each case's number in the left column, level with its 'v.'
        # ('FEDERAL COMMUNICATIONS COMMISSION, ET AL., PETITIONERS' |
        # '25–406' | 'v.' | 'AT&T, INC.'), and the row rebuilds with the
        # number run into the first party's name. It is apparatus, not part
        # of anyone's name — dropped for the party read, kept in the row.
        sides = headmatter_parties(
            rows=[_CAPTION_CELL.sub(" ", t) if r == "caption" else t
                  for r, t in printed])
        if sides is not NOTHING:
            crit["parties"] = list(sides)
            crit["case_name"] = " v. ".join(sides)
    if origin_rows:
        # A consolidated cover states the proceeding once PER CASE ('ON
        # APPLICATION FOR STAY' three times over three dockets); joined they
        # read as one absurd lower court. The case's own is the first.
        crit["lower_court"] = origin_rows[0]
    return {"criteria": crit, "items": items, "attorneys": [],
            "summary": [], "dropped": dropped, "consumed": consumed,
            "anchor_ids": set(), "doc_type_final": None}


# A bare docket number standing immediately before the caption's pivot.
_CAPTION_CELL = re.compile(r"\s\d{2,3}[\u2013\u2014-]\d{1,4}\s+(?=[Vv]s?\.)")


_DATE_IN_ROW = re.compile(
    r"\b(Argued|Submitted|Reargued|Decided|Filed)\b[^A-Za-z0-9]{0,4}"
    r"([A-Z][a-z]+\.?\s+\d{1,2},?\s+\d{4})")


def _mine_dates(crit: dict, text: str) -> None:
    """An order's docket row carries the dates the cover would otherwise
    print on their own ('No. 25–848. Decided June 15, 2026')."""
    for label, value in _DATE_IN_ROW.findall(text):
        key = label.lower()
        value = _norm(value).rstrip(".")
        if key in ("decided", "filed") and not crit.get("decision_date"):
            crit["decision_date"] = value
        elif key in ("argued", "submitted", "reargued") \
                and not crit.get("submitted"):
            crit["submitted"] = value


# --------------------------------------------------------------------------
# writing.unsigned — the Court's own order IS a writing
# --------------------------------------------------------------------------

@decider("writing.unsigned", court="scotus")
def unsigned_order(segs, is_byline, syl_pages=(), **_):
    """The disposition between the caption and the first byline — by LINE.

    An order document states the Court's holding unsigned ('The petition for
    a writ of certiorari is denied.', or a full stay order) and the signed
    writings that follow dissent FROM it. That disposition is the Court's
    own writing: filed as headmatter it renders as a stack of caption rows
    and the document appears to have no majority at all.

    The caption closes on its date — '[May 14, 2026]' on a merits cover, or
    the docket-and-date row an order runs together ('No. 162, Orig. Decided
    May 26, 2026'). The run is read in LINES, not segments, because the
    segmenter may set the closing row and the disposition it introduces in
    one segment; a segment-level rule keeps them fused and the order stays
    lost. It ends at the first byline — the old engine's lesson that a
    writing hanging off an order SHARES the disposition's segment is exactly
    why the byline, and not the page, has to close the run.
    """
    # The SYLLABUS cover states the docket and both dates too ('No.
    # 25-5146. Argued March 30, 2026-Decided June 11, 2026'), and the
    # syllabus prose follows it — reading that as a disposition invents an
    # unsigned writing on every merits opinion. The Court disposes on a
    # WRITING's cover, never on a syllabus page.
    lines = [l for seg in segs if seg.page not in (syl_pages or ())
             for l in seg.lines]
    anchor = None
    for i, line in enumerate(lines):
        text = _norm(line.plain)
        if _BRACKET_DATE.match(text) or _is_order_docket_row(text):
            anchor = i
            break
    if anchor is None:
        return NOTHING
    order: set[int] = set()
    for line in lines[anchor + 1:]:
        text = _norm(line.plain)
        if not text:
            continue
        # A masthead is CAPS as well as court-named: 'the District Court
        # may "oversee an orderly process."' carries two court words and
        # would otherwise close the order mid-sentence, dropping its second
        # half back into the headmatter.
        if is_byline(text) or (_is_banner_row(text)
                               and _is_caption_row(text)):
            break
        order.add(line.id)
    return order or NOTHING


# --------------------------------------------------------------------------
# footnote.separator — the typed rule over a CARRIED note tail
# --------------------------------------------------------------------------
# The Court types its separator ('——————', 9pt, at the body rail), and a
# page that only FINISHES a note prints that rule over an unlabelled 9pt
# run. Core's typed-rule step (4) admits a typed rule only over a LABELLED
# note, and its ruleless carried-tail step (9) reads the 9pt rule line into
# the run and then finds it too close to the body (14.7pt against 16.5) —
# so the tail was read as body: allen_v._milligan p10 joined §2's quoted
# text into the Court's own sentence, and jarkesy p93 set the second half
# of n. 13 as a blockquote.
#
# Offered only where a note is OPEN (the previous page had a zone) and no
# labeled note stands below the rule — that page is step 4's. Every line
# below must be set under body size at note leading (the run's own pitch,
# so a tail may turn its paragraph), with body text above the rule. Core
# still corroborates the candidate. Swept on the 1,008 scotus PDFs: 159 of
# the 162 tail pages that had no zone gain one; the rest is unchanged.
@provider("footnote.separator", court="scotus")
def carried_tail_typed_rule(
    *,
    pm: PageModel | None = None,
    zones: FootnoteZones | None = None,
    prev_had_zone: bool = False,
    **_: object,
) -> Iterator[Evidence]:
    """Offer the typed rule that stands over a carried note tail.

    A page that only finishes a note prints the Court's '——————' over an
    unlabelled 9pt run ('some commentators, or on whether …' under
    Jarkesy p93's rule finishes n. 13 from p92). Core still corroborates
    the candidate this yields.

    Args:
        pm: The page whose footnote separator is being decided.
        zones: The document's footnote-zone resolver, which carries its
            body rail, body size and line tests.
        prev_had_zone: Whether the previous page had a footnote zone, so
            that a note is open to run on.
        **_: Further context core passes to every provider.

    Yields:
        One candidate at the top of the first typed rule that stands over a
        carried tail, or nothing.
    """
    min_rule_glyphs = 6  # a shorter dash run is a dash, not a rule
    top_margin_share = 0.10  # core's step-4 floor on a continuation page
    rail_tolerance = 4.0  # the rule sits at the body's left rail

    def is_separator(line: Line) -> bool:
        """Tell whether a line is a typed rule placed as a separator.

        Args:
            line: A text line of the page.

        Returns:
            True for a typed rule ('——————') below the top margin, at the
            body rail, with body text above it and no labelled note (core's
            step 4) below it.
        """
        text = line.plain.strip()
        return (
            sum(c in TYPED_SEP_ADMIT_GLYPHS for c in text) >= min_rule_glyphs
            and is_typed_rule(text, TYPED_SEP_ADMIT_GLYPHS)
            and line.top > pm.height * top_margin_share
            and abs(line.x0 - zones.body_x0) <= rail_tolerance
            and not zones._labelled_note_after_carry(
                pm,
                line.top,
                carried=True,
            )
            and zones._body_text_above(pm, line.top)
        )

    def is_note_tail(lines: list[Line]) -> bool:
        """Tell whether the lines under a rule read as a carried note tail.

        Args:
            lines: The text lines below the rule, top to bottom.

        Returns:
            True when there is at least one line, every line is set under
            body size, and every step between lines keeps note leading.
        """
        size_drop = 1.5  # notes are set at least this far under body size
        single_spacing = 1.6  # note leading, in body sizes
        # A tail may turn its own paragraph: one break at 1.5x the run's
        # measured pitch is not body spacing.
        paragraph_break = 1.5
        if not lines:
            return False
        pitch = zones._line_pitches(lines)
        max_step = zones.body_size * single_spacing
        if pitch:
            max_step = max(pitch * paragraph_break, max_step)
        return all(
            line.size <= zones.body_size - size_drop for line in lines
        ) and all(
            lower.top - upper.top <= max_step
            for upper, lower in pairwise(lines)
        )

    if pm is None or zones is None or not prev_had_zone:
        return
    for line in sorted(pm.lines, key=lambda line: line.top):
        if not is_separator(line):
            continue
        if is_note_tail(zones._lines_below(pm, line.top)):
            yield Evidence("carried-tail-typed-rule", "candidate", line.top)
            return
