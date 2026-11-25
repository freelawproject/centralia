"""Mine `centralia/resolve/hyphen_compounds.txt` from the corpus.

A two-part compound ('well-established', and each link of a chain such as
'case-by-case') is listed when it is printed hyphenated MID-LINE in at
least ``--min-docs`` papers, and in more papers than print it whole. Only
mid-line tokens count: a token ending a line in a hyphen is the very
signal being decided.

    uv run python scripts/mine_hyphen_compounds.py > centralia/resolve/hyphen_compounds.txt
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

from centralia.geometry import learn_vocabulary
from centralia.pdfio import build_pdf
from centralia.settings import CORPUS_ROOT

COURTS = ("scotus ca1 ca2 ca3 ca4 ca5 ca6 ca7 ca8 ca9 ca10 ca11 "
          "cadc cafc").split()
_PART = re.compile(r"^[a-z][a-z’']*$")


def _words(path: str) -> tuple[set[str], set[str]] | None:
    try:
        vocab = learn_vocabulary(build_pdf(path))
    except Exception:
        return None
    hyphened, whole = set(), set()
    for tok in vocab:
        if "-" not in tok:
            whole.add(tok)
            continue
        parts = tok.split("-")
        for a, b in zip(parts, parts[1:]):
            if _PART.match(a) and _PART.match(b):
                hyphened.add(f"{a}-{b}")
    return hyphened, whole


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("courts", nargs="*", default=COURTS)
    ap.add_argument("--min-docs", type=int, default=3)
    ap.add_argument("--jobs", type=int, default=10)
    args = ap.parse_args()
    paths = [str(p) for c in args.courts
             for p in sorted((Path(CORPUS_ROOT) / c).glob("*.pdf"))]
    df_h: Counter[str] = Counter()
    df_j: Counter[str] = Counter()
    with Pool(args.jobs) as pool:
        for r in pool.imap_unordered(_words, paths, chunksize=4):
            if r:
                df_h.update(r[0])
                df_j.update(r[1])
    keep = sorted(p for p, n in df_h.items()
                  if n >= args.min_docs and n > df_j[p.replace("-", "")])
    print(f"{len(keep)} compounds from {len(paths)} papers", file=sys.stderr)
    print("# Two-part compounds the SCOTUS + circuit corpus prints "
          "hyphenated mid-line\n# in at least 3 papers, and more often than "
          "whole. Consulted only when a\n# paper never prints the word either "
          "way (see hyphens.py).\n# Regenerate: uv run python "
          "scripts/mine_hyphen_compounds.py > "
          "centralia/resolve/hyphen_compounds.txt")
    print("\n".join(keep))


if __name__ == "__main__":
    main()
