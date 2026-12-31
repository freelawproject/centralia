"""Mend inline markup that a line end or page turn cuts in two."""

from __future__ import annotations

import re


def fold_broken_emphasis(previous: str, text: str) -> tuple[str, str]:
    """Fold an emphasized word broken at a line end back into one run.

    The broken word closes its run on the hyphen and reopens it on the next
    line or page. Folding the pair leaves the hyphen at the end of
    `previous`, so the break is seen and the word mended like any other.

    Args:
        previous: The joined markup so far.
        text: The next line's markup.

    Returns:
        `previous` and `text`, without the closing and reopening tags when
        they fold; unchanged otherwise.

    Examples:
        >>> fold_broken_emphasis("Kateland R. Jack-</em>", "<em>son, </em>")
        ('Kateland R. Jack-', 'son, </em>')
        >>> fold_broken_emphasis("<em>v. Da-</em>", "<em>vis</em>, 130 F.")
        ('<em>v. Da-', 'vis</em>, 130 F.')
        >>> fold_broken_emphasis("the <em>pre-</em>", "and post-trial")
        ('the <em>pre-</em>', 'and post-trial')
    """
    broken_emphasis = re.compile(r"-</(em|i|b|strong|u)>$")
    closing = broken_emphasis.search(previous)
    if closing is None:
        return previous, text
    opening = f"<{closing.group(1)}>"
    if not text.startswith(opening):
        return previous, text
    return previous[: closing.start() + 1], text[len(opening) :]
