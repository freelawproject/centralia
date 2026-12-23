"""Inline-markup passthrough: the model's marked-up strings -> review HTML.

The vocabulary (<em> <strong> <u> <footnotemark> <pagenumber/> <centered>
<flushright>) passes through with only presentation rewrites; literal text is
already XML-escaped by the extractor.
"""

from __future__ import annotations

import re

_PAGENUM = re.compile(r'<pagenumber value="([^"]*)"\s*/>')
_FNMARK = re.compile(r"<footnotemark>([^<]*)</footnotemark>")
# A page marker INSIDE a word: a word the page hyphenated across the turn
# ('fo-' / 'rum'). The marker moves past the rest of the word.
_PAGENUM_IN_WORD = re.compile(r'(?<=[^\s>])(<pagenumber value="[^"]*"\s*/>)([^\s<]+)')
# A page marker BETWEEN words, with the spaces around it.
_PAGENUM_SPACED = re.compile(r' *(<pagenumber value="[^"]*"\s*/>) +| +(<pagenumber value="[^"]*"\s*/>)')


def footnote_slug(label: str) -> str:
    """An id-safe fragment for a footnote label, the SAME from both ends.

    A mark and its note only ever see the label — '7', '*', a dagger — so
    the slug has to be derivable from the label alone or the two sides
    cannot agree on an anchor. Alphanumeric labels pass through; a symbol
    becomes its codepoints ('*' -> 'u42'), which is stable, id-safe, and
    never collides with a printed number.
    """
    cleaned = "".join(ch for ch in (label or "") if ch.isalnum())
    return cleaned or "u" + "-".join(str(ord(ch)) for ch in label or "?")


def mark_slugs(markups: list[str]) -> set[str]:
    """Every footnote mark set in these strings, as slugs.

    This is how a note body knows whether its back-link has somewhere to
    land: a note whose reference was never printed (or never read) gets a
    plain label instead of a link to nowhere.
    """
    out: set[str] = set()
    for markup in markups:
        for label in _FNMARK.findall(markup or ""):
            out.add(footnote_slug(label))
    return out


def page_number(page: int | str) -> str:
    """The marker for the start of a page: Harvard's `<page-number>`, empty.

    CourtListener's opinions.js already turns `<page-number label="677">`
    into a small linked '*677' with the number in the right margin, so the
    same element gets the same display (centralia#76). Harvard also prints
    '*677' inside the element. Here it stays empty: the label is an
    attribute, so an ingest that strips the tags never reads it as prose.
    """
    return f'<page-number citation-index="1" label="{page}"></page-number>'


def marked_pages(html: str) -> list[int]:
    """The pages marked in rendered HTML, in order."""
    return [int(p) for p in re.findall(r'<page-number [^>]*label="(\d+)"', html)]


def pages_marked(markup: str) -> list[int]:
    """The pages whose start is marked inside this string, in order."""
    return [int(p) for p in _PAGENUM.findall(markup or "") if p.isdigit()]


def inline_to_html(markup: str, fn_ns: str | None = None,
                   page_marks: bool = True) -> str:
    """The model's inline vocabulary as HTML.

    With ``fn_ns`` set, a footnote mark becomes a real anchor — an id on the
    mark and an href to its note — namespaced so that several writings on
    one page, each restarting its notes at 1, cannot collide. Without it,
    the mark stays the inert review-page <sup>, whose linking the viewer
    does not need.

    THE PAGE LABEL IS AN ATTRIBUTE, NOT TEXT. An ingest that strips the
    tags read '§3 of 4 the FAA', and the phrase search missed it
    (freelawproject/courtlistener#8455). The marker is empty, see
    `page_number`. It touches the word that starts the page, with one space
    before it, as Harvard's does. A marker inside a word the page hyphenated
    across the turn moves past that word, so that stripped, the words are
    left as the court wrote them.

    ``page_marks=False`` drops the markers: a footnote running onto the next
    page would mark a page the body text already marks.
    """
    s = markup or ""
    s = _PAGENUM_IN_WORD.sub(r"\2\1", s)
    s = _PAGENUM_SPACED.sub(lambda mo: f" {mo.group(1) or mo.group(2)}", s)
    s = _PAGENUM.sub(
        lambda mo: page_number(mo.group(1)) if page_marks else "", s)
    if fn_ns:
        s = _FNMARK.sub(
            lambda mo: (
                f'<sup class="fnmark" id="ref-{fn_ns}-'
                f'{footnote_slug(mo.group(1))}">'
                f'<a href="#fn-{fn_ns}-{footnote_slug(mo.group(1))}">'
                f"{mo.group(1)}</a></sup>"),
            s)
    else:
        s = _FNMARK.sub(lambda mo: f'<sup class="fnmark">{mo.group(1)}</sup>', s)
    s = s.replace("<centered>", '<span class="ctr">').replace("</centered>", "</span>")
    s = s.replace("<flushright>", '<span class="fr">').replace("</flushright>", "</span>")
    return s
