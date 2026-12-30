"""Unit tests for `centralia.render.inline.relabel_pages`: one per path.

The page turns are real ones, from the preliminary print of Tyler v.
Hennepin County, 598 U. S. 631. Its cover is PDF page 1 and the case opens
on PDF page 2, so PDF page 9 is page 638 of the U. S. Reports.
"""

from __future__ import annotations

import pytest

from centralia.render.inline import page_number, relabel_pages

TYLER = {9: 638, 10: 639, 18: 647}


class TestRelabelMarkers:
    """`relabel_pages` rewrites the number in a page marker."""

    def test_relabels_a_marker_in_the_model_vocabulary(self) -> None:
        """'impose interest and' / 'late fees' turns onto page 638."""
        markup = 'impose interest and <pagenumber value="9"/> late fees.'
        assert relabel_pages(markup, TYLER) == (
            'impose interest and <pagenumber value="638"/> late fees.'
        )

    def test_relabels_a_rendered_marker(self) -> None:
        """The same turn, as `page_number` writes it for an ingest."""
        html = f"impose interest and {page_number(9)}late fees."
        assert relabel_pages(html, TYLER) == (
            f"impose interest and {page_number(638)}late fees."
        )

    def test_relabels_every_marker_in_a_string(self) -> None:
        """Each marker of a text over two page turns gets its own number."""
        html = f"interest and {page_number(9)}late fees; her {page_number(10)}"
        assert relabel_pages(html, TYLER) == (
            f"interest and {page_number(638)}late fees; her {page_number(639)}"
        )

    def test_changes_only_the_marker(self) -> None:
        """The block's `data-pg` stays a PDF page, and so does the text."""
        html = f'<p data-pg="9">{page_number(9)}late fees on page 9</p>'
        assert relabel_pages(html, TYLER) == (
            f'<p data-pg="9">{page_number(638)}late fees on page 9</p>'
        )


class TestRemoveUnknownPages:
    """`relabel_pages` removes a marker whose page is not in the table."""

    def test_removes_only_the_unknown_marker(self) -> None:
        """Page 9 is in the table and page 11 is not."""
        html = f"{page_number(9)}late fees and {page_number(11)}more"
        assert relabel_pages(html, TYLER) == (
            f"{page_number(638)}late fees and more"
        )

    def test_leaves_a_word_broken_at_the_turn_whole(self) -> None:
        """'property taxes is it-' / 'self sufficient', with no table."""
        markup = 'taxes is it-<pagenumber value="18"/>self sufficient'
        assert relabel_pages(markup, {}) == "taxes is it-self sufficient"


class TestWalkReading:
    """`relabel_pages` reaches the strings inside what `read` returns."""

    def test_relabels_nested_lists_and_dicts(self) -> None:
        """The shape of `reading['sections']`: a dict, a dict, a list."""
        sections = {"syllabus": {"html": [page_number(9), "No marker."]}}
        assert relabel_pages(sections, TYLER) == {
            "syllabus": {"html": [page_number(638), "No marker."]},
        }

    def test_leaves_the_value_it_was_given_unchanged(self) -> None:
        """The result is a copy: the original keeps its PDF pages."""
        writings = [{"html": page_number(9)}]
        relabel_pages(writings, TYLER)
        assert writings == [{"html": page_number(9)}]

    @pytest.mark.parametrize("value", [9, 0.5, True, None, "", [], {}])
    def test_leaves_a_value_without_markers_as_it_is(
        self,
        value: float | str | list | dict | None,
    ) -> None:
        """A number is data, never a page to relabel: `n_pages`, `order`."""
        assert relabel_pages(value, TYLER) == value
