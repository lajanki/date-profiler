"""Maintenance helpers for inspecting templates and refreshing the cache."""

import argparse
import re
import sys

from termcolor import colored

from content_generator import autocomplete, utils


def parse_ordinal(filename):
    """Sort filenames numerically by embedded digits (e.g. date_profile14.md -> 14)."""
    digits = re.findall(r"\d+", filename)
    return int(digits[0]) if digits else 0


def find_invalid():
    """Validate inline splice markers across all templates and titles.

    Returns:
        int: number of files containing invalid markup
    """
    letters, profiles, titles_path = utils.get_template_files(pattern="*")
    all_files = sorted(letters + profiles, key=lambda p: (p.parent.parent.name, parse_ordinal(p.name)))
    all_files.append(titles_path)

    invalid_files = 0
    for path in all_files:
        text = path.read_text()
        errors = utils.validate_markers_in_text(text)
        if path == titles_path:
            lines = [line for line in text.splitlines() if line.strip()]
            seen = set()
            for line_no, line in enumerate(lines, start=1):
                if line in seen:
                    errors.append(f"duplicate title on line {line_no}: {line!r}")
                seen.add(line)

        if errors:
            invalid_files += 1
            print(f"{path.relative_to(utils.BASE)}:")
            for err in errors:
                print(f"  - {err}")

    if not invalid_files:
        print(f"All {len(all_files)} files are valid.")
    return invalid_files


def highlight_markers(text):
    """Colorize splice markers: query segments in red, tail segment in cyan."""
    def repl(match):
        inner = match.group(1)
        parts = utils.marker_parts(inner)
        if len(parts) < 2:
            return colored(match.group(0), "yellow")
        prefix_part = "|".join(parts[:-1])
        tail_part = parts[-1]
        if tail_part:
            return f"[{colored(prefix_part, 'red')}|{colored(tail_part, 'cyan')}]"
        return f"[{colored(prefix_part, 'red')}|]"

    return utils.SPAN_RE.sub(repl, text)


def show_template_prefixes(category="all"):
    """Print each template with inline autocomplete markers highlighted."""
    letters, profiles, _ = utils.get_template_files(pattern="*")
    letters.sort(key=lambda p: parse_ordinal(p.name))
    profiles.sort(key=lambda p: parse_ordinal(p.name))

    if category == "date_profiles":
        template_files = profiles
    elif category == "love_letters":
        template_files = letters
    else:
        template_files = letters + profiles

    for template_file in template_files:
        print(template_file.name)
        print(highlight_markers(template_file.read_text()))
        print()


def refresh_cache():
    """Refresh the autocomplete cache and upload it to Cloud Storage."""
    autocomplete.refresh_and_upload_cache()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--find-invalids",
        action="store_true",
        help="Validate inline splice markers across all templates and titles.",
    )
    parser.add_argument(
        "--show-prefixes",
        choices=["all", "date_profiles", "love_letters"],
        metavar="category",
        help="Highlight inline splice markers in each template.",
    )
    parser.add_argument(
        "--refresh-cache",
        action="store_true",
        help="Refresh the autocomplete cache and upload it to Cloud Storage.",
    )
    args = parser.parse_args(argv)

    if args.find_invalids:
        return 1 if find_invalid() else 0
    if args.show_prefixes:
        show_template_prefixes(args.show_prefixes)
        return 0
    if args.refresh_cache:
        refresh_cache()
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
