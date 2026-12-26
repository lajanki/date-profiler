from unittest.mock import patch

import pytest
import requests

from content_generator import autocomplete


def test_get_autocomplete_suggestions_normalizes_keys_and_appends_space():
    """Queries append a trailing space and returned keys are lowercased."""
    query_strings = ["I love to", "How to cook"]

    with patch("content_generator.autocomplete.requests.Session") as mock_session_cls:
        mock_get = mock_session_cls.return_value.__enter__.return_value.get
        mock_get.return_value.json.return_value = ["", ["suggestion1", "suggestion2"]]
        result = autocomplete.get_autocomplete_suggestions(query_strings)

        mock_session_cls.assert_called_once_with()
        expected_queries = {q.lower() for q in query_strings}
        for call in mock_get.call_args_list:
            assert call.args[0] == autocomplete.SUGGEST_URL
            assert call.args[0].startswith("https://")
            params = call.kwargs["params"]
            assert params["q"].endswith(" ")
            assert params["q"].strip() in expected_queries
            assert call.kwargs["timeout"] == autocomplete.REQUEST_TIMEOUT_SECONDS

    assert result == {
        "i love to": ["suggestion1", "suggestion2"],
        "how to cook": ["suggestion1", "suggestion2"],
    }


def test_get_autocomplete_suggestions_skips_single_failure():
    """A single failing prefix is skipped rather than aborting the whole refresh."""
    def side_effect(*args, **kwargs):
        q = kwargs["params"]["q"]
        resp = type("Resp", (), {})()
        resp.raise_for_status = lambda: None
        if q == "bad ":
            raise requests.RequestException("boom")
        resp.json = lambda: [q, ["ok suggestion"]]
        return resp

    with patch("content_generator.autocomplete.requests.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value.get.side_effect = side_effect
        result = autocomplete.get_autocomplete_suggestions(
            ["bad", "good"], retries=0, backoff_seconds=0
        )

    assert result == {"good": ["ok suggestion"]}


def test_get_autocomplete_suggestions_raises_when_all_fail():
    with patch("content_generator.autocomplete.requests.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value.get.side_effect = (
            requests.RequestException("down")
        )
        with pytest.raises(RuntimeError):
            autocomplete.get_autocomplete_suggestions(
                ["only one"], retries=0, backoff_seconds=0
            )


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

    with patch("content_generator.autocomplete.get_autocomplete_cache", return_value=cache):
        result = autocomplete.fill_template(template_path, splice_percentage=1.0)

    assert result == "This is a sample with **suggestion1** and **suggestion2**."


def test_fill_template_zero_splice_keeps_plain_text(tmp_path):
    template_path = tmp_path / "template.md"
    template_path.write_text("I need [what will|make|me happy] today.")

    with patch("content_generator.autocomplete.get_autocomplete_cache", return_value={}):
        result = autocomplete.fill_template(template_path, splice_percentage=0.0)

    assert result == "I need what will make me happy today."


def test_splice_marker_preserves_internal_case():
    cache = {"i love": ["i love New York and I mean it"]}
    result = autocomplete.splice_marker("I love|cats", bold=False, cache=cache)
    assert result == "I love New York and I mean it"


def test_splice_marker_returns_none_when_missing_or_unchanged():
    assert autocomplete.splice_marker("missing|tail", cache={}) is None
    assert (
        autocomplete.splice_marker(
            "same phrase|tail", cache={"same phrase": ["same phrase"]}
        )
        is None
    )


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("you can't afford me", "You Can't Afford Me"),
        ("you can\u2019t afford me", "You Can\u2019t Afford Me"),
        ("don`t stop", "Don`t Stop"),
    ],
)
def test_title_case_handles_apostrophes(raw, expected):
    assert autocomplete.title_case(raw) == expected


def test_generate_name_falls_back_on_error():
    with patch(
        "content_generator.autocomplete.requests.get",
        side_effect=requests.RequestException("offline"),
    ):
        name = autocomplete.generate_name(first_only=True)
    assert name in autocomplete.FALLBACK_FIRST_NAMES


def test_generate_letter_rejects_unknown_type():
    with pytest.raises(ValueError):
        autocomplete.generate_letter("unknown")


def test_get_autocomplete_cache_lazy_loads_and_respects_ttl():
    autocomplete._autocomplete_cache = None
    autocomplete._cache_loaded_at = 0.0

    with (
        patch(
            "content_generator.gcs_utils.get_cached_autocomplete_suggestions",
            side_effect=[{"Hello": ["world"]}, {"Hello": ["again"]}],
        ) as mock_fetch,
        patch(
            "content_generator.autocomplete.time.monotonic",
            side_effect=[100.0, 200.0, 100.0 + autocomplete.CACHE_TTL_SECONDS + 1],
        ),
    ):
        assert autocomplete.get_autocomplete_cache() == {"hello": ["world"]}
        assert autocomplete.get_autocomplete_cache() == {"hello": ["world"]}
        assert autocomplete.get_autocomplete_cache() == {"hello": ["again"]}
        assert mock_fetch.call_count == 2
