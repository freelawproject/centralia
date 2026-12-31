"""Rejoin the paragraphs of a writing that a page turn split in two.

`flush_merge` is the entry point. Two signs say that a block continues the
paragraph before it (`_is_same_paragraph`): its words and, for a court that
indents its paragraphs, the page's own setting (`_is_set_as_runover`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from centralia import model
from centralia.audit import strip_tags
from centralia.resolve.assembly.emphasis import fold_broken_emphasis
from centralia.resolve.hyphens import mend

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping

    from centralia.geometry import DocGeometry
    from centralia.pdfio.model import Line

    Prose = model.Paragraph | model.Blockquote


def flush_merge(
    blocks: list,
    word_counts: Collection[str] | None,
    lines_by_id: Mapping[int, Line],
    page_geometry: DocGeometry | None = None,
) -> list:
    """Rejoin the paragraphs a page break split in two.

    A paragraph continues onto the next page when its first half ends
    mid-sentence (no closing '.', '!', '?', ':', ';' or closing quote) and
    its second half opens lowercase: one thought, two sheets. The second
    half may come back as a blockquote, because an indented body rail reads
    as a quote; a real quote never opens lowercase mid-sentence, so it is
    rejoined too.

    Words alone miss the second half that opens on a capital, a digit or a
    quote mark ('568' / 'U. S. 519'), so a court that declares
    `indented_paragraphs` is also read by its setting: see
    `_is_set_as_runover`.

    The merged paragraph keeps its FIRST page in ``prov`` (it starts there,
    and that is what ``data-pg`` should say), so the page the paragraph's
    TAIL sits on is tracked apart from it. Compared against ``prov.page``
    instead, every further block of the new page re-reported the same turn:
    fla/kaczmar merged eight blocks off page 88 onto a paragraph opening on
    87 and printed '88' eight times, welded into the prose.

    Args:
        blocks: A writing's blocks, in reading order.
        word_counts: The document's vocabulary (`geometry.learn_vocabulary`),
            the evidence for each line-end hyphen; None when unknown.
        lines_by_id: The writing's lines, by `Line.id`.
        page_geometry: The document's measured rail and right edge, given
            only for a court that indents every paragraph. None reads the
            words alone.

    Returns:
        The blocks, each split paragraph rejoined into one.

    Examples:
        Page 1 ends a paragraph, page 2 opens the next block::

            'The court held that the' + 'statute applies.'
            -> 'The court held that the <pagenumber value="2"/>
            statute applies.'

            'the ac-' + 'tivity was lawful.'
            -> 'the ac<pagenumber value="2"/>tivity was lawful.'

            '<em>v. Da-</em>' + '<em>vis</em>, 130 F.'
            -> '<em>v. Da<pagenumber value="2"/>vis</em>, 130 F.'

            'It is affirmed.' + 'and costs ...'   -> kept apart
            'held that' + 'The statute ...'       -> kept apart, unless the
            page sets the second half flush

        A third block from page 2 that also continues the sentence is
        joined with a space and no second marker.
    """
    merged_blocks: list = []
    previous_page = 0
    for block in blocks:
        if merged_blocks and _is_same_paragraph(
            merged_blocks[-1],
            block,
            lines_by_id,
            page_geometry,
        ):
            merged_blocks[-1] = _join_halves(
                merged_blocks[-1],
                block,
                word_counts,
                previous_page,
            )
        else:
            merged_blocks.append(block)
        previous_page = getattr(getattr(block, "prov", None), "page", 0)
    return merged_blocks


def _join_halves(
    paragraph: Prose,
    continuation: Prose | model.Heading,
    word_counts: Collection[str] | None,
    paragraph_last_page: int,
) -> Prose:
    """Join a block onto the paragraph it continues.

    The turn happens inside the sentence, so a ``<pagenumber>`` marker is
    placed at the seam. It takes a space on BOTH sides: welded to the next
    word it printed 'respective plans 5of reorganization', where v1 sets
    '... plans 5 of ...' (bap1 banco_popular, and ~62k times across the
    corpus). A seam on a line-end hyphen is mended by `hyphens.mend`, the
    marker sitting at the break; an emphasized word broken there is folded
    back into one run first ('<em>Da-</em>' / '<em>vis</em>'), as
    `assemble._join` does within a paragraph.

    Args:
        paragraph: The paragraph so far.
        continuation: The block that continues it.
        word_counts: The document's vocabulary; None when unknown.
        paragraph_last_page: The page ``paragraph`` ends on.

    Returns:
        One block with both texts. It is a quotation only when both halves
        were read as one.
    """
    page_marker = ""
    if continuation.prov.page != paragraph_last_page:
        page_marker = f'<pagenumber value="{continuation.prov.page}"/>'
    first_half, second_half = fold_broken_emphasis(
        paragraph.text.rstrip(),
        continuation.text.lstrip(),
    )
    joined_text = mend(first_half, second_half, word_counts, page_marker)
    if joined_text is None:
        pieces = (first_half, page_marker, second_half)
        joined_text = " ".join(piece for piece in pieces if piece)
    is_quotation = all(
        isinstance(half, model.Blockquote)
        for half in (paragraph, continuation)
    )
    joined_type = model.Blockquote if is_quotation else model.Paragraph
    return joined_type(
        text=joined_text,
        prov=model.Prov(
            page=paragraph.prov.page,
            line_ids=(*paragraph.prov.line_ids, *continuation.prov.line_ids),
        ),
    )


def _is_same_paragraph(
    paragraph: object,
    next_block: object,
    lines_by_id: Mapping[int, Line],
    page_geometry: DocGeometry | None,
) -> bool:
    """Tell whether a block continues the paragraph before it.

    Args:
        paragraph: The last block merged so far.
        next_block: The block after it.
        lines_by_id: The writing's lines, by `Line.id`.
        page_geometry: The document's geometry; None to read the words
            alone.

    Returns:
        True when both are prose and either the words or the page's setting
        show one paragraph. A heading joins only by its setting, and only
        onto an unfinished sentence: '604' / 'U. S. ___ (2024).' has no
        lowercase letter and reads as a heading, and no heading ends a
        sentence.
    """
    prose_types = (model.Paragraph, model.Blockquote)
    sentence_end_marks = tuple('.!?:;"\u201d\u2019')
    if not isinstance(paragraph, prose_types):
        return False
    if not isinstance(next_block, (*prose_types, model.Heading)):
        return False
    if not next_block.text:
        return False
    paragraph_text = strip_tags(paragraph.text).rstrip()
    ends_mid_sentence = paragraph_text != "" and not paragraph_text.endswith(
        sentence_end_marks,
    )
    opens_lowercase = strip_tags(next_block.text).lstrip()[:1].islower()
    is_runover = page_geometry is not None and _is_set_as_runover(
        paragraph,
        next_block,
        lines_by_id,
        page_geometry,
    )
    if isinstance(next_block, model.Heading):
        return is_runover and ends_mid_sentence
    if is_runover:
        return True
    return (
        isinstance(paragraph, model.Paragraph)
        and ends_mid_sentence
        and opens_lowercase
    )


def _is_set_as_runover(
    paragraph: Prose,
    next_block: Prose | model.Heading,
    lines_by_id: Mapping[int, Line],
    page_geometry: DocGeometry,
) -> bool:
    """Tell whether the page sets a block as the runover of a paragraph.

    A justified court fills every line of a paragraph but the last, and
    indents the first. So the text at the top of a page runs on when it is
    set at the edge the paragraph before it runs over to, under a last line
    with no room left for its first word.

    Args:
        paragraph: The last block merged so far.
        next_block: The block after it.
        lines_by_id: The writing's lines, by `Line.id`.
        page_geometry: The document's measured rail and right edge.

    Returns:
        True when a page turn separates the two and the setting shows one
        paragraph.
    """
    paragraph_lines, next_lines = (
        [
            lines_by_id[line_id]
            for line_id in block.prov.line_ids
            if line_id in lines_by_id
        ]
        for block in (paragraph, next_block)
    )
    if not paragraph_lines or not next_lines:
        return False
    if next_lines[0].page <= paragraph_lines[-1].page:
        return False
    next_row = _find_row(next_lines[0], next_lines)
    opening_piece = min(next_row, key=lambda piece: piece.x0)
    return _starts_at_runover_edge(
        opening_piece,
        paragraph_lines,
        page_geometry,
    ) and _fills_last_row(paragraph_lines, opening_piece, page_geometry)


def _starts_at_runover_edge(
    opening_piece: Line,
    paragraph_lines: list[Line],
    page_geometry: DocGeometry,
) -> bool:
    """Tell whether a row starts at the edge a paragraph's lines wrap to.

    The paragraph's first row shows its indent, or a hanging item's mark, so
    it is left out. A one-line paragraph shows nothing else, and wraps to
    the rail.

    Args:
        opening_piece: The leftmost piece of the row.
        paragraph_lines: The paragraph's lines, in reading order.
        page_geometry: The document's measured rail.

    Returns:
        True when the row starts at that edge, give or take a few points.
    """
    left_edge_tolerance = 5.0  # under half of scotus's 11pt indent
    first_line = paragraph_lines[0]
    first_row = _find_row(first_line, paragraph_lines)
    runover_edge = min(
        (line.x0 for line in paragraph_lines if line not in first_row),
        default=min(first_line.x0, page_geometry.body_x0),
    )
    return abs(opening_piece.x0 - runover_edge) <= left_edge_tolerance


def _fills_last_row(
    paragraph_lines: list[Line],
    opening_piece: Line,
    page_geometry: DocGeometry,
) -> bool:
    """Tell whether a paragraph's last row had no room for the next word.

    The word's width is estimated: its share of its line's characters.

    Args:
        paragraph_lines: The paragraph's lines, in reading order.
        opening_piece: The line that opens on the next word.
        page_geometry: The document's measured right edge.

    Returns:
        True when the row reaches the right edge, or stops short of it by
        less than the word needs.
    """
    right_edge_tolerance = 6.0  # a justified line ends this close
    last_row = _find_row(paragraph_lines[-1], paragraph_lines)
    room_left = page_geometry.right_x1 - max(piece.x1 for piece in last_row)
    opening_text = opening_piece.plain.strip()
    next_word = opening_text.split(maxsplit=1)[0]
    word_width = opening_piece.width * len(next_word) / len(opening_text)
    return room_left <= max(right_edge_tolerance, word_width)


def _find_row(line: Line, block_lines: list[Line]) -> list[Line]:
    """Find the pieces of the visual row a line belongs to.

    Args:
        line: One piece of the row.
        block_lines: The lines of its block.

    Returns:
        Every line of the block on that row, ``line`` included.
    """
    same_row_tolerance = 2.0  # points between the tops of its pieces
    return [
        piece
        for piece in block_lines
        if piece.page == line.page
        and abs(piece.top - line.top) < same_row_tolerance
    ]
