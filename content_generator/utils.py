import pathlib
import re

from content_generator.env_config import FILE_ENUMERATE_PATTERN


BASE = pathlib.Path(__file__).resolve().parent.parent


# A splice marker wraps the words it may replace. Pipes are the legal ends of
# the autocomplete query: [what will|make|me happy] can query "what will",
# "what will make", or "what will make me".
SPAN_RE = re.compile(r"\[([^\[\]]*)\]")


def marker_parts(inner):
    """Split a marker body into its pipe-separated segments."""
    return [part.strip() for part in inner.split("|")]


def marker_prefixes(inner):
    """Return every autocomplete query a marker can send.

    Each query is a leading run of segments, so the last segment is only ever
    the tail of the phrase. An empty final segment means the whole phrase is a
    query, as in [I am smart|].
    """
    if "|" not in inner:
        raise ValueError(f"splice marker is missing a query cut: [{inner}]")

    parts = marker_parts(inner)
    prefixes = []
    for i in range(1, len(parts)):
        prefix = " ".join(part for part in parts[:i] if part)
        if prefix:
            prefixes.append(prefix)

    if not prefixes:
        raise ValueError(f"splice marker has no query: [{inner}]")
    return prefixes


def marker_plain(inner):
    """Return the phrase a marker stands for, with the pipes removed."""
    return " ".join(part for part in marker_parts(inner) if part)


def plain_markers(text):
    """Rewrite every splice marker as its original phrase."""
    return SPAN_RE.sub(lambda match: marker_plain(match.group(1)), text)


def render_markers(text, chosen, suggest):
    """Replace splice markers, walking the text once from left to right.

    Markers whose indexes are in `chosen` are passed to `suggest`. `suggest`
    returns the replacement text, or None to keep the original phrase. Every
    other marker is written as its original phrase.
    """
    matches = list(SPAN_RE.finditer(text))
    chunks = []
    cursor = 0
    for index, match in enumerate(matches):
        chunks.append(text[cursor:match.start()])
        inner = match.group(1)
        replacement = suggest(inner) if index in chosen else None
        chunks.append(marker_plain(inner) if replacement is None else replacement)
        cursor = match.end()
    chunks.append(text[cursor:])
    return "".join(chunks)


def prefixes_in_text(text):
    """Return every autocomplete query marked in `text`."""
    prefixes = []
    for match in SPAN_RE.finditer(text):
        prefixes.extend(marker_prefixes(match.group(1)))
    return prefixes


def validate_markers_in_text(text):
    """Return a list of syntax errors for splice markers in `text`."""
    errors = []
    depth = 0
    marker_start = None

    for idx, char in enumerate(text):
        if char == "[":
            if depth > 0:
                errors.append(f"nested '[' at offset {idx}")
            else:
                marker_start = idx
            depth += 1
        elif char == "]":
            if depth == 0:
                errors.append(f"unmatched ']' at offset {idx}")
            else:
                depth -= 1
                if depth == 0:
                    inner = text[marker_start + 1 : idx]
                    try:
                        marker_prefixes(inner)
                    except ValueError as exc:
                        errors.append(str(exc))
                    marker_start = None
        elif char == "|" and depth == 0:
            errors.append(f"stray '|' outside splice marker at offset {idx}")

    if depth > 0:
        errors.append(f"unclosed '[' at offset {marker_start}")

    return errors


def get_template_files(pattern=None):
    """Return (letters, profiles, titles_path) matching the given glob pattern."""
    if pattern is None:
        pattern = FILE_ENUMERATE_PATTERN
    letters = sorted(BASE.glob(f"data/love_letters/letters/{pattern}.md"))
    profiles = sorted(BASE.glob(f"data/date_profiles/letters/{pattern}.md"))
    titles_path = BASE / "data" / "date_profiles" / "titles.txt"
    return letters, profiles, titles_path


def get_metadata_prefixes(pattern=None):
    """Get autocomplete queries from letter templates and profile titles.
    Args:
        pattern (str | None): optional glob stem pattern; defaults to FILE_ENUMERATE_PATTERN
    Return:
        list: unique queries, lowercased
    """
    letters, profiles, path_to_titles = get_template_files(pattern)

    prefixes = []
    for file_ in letters + profiles:
        prefixes.extend(prefixes_in_text(file_.read_text()))

    prefixes.extend(prefixes_in_text(path_to_titles.read_text()))
    return list({prefix.lower() for prefix in prefixes})

def clean_autocomplete_suggestion(suggestion):
    """Remove selected keywords from autocomplete suggestions.
    Autocomplete suggestions often include query terms for movies,
    song lyrics and other popular search terms.
    Args:
        suggestion (str): raw autocomplete suggestion
    Returns:
        str: cleaned suggestion
    """
    # TODO include multipart terms such as season 7, etc.
    keywords = [
        "lyrics",
        "chords",
        "song",
        "mp3",
        "app",
        "pdf",
        "imdb",
        "definition",
        "synonym",
        "meaning",
        "story",
        "latin",
        "quotes",
        "cast",
        "full movie",
        "episode",
        "gif",
        "meme",
        "essay"
    ]
    split = suggestion.split()
    words = [w for w in split if not any([invalid in w for invalid in keywords])]

    return " ".join(words)

def cleanup_extra_whitespace(s):
    """Remove whitespace before punctuation."""
    punctuation = {
        " ,": ",",
        " .": ".",
        " \"": "\"",
        " !": "!",
        " ?": "?"
    }

    for old, replacement in punctuation.items():
        s = s.replace(old, replacement)

    return s

def format_sources_to_html():
    """Read list of sources from the SOURCES file and format as html.
    Returns:
        str: html formatted list of sources
    """
    path_to_sources = BASE / "data" / "SOURCES"

    with open(path_to_sources) as f:
        lines = f.readlines()

    html = ""
    for line in lines:
        if "http" in line:
            formatted_line = "<a href='{0}'>{0}</a><br/>".format(line.strip())
        else:
            formatted_line = line.strip() + "<br/>"
        html += formatted_line

    return html
