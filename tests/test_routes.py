from unittest.mock import MagicMock, patch

import pytest

from content_generator import gcs_utils
from main import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_generate_requires_header(client):
    resp = client.get("/_generate?type=date_profile")
    assert resp.status_code == 403


def test_generate_rejects_invalid_type(client):
    resp = client.get("/_generate?type=invalid", headers={"X-Button-Callback": "true"})
    assert resp.status_code == 400


def test_generate_returns_content_for_valid_request(client):
    expected = {"html": "<p>hi</p>", "template": "date_profile1.md"}
    with patch("main.autocomplete.generate_letter", return_value=expected):
        resp = client.get(
            "/_generate?type=date_profile",
            headers={"X-Button-Callback": "true"},
        )
    assert resp.status_code == 200
    assert resp.get_json() == expected


def test_refresh_requires_cron_header(client):
    resp = client.get("/_refresh")
    assert resp.status_code == 403


def test_refresh_triggers_cache_update(client):
    with patch("main.autocomplete.refresh_and_upload_cache") as mock_refresh:
        resp = client.get("/_refresh", headers={"X-Appengine-Cron": "true"})
    assert resp.status_code == 200
    mock_refresh.assert_called_once()


def test_upload_autocomplete_cache_rejects_empty():
    with pytest.raises(ValueError):
        gcs_utils.upload_autocomplete_cache({})


def test_upload_autocomplete_cache_uses_blob_and_json_content_type(monkeypatch):
    monkeypatch.setenv("GCS_BUCKET", "my-bucket")
    monkeypatch.setenv("GCS_CACHE_FILE", "cache.json")

    mock_client = MagicMock()
    mock_bucket = mock_client.bucket.return_value
    mock_bucket.name = "my-bucket"
    mock_blob = mock_bucket.blob.return_value
    mock_blob.name = "cache.json"

    with patch("content_generator.gcs_utils.storage.Client", return_value=mock_client):
        gcs_utils.upload_autocomplete_cache({"hello": ["world"]})

    mock_client.bucket.assert_called_once_with("my-bucket")
    mock_bucket.blob.assert_called_once_with("cache.json")
    mock_blob.upload_from_string.assert_called_once_with(
        '{"hello": ["world"]}', content_type="application/json"
    )
