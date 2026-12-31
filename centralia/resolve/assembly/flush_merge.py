"""Rejoin the paragraphs of a writing that a page turn split in two.

`flush_merge` is the entry point. The words say whether a block continues the
paragraph before it (`_is_same_paragraph`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from centralia import model
from centralia.audit import strip_tags
from centralia.resolve.assembly.emphasis import fold_broken_emphasis
from centralia.resolve.hyphens import mend

if TYPE_CHECKING:
    from collections.abc import Collection

    Prose = model.Paragraph | model.Blockquote


def flush_merge(
    blocks: list,
    word_counts: Collection[str] | None,
) -> list:
    """Rejoin the paragraphs a page break split in two.

    A paragraph continues onto the next page when its first half ends
    mid-sentence (no closing '.', '!', '?', ':', ';' or closing quote) and
    its second half opens lowercase: one thought, two sheets. The second
    half may come back as a blockquote, because an indented body rail reads
    as a quote; a real quote never opens lowercase mid-sentence, so it is
    rejoined too.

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
            'held that' + 'The statute ...'       -> kept apart

        A third block from page 2 that also continues the sentence is
        joined with a space and no second marker.
    """
    merged_blocks: list = []
    previous_page = 0
    for block in blocks:
        if merged_blocks and _is_same_paragraph(
            merged_blocks[-1],
            block,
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
    continuation: Prose,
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
        One paragraph with both texts.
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
    return model.Paragraph(
        text=joined_text,
        prov=model.Prov(
            page=paragraph.prov.page,
            line_ids=(*paragraph.prov.line_ids, *continuation.prov.line_ids),
        ),
    )


def _is_same_paragraph(paragraph: object, next_block: object) -> bool:
    """Tell whether a block continues the paragraph before it.

    Args:
        paragraph: The last block merged so far.
        next_block: The block after it.

    Returns:
        True when ``paragraph`` ends mid-sentence and ``next_block`` is
        prose opening lowercase.
    """
    prose_types = (model.Paragraph, model.Blockquote)
    sentence_end_marks = tuple('.!?:;"\u201d\u2019')
    if not isinstance(paragraph, model.Paragraph):
        return False
    if not isinstance(next_block, prose_types) or not next_block.text:
        return False
    paragraph_text = strip_tags(paragraph.text).rstrip()
    next_text = strip_tags(next_block.text).lstrip()
    return (
        bool(paragraph_text)
        and not paragraph_text.endswith(sentence_end_marks)
        and next_text[:1].islower()
    )
