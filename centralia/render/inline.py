"""Inline-markup passthrough: the model's marked-up strings -> review HTML.

The vocabulary (<em> <strong> <u> <footnotemark> <pagenumber/> <centered>
<flushright>) passes through with only presentation rewrites; literal text is
already XML-escaped by the extractor.
"""

from __future__ import annotations

import re

# Any part of what `centralia.read` returns, down to a single string.
type ReadValue = (
    str | int | float | list[ReadValue] | dict[str, ReadValue] | None
)

PAGE_MARKER = re.compile(r'<pagenumber value="([^"]*)"\s*/>')
FOOTNOTE_MARK = re.compile(r"<footnotemark>([^<]*)</footnotemark>")
# A page marker INSIDE a word: a word the page hyphenated across the turn
# ('fo-' / 'rum'). The marker moves past the rest of the word.
PAGE_MARKER_INSIDE_WORD = re.compile(
    r'(?<=[^\s>])(<pagenumber value="[^"]*"\s*/>)([^\s<]+)',
)
# A page marker BETWEEN words, with the spaces around it.
PAGE_MARKER_BETWEEN_WORDS = re.compile(
    r' *(<pagenumber value="[^"]*"\s*/>) +| +(<pagenumber value="[^"]*"\s*/>)',
)
# The marker `page_number` writes.
RENDERED_PAGE_MARKER = re.compile(r'<page-number [^>]*label="(\d+)"')
# A whole marker, rendered or still in the model's vocabulary.
ANY_PAGE_MARKER = re.compile(
    r'(<pagenumber value=")(\d+)("\s*/>)'
    r'|(<page-number [^>]*label=")(\d+)("></page-number>)',
)


def footnote_slug(label: str) -> str:
    """Turn a footnote label into an id-safe fragment.

    A mark and its note only ever see the label — '7', '*', a dagger — so
    the slug has to be derivable from the label alone or the two sides
    cannot agree on an anchor. Alphanumeric labels pass through; a symbol
    becomes its codepoints ('*' -> 'u42'), which is stable, id-safe, and
    never collides with a printed number.

    Args:
        label: The footnote label as printed.

    Returns:
        The slug, the same for the mark and for its note.

    Examples:
        >>> footnote_slug("7")
        '7'
        >>> footnote_slug("*")
        'u42'
        >>> footnote_slug("**")
        'u42-42'
    """
    cleaned = "".join(
        character for character in (label or "") if character.isalnum()
    )
    if cleaned:
        return cleaned
    return "u" + "-".join(str(ord(character)) for character in label or "?")


def mark_slugs(markups: list[str]) -> set[str]:
    """Collect every footnote mark set in these strings.

    This is how a note body knows whether its back-link has somewhere to
    land: a note whose reference was never printed (or never read) gets a
    plain label instead of a link to nowhere.

    Args:
        markups: Strings in the model's inline vocabulary.

    Returns:
        The slugs of the marks found.
    """
    return {
        footnote_slug(label)
        for markup in markups
        for label in FOOTNOTE_MARK.findall(markup or "")
    }


def page_number(page: int | str) -> str:
    """Write the marker for the start of a page.

    It is Harvard's `<page-number>`, empty. CourtListener's opinions.js
    already turns `<page-number label="677">` into a small linked '*677'
    with the number in the right margin, so the same element gets the same
    display (centralia#76). Harvard also prints '*677' inside the element.
    Here it stays empty: the label is an attribute, so an ingest that strips
    the tags never reads it as prose.

    Args:
        page: The page that starts here.

    Returns:
        The marker as HTML.
    """
    return f'<page-number citation-index="1" label="{page}"></page-number>'


def pages_in_html(html: str) -> list[int]:
    """List the pages marked in rendered HTML.

    Args:
        html: HTML holding `page_number` markers.

    Returns:
        The page numbers, in order.
    """
    return [int(page) for page in RENDERED_PAGE_MARKER.findall(html)]


def relabel_pages(
    value: ReadValue,
    page_labels: dict[int, int],
) -> ReadValue:
    """Show the page a citation uses in every page marker.

    `read` calls it last, on its finished result. The renderers know nothing
    of it: they work in PDF pages, which decide where a page is marked.

    Args:
        value: A string, or the dicts and lists that hold it; a number or
            None has no markers. The markers can be rendered or in the
            model's vocabulary.
        page_labels: The page to show for each PDF page (see
            `m.Meta.page_labels`).

    Returns:
        The value with its markers relabeled. A marker whose page is
        unknown is removed: a PDF page in its place would look citable.

    Examples:
        >>> relabel_pages(['of <pagenumber value="6"/> the'], {6: 635})
        ['of <pagenumber value="635"/> the']
        >>> relabel_pages(page_number(6) + "The", {})
        'The'
    """

    def relabel(match: re.Match[str]) -> str:
        """Write the marker with its new number, or '' if it is unknown."""
        start, page, end = filter(None, match.groups())
        label = page_labels.get(int(page))
        return "" if label is None else f"{start}{label}{end}"

    if isinstance(value, str):
        return ANY_PAGE_MARKER.sub(relabel, value)
    if isinstance(value, dict):
        return {
            key: relabel_pages(item, page_labels)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [relabel_pages(item, page_labels) for item in value]
    return value


def pages_in_markup(markup: str) -> list[int]:
    """List the pages that start inside a string not rendered yet.

    Args:
        markup: A string in the model's inline vocabulary.

    Returns:
        The page numbers, in order, without labels that are not numbers.
    """
    return [
        int(page)
        for page in PAGE_MARKER.findall(markup or "")
        if page.isdigit()
    ]


def _footnote_mark(label: str, fn_ns: str | None) -> str:
    """Write a footnote mark.

    Args:
        label: The footnote label as printed.
        fn_ns: The writing's namespace, or None for a mark without a link.

    Returns:
        The mark as a `<sup>`, linked to its note when it has a namespace.

    Examples:
        >>> _footnote_mark("7", None)
        '<sup class="fnmark">7</sup>'
        >>> _footnote_mark("7", "o1")
        '<sup class="fnmark" id="ref-o1-7"><a href="#fn-o1-7">7</a></sup>'
        >>> _footnote_mark("*", "o1")
        '<sup class="fnmark" id="ref-o1-u42"><a href="#fn-o1-u42">*</a></sup>'
    """
    if not fn_ns:
        return f'<sup class="fnmark">{label}</sup>'
    slug = footnote_slug(label)
    return (
        f'<sup class="fnmark" id="ref-{fn_ns}-{slug}">'
        f'<a href="#fn-{fn_ns}-{slug}">{label}</a></sup>'
    )


def inline_to_html(
    markup: str,
    fn_ns: str | None = None,
    *,
    page_marks: bool = True,
) -> str:
    """Render the model's inline vocabulary as HTML.

    THE PAGE LABEL IS AN ATTRIBUTE, NOT TEXT. An ingest that strips the
    tags read '§3 of 4 the FAA', and the phrase search missed it
    (freelawproject/courtlistener#8455). The marker is empty, see
    `page_number`. It touches the word that starts the page, with one space
    before it, as Harvard's does. A marker inside a word the page hyphenated
    across the turn moves past that word, so that stripped, the words are
    left as the court wrote them.

    Args:
        markup: A string in the model's inline vocabulary.
        fn_ns: Set, a footnote mark becomes a real anchor — an id on the
            mark and an href to its note — namespaced so that several
            writings on one page, each restarting its notes at 1, cannot
            collide. Without it, the mark stays the inert review-page
            `<sup>`, whose linking the viewer does not need.
        page_marks: False drops the page markers: a footnote running onto
            the next page would mark a page the body text already marks.

    Returns:
        The string as HTML.
    """
    html = PAGE_MARKER_INSIDE_WORD.sub(r"\2\1", markup or "")
    html = PAGE_MARKER_BETWEEN_WORDS.sub(r" \1\2", html)
    html = PAGE_MARKER.sub(
        lambda match: page_number(match[1]) if page_marks else "",
        html,
    )
    html = FOOTNOTE_MARK.sub(
        lambda match: _footnote_mark(match[1], fn_ns), html
    )
    return (
        html.replace("<centered>", '<span class="ctr">')
        .replace("</centered>", "</span>")
        .replace("<flushright>", '<span class="fr">')
        .replace("</flushright>", "</span>")
    )
