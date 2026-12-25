import json
import os

from google.cloud import storage
from dotenv import load_dotenv


# Load default GCS bucket from .env
# Does not overwrite if already set.
load_dotenv(".dev.env")


def get_cached_autocomplete_suggestions():
	"""Fetch current autocomplete suggestion results from
    the Cloud Storage cache file.
    Return:
        dict: JSON object of autocomplete suggestions
    """
	client = storage.Client()
	bucket = client.bucket(os.environ["GCS_BUCKET"])
	blob = bucket.blob(os.environ["GCS_CACHE_FILE"])
	cache_string = blob.download_as_text()
	cache = json.loads(cache_string)

	return cache

def upload_autocomplete_cache(cache):
    """Upload new autocomplete cache to Cloud Storage.
    Replaces existing file.
    Args:
        cache (dict): JSON object of autocomplete suggestions to upload
    """
    if not cache:
        raise ValueError("Refusing to upload an empty autocomplete cache.")

    client = storage.Client()
    bucket = client.bucket(os.environ["GCS_BUCKET"])
    blob = bucket.blob(os.environ["GCS_CACHE_FILE"])
    print(f"Uploading to gs://{bucket.name}/{blob.name}")
    blob.upload_from_string(json.dumps(cache), content_type="application/json")
