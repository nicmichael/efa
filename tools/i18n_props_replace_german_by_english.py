#!/usr/bin/env python3
"""
Replaces untranslated German texts in a language file by their English texts.

Python port of propsReplaceGermanByEnglish.pl. A language entry whose text is identical
to the German text is not translated yet, so the English text is written instead. All
other lines are kept, and comments and blank lines pass through unchanged. The result
is written to stdout as escaped properties lines.

Usage: python i18n_props_replace_german_by_english.py <de.properties> <en.properties> <xx.properties>

Requirements: Python 3.8 or newer. Only the standard library is used,
so no packages need to be installed.

Version: 1.1.0

Changelog:
    1.1.0 (2026-12-13): Changes to the initial version:
        - Comment lines are never treated as translations, neither in the reference files
          nor in the language file.
        - The script no longer depends on a shared module.
    1.0.0 (2026-12-13): Initial version. Python port of propsReplaceGermanByEnglish.pl.
"""

import argparse
import codecs
import re
import sys
from pathlib import Path
from typing import Dict, Iterator, List, Tuple

# Properties files are ISO-8859-1 by specification. Reading with this codec never fails,
# and the characters that result are exactly the raw bytes of the file.
SOURCE_ENCODING = "iso-8859-1"

# A key is everything before the first "=", a value is everything after it. The value
# must not be empty, so a line like "key=" is not treated as a translation.
ASSIGNMENT_PATTERN = re.compile(r"([^=]+)=(.+)")


def warn(message: str) -> None:
    """
    Writes a warning to stderr.

    Warnings go to stderr so that stdout stays a clean result when it is redirected.

    @param message the text to write, without the "Warning:" prefix
    """
    print("Warning: " + message, file=sys.stderr)


def iter_lines(path: Path) -> Iterator[Tuple[int, str]]:
    """
    Yields the lines of a file together with their line numbers.

    The line terminators are removed here, because every output line is terminated
    again by the caller and the terminator style must not depend on the input.

    @param path the file to read
    @return an iterator of tuples (line number starting at 1, line without terminator)
    @throws OSError if the file cannot be read
    """
    with Path(path).open("r", encoding=SOURCE_ENCODING, newline="") as handle:
        for number, raw_line in enumerate(handle, start=1):
            yield number, raw_line.rstrip("\r\n")


def unescape_java(text: str, path: Path, number: int) -> str:
    """
    Decodes Java escape sequences such as \\uXXXX into the characters they denote.

    Python's unicode_escape codec works on bytes, so the text is encoded back to
    ISO-8859-1 first. This restores the original bytes exactly, because every character
    was read with that codec.

    A malformed escape is reported as a warning and the line is kept unchanged, so one
    broken entry does not stop the processing of the whole file.

    @param text the raw text of one line
    @param path the file name, used in warnings
    @param number the line number, used in warnings
    @return the decoded text, or the original text if decoding failed
    """
    try:
        return codecs.decode(text.encode(SOURCE_ENCODING), "unicode_escape")
    except UnicodeDecodeError as exc:
        warn("%s:%d: invalid escape sequence, line kept unchanged: %r (%s)"
             % (path, number, text, exc))
        return text


def escape_java(text: str) -> str:
    """
    Escapes a text so that it can be written to a properties file as ASCII.

    Every character above 7-bit ASCII is written as a \\uXXXX escape, because Java reads
    escapes but not the Python-style \\xXX form. Characters outside the Basic Multilingual
    Plane are split into UTF-16 code units, because Java properties are based on them.

    @param text the text to escape
    @return the text containing only ASCII characters
    """
    parts = []
    for char in text:
        if ord(char) < 0x80:
            parts.append(char)
            continue
        units = char.encode("utf-16-be", "surrogatepass")
        for index in range(0, len(units), 2):
            parts.append("\\u%04x" % int.from_bytes(units[index:index + 2], "big"))
    return "".join(parts)


def read_entries(path: Path) -> Dict[str, str]:
    """
    Reads all key=value entries of a properties file.

    The line is decoded before it is matched, so keys and values are compared in their
    real form. If a key occurs more than once, the last occurrence wins, which is the
    same rule Java applies when it loads a properties file.

    @param path the properties file to read
    @return a dict of key to decoded value
    @throws OSError if the file cannot be read
    """
    entries: Dict[str, str] = {}
    for number, line in iter_lines(path):
        decoded = unescape_java(line, path, number)
        match = ASSIGNMENT_PATTERN.search(decoded)
        if match:
            entries[match.group(1)] = match.group(2)
    return entries


def replace_entries(de_entries: Dict[str, str], en_entries: Dict[str, str],
                    xx_path: Path) -> List[str]:
    """
    Builds the output lines of the language file with untranslated texts replaced.

    The language file is processed in its original order, so the layout of the file
    is preserved and the output stays easy to compare with the input.

    @param de_entries the German entries, keyed by property key
    @param en_entries the English entries, keyed by property key
    @param xx_path the language properties file
    @return the escaped output lines, each terminated with a newline
    @throws OSError if the language file cannot be read
    """
    lines = []
    for number, line in iter_lines(xx_path):
        # Comment lines are copied exactly as written. A "=" inside a comment is prose,
        # so it must not be rewritten as if it were a translation.
        if line.lstrip().startswith("#"):
            lines.append(escape_java(line) + "\n")
            continue

        decoded = unescape_java(line, xx_path, number)
        match = ASSIGNMENT_PATTERN.search(decoded)
        if not match:
            # Blank lines carry no translation, so they are copied as they are.
            lines.append(escape_java(decoded) + "\n")
            continue

        key, xx_text = match.group(1), match.group(2)
        de_text = de_entries.get(key, "")
        if de_text and de_text == xx_text:
            # The text equals the German original, so it is untranslated. The English
            # text is the fallback, because it is the most useful text for such an entry.
            value = en_entries.get(key, "")
        else:
            value = xx_text
        lines.append(escape_java("%s=%s" % (key, value)) + "\n")
    return lines


def main(argv=None):
    """
    Entry point: writes the language file with untranslated texts replaced to stdout.

    File errors are turned into an exit code, because they are the expected failure
    cases of a command-line tool and should not produce a traceback.

    @param argv optional command-line arguments, defaults to sys.argv
    @return process exit code: 0 on success, 1 on file errors
    """
    parser = argparse.ArgumentParser(
        description="Replace untranslated German texts in a language file by their English texts."
    )
    parser.add_argument("de_file", type=Path, help="German properties file")
    parser.add_argument("en_file", type=Path, help="English properties file")
    parser.add_argument("xx_file", type=Path, help="language properties file")
    args = parser.parse_args(argv)

    for path in (args.de_file, args.en_file, args.xx_file):
        if not path.is_file():
            print("Error: cannot open %s" % path, file=sys.stderr)
            return 1

    try:
        de_entries = read_entries(args.de_file)
        en_entries = read_entries(args.en_file)
        output = replace_entries(de_entries, en_entries, args.xx_file)
    except OSError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1

    # Writing bytes keeps the LF line endings on Windows, where text mode would turn them
    # into CRLF. The output is pure ASCII, so the encoding cannot fail.
    sys.stdout.buffer.write("".join(output).encode("ascii"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
