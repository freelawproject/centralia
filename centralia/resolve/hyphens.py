"""Line-end hyphens: is the hyphen the word's, or the typesetter's?

A justified court page breaks words at the margin ('ac-' / 'tivity'); the
hyphen is the line's, not the word's, and the rendered text must read
'activity'. A real compound broken at its own hyphen ('two-' / 'step')
keeps it. Nothing on the page tells the two apart, so the decision is made
from evidence, strongest first:

1. THE DOCUMENT'S OWN WORDS. The paper sets 'activity' whole somewhere, or
   sets 'two-step' with its hyphen mid-line. The form it prints more often
   wins.
2. THE SHAPE OF THE BREAK, when the paper never prints the word whole:
   a hyphen left hanging before a bare connective and a hyphenated word is
   SUSPENDED ('pre- and post-trial', 'race- and sex-based'); a break
   inside a chain ('case-by-' / 'case', 'out-' / 'of-state') or after a
   digit ('19th-' / 'century') is the chain's own, and so is one closed by
   a bare particle ('benefit-' / 'of'); a capital after the break opens a
   second name ('Rooker-' / 'Feldman').
3. THE CORPUS'S COMPOUNDS (`hyphen_compounds.txt`): two-part compounds the
   federal appellate corpus prints hyphenated mid-line more often than
   whole, in at least three papers ('well-established', 'so-called').
4. Otherwise the hyphen is the line's: JOIN. Measured on the SCOTUS and
   circuit corpus (248,686 line-end breaks), the corpus settles 46,080 of
   the breaks the paper itself gives no evidence for, and 96.5% of those
   are line-break hyphens — keeping the hyphen by default printed
   'ac-tivity' on ~18% of every break (issue #36).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Collection
from functools import cache
from pathlib import Path
from typing import Literal

_TAG = re.compile(r"<[^>]*>")
_EDGE = "“”\"'’‘()[]{}.,;:!?*†‡§¶"

# A SUSPENDED hyphen stands in for the second half of a compound the
# connective is about to complete ('pre- and post-trial', 'five- to
# ten-second'). The shape is closed: a bare connective followed by a word
# that is ITSELF hyphenated. A broken 'day-to-day' resumes 'to-day' (no
# space), and 'O'Con-' / 'nor' is followed by no compound.
_SUSPENDED = re.compile(r"^(?:and|or|nor|to)\s+\S*[a-z]-[a-z]", re.I)

# A BARE FUNCTION WORD after the break closes a compound ('benefit-' /
# 'of', 'agreed-' / 'to', 'would-' / 'be'): no syllable break leaves these
# as a word's tail. Not 'out' / 'up', which close 'with-' / 'out' and
# 'back-' / 'up'.
_PARTICLES = frozenset({"of", "to", "in", "on", "by", "for", "be"})

# Name prefixes that never take a hyphen of their own ('Mc-' / 'Connell').
_NAME_PREFIXES = frozenset({"mc", "mac"})

Break = Literal["join", "keep", "space"]


@cache
def compounds() -> frozenset[str]:
    path = Path(__file__).with_name("hyphen_compounds.txt")
    lines = path.read_text(encoding="utf-8").splitlines()
    return frozenset(w.strip() for w in lines
                     if w.strip() and not w.startswith("#"))


def _count(vocab: Collection[str] | None, word: str) -> int:
    if not vocab:
        return 0
    if isinstance(vocab, Counter):
        return vocab[word]
    return 1 if word in vocab else 0


def _plain(s: str) -> str:
    return _TAG.sub("", s)


def decide(left: str, text: str, vocab: Collection[str] | None) -> Break:
    """``left``: the token the line ends on, hyphen included ('ac-');
    ``text``: the next line ('tivity.' …). Markup is ignored.

    'join' drops the hyphen, 'keep' welds the wrap onto it, 'space' leaves
    a suspended hyphen standing before its conjunction."""
    ltok = _plain(left).lstrip(_EDGE)
    text = _plain(text).strip()
    rtok = text.split()[0].strip(_EDGE) if text else ""
    if not ltok.endswith("-") or not rtok or not rtok[0].isalpha():
        # '1983-' / '2019', '§§ 1291-' / '(b)': not a word broken in two
        return "keep"
    stem = ltok[:-1]
    i = len(stem)
    while i and (stem[i - 1].isalpha() or stem[i - 1] in "’'"):
        i -= 1
    lseg, before = stem[i:], stem[:i]
    if not lseg:
        return "keep"
    rseg = rtok.split("-")[0]
    joined = (lseg + rseg).lower()
    hyphened = f"{lseg}-{rseg}".lower()

    # 1. the document's own words
    j, h = _count(vocab, joined), _count(vocab, hyphened)
    if j or h:
        return "join" if j >= h else "keep"
    # 2. the shape of the break
    if _SUSPENDED.match(text):
        return "space"
    if "-" in before or "-" in rtok or any(c.isdigit() for c in before):
        return "keep"
    if rtok.lower() in _PARTICLES:
        return "keep"
    if (rseg[0].isupper() and not (lseg.isupper() and rseg.isupper())
            and lseg.lower() not in _NAME_PREFIXES):
        return "keep"
    # 3. the corpus's compounds
    if hyphened in compounds():
        return "keep"
    # 4. the line's hyphen
    return "join"


def mend(head: str, text: str, vocab: Collection[str] | None,
         seam: str = "") -> str | None:
    """Join ``text`` (the next line) onto ``head`` (ending in '-').

    ``seam`` is markup that sits at the break itself (a page-turn marker)
    and stays there whichever way the hyphen goes. Returns None when the
    two stay separate words (a suspended hyphen) — the caller joins them
    with its ordinary space."""
    if not head.endswith("-") or not text:
        return None
    left = head.split()[-1] if head.split() else head
    kind = decide(left, text, vocab)
    if kind == "join":
        return head[:-1] + seam + text
    if kind == "keep":
        return head + seam + text
    return None

