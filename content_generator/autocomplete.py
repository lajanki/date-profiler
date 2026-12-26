# Fills date profile and love letter templates in data/ with random Google Search's autocomplete suggestions.


import logging
import random
import time
from pathlib import Path

import markdown
import requests
from bs4 import BeautifulSoup

from content_generator import utils, gcs_utils
from content_generator.env_config import FILE_ENUMERATE_PATTERN


logger = logging.getLogger(__name__)

SUGGEST_URL = "https://suggestqueries.google.com/complete/search"
NAME_GENERATOR_URL = "https://www.behindthename.com/random/random.php"
CACHE_TTL_SECONDS = 3600
REQUEST_TIMEOUT_SECONDS = 10
NAME_REQUEST_TIMEOUT_SECONDS = 5
FALLBACK_FIRST_NAMES = ("Alex", "Jordan", "Sam", "Taylor", "Morgan", "Casey")
FALLBACK_LAST_NAMES = ("Smith", "Lee", "Garcia", "Miller", "Patel", "Kim")

_autocomplete_cache = None
_cache_loaded_at = 0.0


def get_autocomplete_cache(force_refresh=False):
	"""Return the autocomplete cache, lazy-loading from GCS and refreshing after TTL."""
	global _autocomplete_cache, _cache_loaded_at

	now = time.monotonic()
	if (
		force_refresh
		or _autocomplete_cache is None
		or (now - _cache_loaded_at) >= CACHE_TTL_SECONDS
	):
		raw_cache = gcs_utils.get_cached_autocomplete_suggestions()
		_autocomplete_cache = {k.lower(): v for k, v in raw_cache.items()}
		_cache_loaded_at = now

	return _autocomplete_cache


def generate_letter(type_):
	"""Conveniance wrapper to fill_template: generates an autocompleted,
	randomly selected, date profile or love letter.
	Args:
		type_ (str): type of content to generate either "date_profile" or "love_letter"
	Returns:
		dict: a dictionary containing the generated content as html and the template file used.
	"""
	if type_ == "date_profile":
		profiles = list(Path(utils.BASE / "data/date_profiles/letters").glob(f"{FILE_ENUMERATE_PATTERN}.md"))
		template = random.choice(profiles)
		body = fill_template(template)

		# Date profiles should have titles
		title = generate_title()

		text = "#{}#\n\n{}".format(title, body)

	elif type_ == "love_letter":
		profiles = list(Path(utils.BASE / "data/love_letters/letters").glob(f"{FILE_ENUMERATE_PATTERN}.md"))
		template = random.choice(profiles)
		body = fill_template(template)

		# Letters templates already contain titles, instead
		# love letters should contain a signiture.
		name = generate_name(first_only=True)
		name = "<p id='letter-signiture'>{}</p>".format(name)

		text = "{}\n\n{}".format(body, name)

	else:
		raise ValueError(f"Unsupported content type: {type_!r}")

	text = utils.cleanup_extra_whitespace(text)
	html = markdown.markdown(text.strip())
	template = template.name

	return {"html": html, "template": template}

def splice_marker(inner, bold=True, cache=None):
	"""Replace one splice marker with an autocomplete suggestion.

	Picks one of the marker's query cuts at random. Returns None when the cache
	has nothing new to say, so the caller keeps the original phrase.
	"""
	if cache is None:
		cache = get_autocomplete_cache()

	prefix = random.choice(utils.marker_prefixes(inner))
	choices = cache.get(prefix.lower()) or []
	if not choices:
		return None

	new = utils.clean_autocomplete_suggestion(random.choice(choices))
	if not new or new.lower().strip() == prefix.lower().strip():
		return None

	# Suggestions come back lowercase. Match a query that opened a sentence
	# without lowercasing internal proper nouns or "I".
	if prefix[:1].isupper():
		new = new[:1].upper() + new[1:]

	if bold:
		new = f"**{new}**"
	return new


def fill_template(template, splice_percentage=0.85):
	"""Fill a templated date profile or love letter.

	About `splice_percentage` of the `[query|rest]` markers are replaced with
	autocomplete suggestions. The rest are written as the original phrase.
	Args:
		template (str): path to template file
		splice_percentage (float): fraction of markers to pass to autocomplete
	Returns:
		str: the filled template
	"""
	text = Path(template).read_text()
	matches = list(utils.SPAN_RE.finditer(text))
	n = int(splice_percentage * len(matches))
	chosen = set(random.sample(range(len(matches)), n))
	return utils.render_markers(text, chosen, lambda inner: splice_marker(inner, bold=True))

def get_autocomplete_suggestions(prefixes, retries=2, backoff_seconds=0.5):
	"""Get autocomplete suggestions for a list of query strings.
	Args:
		prefixes (list): list of strings to get autocomplete suggestions for
		retries (int): retry attempts per prefix on transient errors
		backoff_seconds (float): base delay between retries
	Returns:
		dict: a mapping of lowercased query strings to the returned suggestions.
	"""
	print("Refreshing cache file with {} prefixes".format(len(prefixes)))
	totals = {}
	with requests.Session() as session:
		for p in prefixes:
			key = p.lower()
			# Add a space to ensure the prefix is fully contained in the resulting suggestions,
			# i.e. "I love to" will also result in suggestions such as "I love you",
			# whereas "I love to " keeps the original prefix in the response.
			q = key + " "
			for attempt in range(retries + 1):
				try:
					r = session.get(
						SUGGEST_URL,
						params={"client": "firefox", "q": q},
						timeout=REQUEST_TIMEOUT_SECONDS,
					)
					r.raise_for_status()
					payload = r.json()
					if (
						not isinstance(payload, list)
						or len(payload) < 2
						or not isinstance(payload[1], list)
					):
						raise ValueError(f"Unexpected autocomplete response shape for {key!r}")
					# The first item is the original query string, second is a list of suggestions.
					totals[key] = payload[1]
					break
				except (requests.RequestException, ValueError) as exc:
					if attempt < retries:
						time.sleep(backoff_seconds * (2 ** attempt))
					else:
						logger.warning("Skipping prefix %r after %d attempts: %s", key, retries + 1, exc)

	if prefixes and not totals:
		raise RuntimeError("Failed to fetch autocomplete suggestions for any prefix.")

	return totals

def refresh_and_upload_cache():
	"""Refresh the suggestion cache and upload to Cloud Storage."""
	global _autocomplete_cache, _cache_loaded_at

	prefixes = utils.get_metadata_prefixes()
	suggestion_cache = get_autocomplete_suggestions(prefixes)
	gcs_utils.upload_autocomplete_cache(suggestion_cache)
	_autocomplete_cache = suggestion_cache
	_cache_loaded_at = time.monotonic()

def title_case(title):
	"""Title-case a line without capitalizing the letter after an apostrophe."""
	capitalized = title.title()
	chars = []
	for i, char in enumerate(capitalized):
		if i > 0 and capitalized[i - 1] in ("'", "`", "\u2019"):
			chars.append(char.lower())
		else:
			chars.append(char)
	return "".join(chars)


def generate_title():
	"""Generate a random title from the title file.

	A title with no splice marker is used as written. A marked title keeps its
	original wording about 15% of the time. Otherwise every marker is spliced
	and the whole title is title-cased.
	Returns:
		str: the generated title
	"""
	path_to_titles = Path(utils.BASE) / "data" / "date_profiles" / "titles.txt"
	lines = [line.strip() for line in path_to_titles.read_text().splitlines() if line.strip()]
	template_title = random.choice(lines)

	if "[" not in template_title:
		return template_title

	# Same odds as before: most marked titles are autocompleted.
	if random.random() > 0.85:
		return utils.plain_markers(template_title)

	matches = list(utils.SPAN_RE.finditer(template_title))
	title = utils.render_markers(
		template_title,
		set(range(len(matches))),
		lambda inner: splice_marker(inner, bold=False),
	)
	if title == utils.plain_markers(template_title):
		return title
	return title_case(title)

def generate_name(nfirst_names=1, first_only=False):
	"""Generate a random naming from behindthename.com.
	Arg:
		nfirst_names (int): number first names the result should have
		first_only (boolean): whether only the first name should be returned
	Returns:
		str: the generated name
	"""

	# set name parameters,
	# first + middle + surname
	name_params = {
		"number":nfirst_names,
		"gender":"both",
		"randomsurname":"yes",
		"all":"no",
		"usage_chi":1,
		"usage_dan":1,
		"usage_dut":1,
		"usage_end":1,
		"usage_est":1,
		"usage_get":1,
		"usage_hun":1,
		"usage_ind":1,
		"usage_ita":1,
		"usage_jew":1,
		"usage_nor":1,
		"usage_per":1,
		"usage_rus":1,
		"usage_spa":1
	}
	if first_only:
		name_params["randomsurname"] = ""
	try:
		r = requests.get(
			NAME_GENERATOR_URL,
			params=name_params,
			timeout=NAME_REQUEST_TIMEOUT_SECONDS,
		)
		r.raise_for_status()
		soup = BeautifulSoup(r.text, "html.parser")
		names = [a.text.strip() for a in soup.find_all("a", class_="plain") if a.text.strip()]
		if names:
			return " ".join(names)
		logger.warning("No names returned from behindthename.com; using fallback.")
	except requests.RequestException as exc:
		logger.warning("Failed to fetch random name from behindthename.com: %s", exc)

	first_names = random.sample(FALLBACK_FIRST_NAMES, min(nfirst_names, len(FALLBACK_FIRST_NAMES)))
	if first_only:
		return " ".join(first_names)
	return " ".join(first_names + [random.choice(FALLBACK_LAST_NAMES)])

