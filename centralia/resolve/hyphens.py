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
3. THE CORPUS'S COMPOUNDS (`centralia/data/hyphen_compounds.txt`):
   hyphenated words the federal appellate corpus prints mid-line more
   often than whole, in at least three papers, and that an English
   dictionary vouches for ('well-established', 'so-called'). A chain is
   listed whole ('rent-a-car'), never as its pieces ('a-car'); a break
   inside a chain is already kept by its shape.
4. Otherwise, the hyphen is the line's: JOIN. Measured on the SCOTUS and
   circuit corpus (248,686 line-end breaks), the corpus settles 46,080 of
   the breaks the paper itself gives no evidence for, and 96.5% of those
   are line-break hyphens — keeping the hyphen by default printed
   'ac-tivity' on ~18% of every break (issue #36).
"""

from __future__ import annotations

import re
from collections import Counter
from functools import cache
from importlib.resources import files
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Collection

Break = Literal["join", "keep", "space"]


@cache
def compounds() -> frozenset[str]:
    """Load the corpus's hyphenated words.

    The list, `centralia/data/hyphen_compounds.txt`, is read once and
    cached. Lines starting with '#' are its header, which names the script
    that regenerates it (`scripts/mine_hyphen_compounds.py`).

    Returns:
        Each word, lowercase, with its hyphens; a chain whole.

    Examples:
        >>> "well-established" in compounds()
        True
        >>> "rent-a-car" in compounds()
        True
        >>> "a-car" in compounds()
        False
    """
    path = files("centralia") / "data" / "hyphen_compounds.txt"
    lines = path.read_text(encoding="utf-8").splitlines()
    return frozenset(
        line.strip()
        for line in lines
        if line.strip() and not line.startswith("#")
    )


def decide(left: str, text: str, vocab: Collection[str] | None) -> Break:
    """Decide what a hyphen at the end of a line is.

    The evidence is weighed in the order the module docstring gives: the
    document's own words, the shape of the break, the corpus's compounds,
    and otherwise a join. Markup is ignored, and so is the punctuation at
    the words' edges (quotes, brackets, sentence marks, footnote symbols).
    A footnote mark is ignored with its number: 'cross-' /
    'examining.<footnotemark>2</footnotemark>' is weighed as 'examining',
    never as 'examining.2', which no count or compound could match.

    The broken word is the run of letters (and apostrophes) before the
    hyphen, and the next line's first token up to its own hyphen: in
    '(non-ac-' / 'tivity)' the parts are 'ac' and 'tivity', and the 'non-'
    before them marks a chain. When the next token is itself a chain
    ('wa-' / 'tered-down'), the paper's counts of the whole chain it
    completes ('watered-down') are evidence too.

    The shapes that keep the hyphen without document evidence:

    - SUSPENDED: the next line opens with a bare connective ('and', 'or',
      'nor', 'to') followed by a word that is ITSELF hyphenated ('pre-' /
      'and post-trial'). A broken 'day-to-day' resumes 'to-day', with no
      space, and "O'Con-" / 'nor' is followed by no compound.
    - A CHAIN: a hyphen or a digit before the left part ('case-by-' /
      'case', '19th-' / 'century'), or a hyphen inside the next token
      ('out-' / 'of-state').
    - A PARTICLE: a bare function word ('of', 'to', 'in', 'on', 'by',
      'for', 'be') closes a compound ('benefit-' / 'of'); no syllable break
      leaves one as a word's tail. 'out' and 'up' are not particles here,
      because they close 'with-' / 'out' and 'back-' / 'up'.
    - A CAPITAL after the break opens a second name ('Rooker-' /
      'Feldman'), unless both parts are all capitals ('DE-' / 'FENDANT')
      or the left part is a name prefix that never takes a hyphen of its
      own ('Mc-' / 'Connell').

    Args:
        left: The token the line ends on, hyphen included ('ac-').
        text: The next line ('tivity.' ...).
        vocab: The document's words, as `geometry.learn_vocabulary` counts
            them. A plain set counts each word it holds once.

    Returns:
        'join' to drop the hyphen, 'keep' to weld the next line onto it,
        'space' to leave a suspended hyphen standing before its
        connective. 'keep' too when the break is not a word broken in two
        ('1983-' / '2019', '§§ 1291-' / '(b)').

    Todo:
        * Keep the hyphen of the second compound of a suspended pair broken
          at its own hyphen. 'drug- and theft-' / 'related' (ca11 United
          States v. Cherry) joins to 'theftrelated', because only the
          line's last token reaches `decide`, not the 'drug- and' before
          it.
        * Add surname prefixes beyond Mc/Mac. A capital after 'De-', 'Le-'
          or 'La-' keeps the hyphen today: 'Gannett Co. v. De-' /
          'Pasquale' (Villarreal v. Texas), 'Siegel v. Le-' / 'Pore'
          (ca11), 'William La-' / 'Marca' (SCOTUS).
        * Tell a break inside a chain's first word from a break at the
          chain's own hyphen. With no evidence, any hyphen in the next token
          keeps the break: 'Ar-' / 'kansas-Best', 'prefer-' / 'ence-based'
          and 'sus-' / 'picious-timing' keep their line hyphen (about 7 of
          70 such breaks in 560 SCOTUS and circuit papers). Requiring the
          paper to print the token's first part on its own ('of', 'year',
          but never 'kansas' or 'ence') would keep 'out-' / 'of-state'.
        * Let a particle close a word as well as a compound. 'there-' /
          'in', 'here-' / 'by' and 'where-' / 'of' keep the hyphen when the
          paper never prints 'therein', 'hereby' or 'whereof' whole; no such
          break was found in 560 SCOTUS and circuit papers.

    Examples:
        >>> decide("ac-", "tivity was lawful.", None)
        'join'
        >>> decide("two-", "step test", {"two-step"})
        'keep'
        >>> decide("pre-", "and post-trial motions", None)
        'space'
        >>> decide("Rooker-", "Feldman doctrine", None)
        'keep'
        >>> decide("well-", "established rule", None)
        'keep'
    """
    footnote_mark = re.compile(r"<footnotemark\b[^>]*>.*?</footnotemark>")
    markup_tag = re.compile(r"<[^>]*>")
    edge_punctuation = (
        "\u201c\u201d\"'\u2019\u2018()[]{}.,;:!?*\u2020\u2021\u00a7\u00b6"
    )
    word_apostrophes = "\u2019'"
    suspended_hyphen = re.compile(
        r"^(?:and|or|nor|to)\s+\S*[a-z]-[a-z]",
        re.IGNORECASE,
    )
    particles = frozenset({"of", "to", "in", "on", "by", "for", "be"})
    name_prefixes = frozenset({"mc", "mac"})

    def count(word: str) -> int:
        """Count how often the document prints ``word``.

        Args:
            word: A lowercase word, with or without a hyphen.

        Returns:
            The word's count in ``vocab``; 1 or 0 when ``vocab`` is a plain
            set; 0 when there is no ``vocab``.
        """
        if not vocab:
            return 0
        if isinstance(vocab, Counter):
            return vocab[word]
        return int(word in vocab)

    left = markup_tag.sub("", footnote_mark.sub("", left))
    left_token = left.lstrip(edge_punctuation)
    text = markup_tag.sub("", footnote_mark.sub("", text)).strip()
    right_token = text.split()[0].strip(edge_punctuation) if text else ""
    if (
        not left_token.endswith("-")
        or not right_token
        or not right_token[0].isalpha()
    ):
        return "keep"
    stem = left_token[:-1]
    start = len(stem)
    while start and (
        stem[start - 1].isalpha() or stem[start - 1] in word_apostrophes
    ):
        start -= 1
    left_part, before_left_part = stem[start:], stem[:start]
    if not left_part:
        return "keep"
    right_part = right_token.split("-")[0]

    joined_count = count((left_part + right_part).lower())
    hyphenated = f"{left_part}-{right_part}".lower()
    hyphenated_count = count(hyphenated)
    if right_part != right_token:
        chain = right_token.lower()
        joined_count += count(f"{left_part.lower()}{chain}")
        hyphenated_count += count(f"{left_part.lower()}-{chain}")
    if joined_count or hyphenated_count:
        return "join" if joined_count >= hyphenated_count else "keep"
    if suspended_hyphen.match(text):
        return "space"

    is_chain = (
        "-" in before_left_part
        or "-" in right_token
        or any(character.isdigit() for character in before_left_part)
    )
    is_particle = right_token.lower() in particles
    opens_name = (
        right_part[0].isupper()
        and not (left_part.isupper() and right_part.isupper())
        and left_part.lower() not in name_prefixes
    )
    is_compound = hyphenated in compounds()
    keeps_hyphen = is_chain or is_particle or opens_name or is_compound
    return "keep" if keeps_hyphen else "join"


def mend(
    head: str,
    text: str,
    vocab: Collection[str] | None,
    seam: str = "",
) -> str | None:
    """Join ``text``, the next line, onto ``head``, which ends in '-'.

    `decide` says whether the hyphen is dropped or kept. ``seam`` is markup
    that sits at the break itself (a page-turn marker); it stays at the
    break whichever way the hyphen goes.

    Args:
        head: The text so far, ending in the line's last token.
        text: The next line.
        vocab: The document's words (see `decide`).
        seam: Markup to place at the break.

    Returns:
        The joined text; None when the two stay separate words (a suspended
        hyphen), or when ``head`` does not end in '-' or ``text`` is empty.
        The caller then joins them with its ordinary space.

    Examples:
        >>> mend("the ac-", "tivity was lawful.", None)
        'the activity was lawful.'
        >>> mend("a two-", "step test", {"two-step"})
        'a two-step test'
        >>> mend("the ac-", "tivity", None, seam="<pagenumber/>")
        'the ac<pagenumber/>tivity'
        >>> mend("pre-", "and post-trial", None) is None
        True
    """
    if not head.endswith("-") or not text:
        return None
    kind = decide(head.rsplit(maxsplit=1)[-1], text, vocab)
    if kind == "space":
        return None
    hyphen = "-" if kind == "keep" else ""
    return head[:-1] + hyphen + seam + text
