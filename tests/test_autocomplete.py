from unittest.mock import patch

import pytest

# Mock the global call to read cache from Cloud Storage before importing the module
with patch(
    "content_generator.gcs_utils.get_cached_autocomplete_suggestions"
):
    from content_generator import autocomplete


def test_get_autocomplete_suggestions():
    """Test autocomplete suggestions are queried with a whitespace appended to the prefix."""
    query_strings = ["I love to", "How to cook"]

    with patch("requests.get") as mock_get:
        mock_get.return_value.json.return_value = ["", ["suggestion1", "suggestion2"]]
        result = autocomplete.get_autocomplete_suggestions(query_strings)

        for call in mock_get.call_args_list:
            params = call[1]["params"]
            assert params["q"].endswith(" ")
            assert params["q"].strip() in query_strings

    assert result == {
        "I love to": ["suggestion1", "suggestion2"],
        "How to cook": ["suggestion1", "suggestion2"],
    }


def test_fill_template_replaces_inline_markers(tmp_path):
    """Inline [query|rest] markers are replaced with autocomplete suggestions."""
    template_path = tmp_path / "template.md"
    template_path.write_text(
        "This is a sample with [prefix1|blank1] and [prefix2|blank2]."
    )
    cache = {
        "prefix1": ["suggestion1"],
        "prefix2": ["suggestion2"],
    }

    with patch("content_generator.autocomplete.autocomplete_cache", cache):
        result = autocomplete.fill_template(template_path, splice_percentage=1.0)

    assert result == "This is a sample with **suggestion1** and **suggestion2**."


def test_fill_template_zero_splice_keeps_plain_text(tmp_path):
    template_path = tmp_path / "template.md"
    template_path.write_text("I need [what will|make|me happy] today.")

    with patch("content_generator.autocomplete.autocomplete_cache", {}):
        result = autocomplete.fill_template(template_path, splice_percentage=0.0)

    assert result == "I need what will make me happy today."


def test_splice_marker_returns_none_when_missing_or_unchanged():
    with patch("content_generator.autocomplete.autocomplete_cache", {}):
        assert autocomplete.splice_marker("missing|tail") is None
    with patch(
        "content_generator.autocomplete.autocomplete_cache",
        {"same phrase": ["same phrase"]},
    ):
        assert autocomplete.splice_marker("same phrase|tail") is None


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("you can't afford me", "You Can't Afford Me"),
        ("don`t stop", "Don`t Stop"),
    ],
)
def test_title_case_handles_apostrophes(raw, expected):
    assert autocomplete.title_case(raw) == expected
