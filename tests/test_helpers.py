from unittest.mock import patch

from tools import helpers


def test_refresh_cache_cli_calls_refresh_and_upload():
    with patch("tools.helpers.autocomplete.refresh_and_upload_cache") as mock_refresh:
        exit_code = helpers.main(["--refresh-cache"])

    assert exit_code == 0
    mock_refresh.assert_called_once_with()
