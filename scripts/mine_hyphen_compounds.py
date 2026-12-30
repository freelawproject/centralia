"""Mine `centralia/data/hyphen_compounds.txt` from the corpus.

A hyphenated word ('well-established', 'rent-a-car') is listed when it is
printed hyphenated MID-LINE in at least ``--min-docs`` papers, in more
papers than print it whole, and an open-source English dictionary vouches
for it. Only mid-line tokens count: a token ending a line in a hyphen is
the very signal being decided.

A chain is listed whole ('rent-a-car'), never as its pieces ('rent-a',
'a-car'): `learn_vocabulary` also counts a chain's neighboring pairs, and
those counts are taken back out here, so a pair is listed only when papers
print it on its own.

The dictionary check: English Wiktionary has the whole word, or Hunspell's
en_US dictionary (SCOWL) accepts every part ('abortion-pill' is in no
dictionary, but both its parts are English words). A part that is no word
passes before the last part when Wiktionary lists it as a prefix ('pre-',
'de-'): 'pre-petition'. So does an acronym printed in capitals in the prose
of at least ``--min-docs`` papers: 'FDA-approved'. Fetch the Wiktionary title list once:

    curl -L -o enwiktionary-titles.gz https://dumps.wikimedia.org/enwiktionary/latest/enwiktionary-latest-all-titles-in-ns0.gz
    uv run python scripts/mine_hyphen_compounds.py --wiktionary enwiktionary-titles.gz > centralia/data/hyphen_compounds.txt
"""

from __future__ import annotations

import argparse
import gzip
import re
import subprocess
import sys
from collections import Counter
from itertools import pairwise
from multiprocessing import Pool
from pathlib import Path

from centralia.geometry import learn_vocabulary
from centralia.pdfio import build_pdf
from centralia.settings import CORPUS_ROOT

COURTS = (
    "scotus",
    "ca1",
    "ca2",
    "ca3",
    "ca4",
    "ca5",
    "ca6",
    "ca7",
    "ca8",
    "ca9",
    "ca10",
    "ca11",
    "cadc",
    "cafc",
)
WORD_EDGE_PUNCTUATION = (
    "\u201c\u201d\"'\u2019\u2018()[]{}.,;:!?*\u2020\u2021\u00a7\u00b6"
)
WORD_PART = re.compile(r"^[a-z][a-z\u2019']*$")
ACRONYM = re.compile(r"^[A-Z]{2,5}$")
CHAIN_PARTS = 3
PAGE_TURN_LINES = 3


def paper_words(
    path: str,
) -> tuple[set[str], set[str], set[str]] | None:
    """Read the hyphenated words, whole words and acronyms of one paper.

    Two kinds of counts are taken back out of `learn_vocabulary`'s, so that
    what is left of a hyphenated word is what the paper prints as a word
    of its own:

    - The token opening a line after a line-end hyphen is the TAIL of a
      broken word, not a word: 'aiding-' / 'and-abetting' prints no
      'and-abetting'. At a page turn the broken word's first half may
      sit up to ``PAGE_TURN_LINES`` lines back, behind the page's running
      head or foot: 'out-' / 'Nos. 24-2489 & 24-2672' / 'of-circuit'.
    - A chain's neighboring pairs, which `learn_vocabulary` counts for
      every chain it reads: 'rent-a-car' prints no 'a-car'.

    Args:
        path: The paper's PDF.

    An ACRONYM is a part of a hyphenated token set in two to five capitals
    beside a lowercase part ('FDA' in 'FDA-approved', 'CEO' in
    'then-CEO'). A token all in capitals is a name or a heading, not an
    acronym joined to a word: 'JELD-WEN', 'Florida-ORL'.

    Returns:
        The hyphenated words whose every part is a lowercase word, the
        words without a hyphen, and the acronyms, lowercased; None when
        the paper cannot be read.
    """
    try:
        model = build_pdf(path)
        counts = learn_vocabulary(model)
    except Exception:  # noqa: BLE001 — an unreadable paper skips itself
        return None

    def chain_pairs(word: str) -> list[str]:
        """List a chain's neighboring pairs, as `learn_vocabulary` does.

        Args:
            word: A word as `learn_vocabulary` counts it.

        Returns:
            Each pair of neighboring parts of a chain of three or more
            ('rent-a-car' gives ['rent-a', 'a-car']); none for a word of
            two parts or one.
        """
        parts = word.split("-")
        if len(parts) < CHAIN_PARTS:
            return []
        return [
            f"{left}-{right}"
            for left, right in pairwise(parts)
            if left and right
        ]

    lines = list(model.all_lines())
    for index, line in enumerate(lines):
        tokens = line.plain.split()
        before = lines[max(0, index - PAGE_TURN_LINES) : index]
        if not any(earlier.page != line.page for earlier in before):
            before = before[-1:]
        hyphen_before = any(
            earlier.plain.rstrip().endswith("-") for earlier in before
        )
        if not hyphen_before or not tokens:
            continue
        tail = tokens[0].strip(WORD_EDGE_PUNCTUATION).lower()
        counts[tail] -= 1
        counts.subtract(chain_pairs(tail))
    for word, count in list(counts.items()):
        if count > 0:
            for pair in chain_pairs(word):
                counts[pair] -= count
    acronyms = set()
    for line in lines:
        for token in line.plain.split():
            parts = token.strip(WORD_EDGE_PUNCTUATION).split("-")
            if any(WORD_PART.match(part) for part in parts):
                acronyms.update(
                    part.lower() for part in parts if ACRONYM.match(part)
                )
    hyphenated, whole = set(), set()
    for word, count in counts.items():
        if count <= 0:
            continue
        if "-" not in word:
            whole.add(word)
        elif all(WORD_PART.match(part) for part in word.split("-")):
            hyphenated.add(word)
    return hyphenated, whole, acronyms


def wiktionary_titles(path: Path) -> set[str]:
    """Load the English Wiktionary page titles that hold a hyphen.

    Args:
        path: The gzipped title list of the dump (ns0).

    Returns:
        Each hyphenated title, as Wiktionary spells it.
    """
    with gzip.open(path, "rt", encoding="utf-8") as titles:
        return {line.strip() for line in titles if "-" in line}


def hunspell_rejects(words: set[str]) -> set[str]:
    """Ask Hunspell's en_US dictionary which words it does not know.

    A word passes in its capitalized form too: the dictionary lists a
    proper adjective only capitalized ('American'), and the corpus's words
    are lowercase ('american-born').

    Args:
        words: Single lowercase words, without hyphens.

    Returns:
        The words Hunspell rejects both as given and capitalized.
    """
    spellings = words | {word.capitalize() for word in words}
    result = subprocess.run(
        ["hunspell", "-d", "en_US", "-l"],
        input="\n".join(sorted(spellings)),
        capture_output=True,
        text=True,
        check=True,
    )
    misspelled = set(result.stdout.split())
    return {
        word
        for word in words
        if word in misspelled and word.capitalize() in misspelled
    }


def main() -> None:
    """Mine the corpus and print the compound list."""
    parser = argparse.ArgumentParser()
    parser.add_argument("courts", nargs="*", default=COURTS)
    parser.add_argument("--min-docs", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=10)
    parser.add_argument("--wiktionary", type=Path, required=True)
    args = parser.parse_args()
    paths = [
        str(path)
        for court in args.courts
        for path in sorted((Path(CORPUS_ROOT) / court).glob("*.pdf"))
    ]
    hyphenated_papers: Counter[str] = Counter()
    whole_papers: Counter[str] = Counter()
    acronym_papers: Counter[str] = Counter()
    with Pool(args.jobs) as pool:
        for words in pool.imap_unordered(paper_words, paths, chunksize=4):
            if words:
                hyphenated_papers.update(words[0])
                whole_papers.update(words[1])
                acronym_papers.update(words[2])
    candidates = {
        word
        for word, papers in hyphenated_papers.items()
        if papers >= args.min_docs
        and papers > whole_papers[word.replace("-", "")]
    }
    titles = wiktionary_titles(args.wiktionary)
    acronyms = {
        acronym
        for acronym, papers in acronym_papers.items()
        if papers >= args.min_docs
    }
    rejected = (
        hunspell_rejects(
            {part for word in candidates for part in word.split("-")},
        )
        - acronyms
    )

    def vouched(word: str) -> bool:
        """Tell whether the dictionaries vouch for ``word``.

        Args:
            word: A candidate hyphenated word.

        Returns:
            True when Wiktionary has the word, or when every part is a
            Hunspell word, an acronym the corpus prints ('fda' in
            'fda-approved') or, before the last part, a prefix Wiktionary
            lists ('pre-' in 'pre-petition').
        """
        if word in titles:
            return True
        *heads, last = word.split("-")
        heads_known = all(
            part not in rejected or f"{part}-" in titles for part in heads
        )
        return heads_known and last not in rejected

    keep = sorted(word for word in candidates if vouched(word))
    print(
        f"{len(keep)} compounds of {len(candidates)} candidates from "
        f"{len(paths)} papers",
        file=sys.stderr,
    )
    print(
        "# Hyphenated words the SCOTUS + circuit corpus prints mid-line in"
        " at least 3\n# papers, more often than whole, and that English"
        " Wiktionary lists or whose\n# every part Hunspell en_US accepts"
        " (or is a prefix or an acronym).\n#"
        " Chains are listed whole ('rent-a-car').\n# Consulted only when a"
        " paper never prints the word either way (see hyphens.py).\n#"
        " Regenerate: see scripts/mine_hyphen_compounds.py",
    )
    print("\n".join(keep))


if __name__ == "__main__":
    main()
