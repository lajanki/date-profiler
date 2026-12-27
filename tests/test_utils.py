from unittest import mock

import pytest

from content_generator import utils


def test_keyword_cleanup():
    """Are selected keywords removed from list of keywords?"""
    suggestions = [
        "i feel you",
        "i feel you meaning",
        "can i get butter song",
        "funny gif bar stool",
        "girls only",
        "cupboard synonym",
    ]

    expected = [
        "i feel you",
        "can i get butter",
        "funny bar stool",
        "girls only",
        "cupboard",
    ]

    assert {utils.clean_autocomplete_suggestion(s) for s in suggestions} == set(expected)


def test_cleanup_extra_whitespace_preserves_question_mark():
    assert utils.cleanup_extra_whitespace("Really ? Yes ! Okay , fine .") == "Really? Yes! Okay, fine."


def test_marker_helpers():
    assert utils.marker_prefixes("what will|make|me happy") == [
        "what will",
        "what will make",
    ]
    assert utils.marker_prefixes("I am smart|") == ["I am smart"]
    assert utils.marker_plain("what will|make|me happy") == "what will make me happy"
    assert utils.plain_markers("Say [what will|make|me happy] now.") == "Say what will make me happy now."


@pytest.mark.parametrize(
    "text,should_fail",
    [
        ("Plain text without markers.", False),
        ("A [valid|marker] here.", False),
        ("Multi [cut|here|and there] works.", False),
        ("Empty tail [valid|] works.", False),
        ("Missing pipe [invalid].", True),
        ("Empty prefix [|tail].", True),
        ("Unclosed [marker|here.", True),
        ("Unmatched marker] here.", True),
        ("Nested [outer [inner|x]|y] marker.", True),
        ("Stray | outside marker.", True),
    ],
)
def test_validate_markers_in_text(text, should_fail):
    errors = utils.validate_markers_in_text(text)
    assert bool(errors) is should_fail


@pytest.fixture
def mock_filesystem(tmp_path):
    """Create mock templates and titles using inline [query|rest] markers."""
    tmp_data_dir = tmp_path / "data"
    love_letters_dir = tmp_data_dir / "love_letters" / "letters"
    date_profiles_dir = tmp_data_dir / "date_profiles" / "letters"
    titles_path = tmp_data_dir / "date_profiles" / "titles.txt"

    love_letters_dir.mkdir(parents=True)
    date_profiles_dir.mkdir(parents=True)

    (love_letters_dir / "letter1.md").write_text("One [prefix1|some data] and [prefix2|other data].")
    (date_profiles_dir / "profile1.md").write_text("Two [prefix3|data] and [prefix4|].")
    titles_path.write_text("[prefix5|stub]\nAll [prefix6|stub]\nAll the things\n")

    return tmp_path


def test_get_metadata_prefixes(mock_filesystem):
    """Are all prefixes from templates and titles returned lowercased?"""
    with mock.patch("content_generator.utils.BASE", mock_filesystem):
        prefixes = utils.get_metadata_prefixes(pattern="*")
        expected_prefixes = {"prefix1", "prefix2", "prefix3", "prefix4", "prefix5", "prefix6"}
        assert set(prefixes) == expected_prefixes


def test_all_repo_templates_have_valid_markers():
    """Validate every template file and title in the repository regardless of env pattern."""
    letters, profiles, titles_path = utils.get_template_files(pattern="*")
    assert letters, "Expected love letter templates"
    assert profiles, "Expected date profile templates"

    for path in letters + profiles + [titles_path]:
        errors = utils.validate_markers_in_text(path.read_text())
        assert not errors, f"Invalid markers in {path}: {errors}"
