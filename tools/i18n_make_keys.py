#!/usr/bin/env python3
"""Create or update a Java property file from International.getString/getMessage calls.

Python port of make_i18n_keys.pl. Scans all .java files below the current
directory, including calls whose arguments span several lines.

Requirements: Python 3.7 or newer. Only the standard library is used,
so no packages need to be installed.

Version: 1.0.0

Changelog:
    1.0.0 (2026-12-13): Initial version. Python port of make_i18n_keys.pl.
"""

import argparse
import logging
import os
import re
import sys
from dataclasses import dataclass
from enum import IntEnum
from typing import Dict, Iterator, List, Optional, Tuple

# Java properties files are ISO-8859-1 by specification; characters outside
# this range must be stored as \uXXXX escapes.
PROPERTIES_ENCODING = "iso-8859-1"

# Java sources are assumed to be UTF-8 (confirmed by the project owner).
SOURCE_ENCODING = "utf-8"

# Java is case-sensitive, so the class name must match exactly. The group captures
# the method name (getString, getStringWithMnemonic, getMessage, ...).
CALL_PATTERN = re.compile(r"International\.(getString\w*|getMessage)\s*\(")

UNICODE_ESCAPE_PATTERN = re.compile(r"\\u([0-9a-fA-F]{4})")
FILE_COMMENT_PATTERN = re.compile(r"# file: (.+)")
CHOICE_PATTERN = re.compile(r", *choice *,")
ARGUMENT_INDEX_PATTERN = re.compile(r"^[^,]+,")

# Only a single quote that is not already doubled is converted; otherwise ''{1}''
# would become '''{1}''' and break the MessageFormat quoting.
QUOTED_PLACEHOLDER_PATTERN = re.compile(r"(?<!')'\{([^}]+)\}'(?!')")

# Texts from International.java: keys stay English, but these translations are fixed.
SPECIAL_TRANSLATIONS = {
    "Default": "Standard",
    "Select Language": "Sprache wählen",
    "Please select your language": "Bitte wähle Deine Sprache",
    "efa can't start": "efa kann nicht starten",
    "Basic Configuration File ''{1}'' could not be created.":
        "Basis-Konfigurationsdatei ''{1}'' konnte nicht erstellt werden.",
    "Basic Configuration File ''{1}'' could not be opened.":
        "Basis-Konfigurationsdatei ''{1}'' konnte nicht geöffnet werden.",
}


class Status(IntEnum):
    """Lifecycle of a key. The numeric values also define the output order."""
    FOUND = 0      # present in the properties file and still in the source
    NEW = 1        # found in the source, not yet in the properties file
    REMOVED = 2    # present in the properties file, no longer in the source


@dataclass
class Entry:
    """One property: its translation text, the source file it belongs to, and its status."""
    text: str
    source_file: str
    status: Status


# ---------------------------------------------------------------------------
# Java source scanning
# ---------------------------------------------------------------------------

def skip_whitespace_and_comments(text: str, pos: int) -> int:
    """
    Advances past whitespace and comments in Java source.

    Comments may appear between the tokens of a call, so they must be skipped like
    whitespace; otherwise a call split across lines with comments would not be recognised.

    @param text the complete Java source text
    @param pos the position to start from
    @return the position of the first character that is neither whitespace nor part of a comment
    """
    # Comments are skipped so that a commented-out parameter does not end the
    # argument list early, and so that calls can be split across lines with comments.
    length = len(text)
    while pos < length:
        if text[pos].isspace():
            pos += 1
        elif text.startswith("//", pos):
            newline = text.find("\n", pos)
            pos = length if newline == -1 else newline + 1
        elif text.startswith("/*", pos):
            end = text.find("*/", pos + 2)
            pos = length if end == -1 else end + 2
        else:
            break
    return pos


def parse_string_literal(text: str, pos: int) -> Tuple[str, int]:
    # Escape sequences are kept verbatim: keys and texts are derived from the source
    # as written, and the later conversion steps depend on that.
    pos += 1  # skip the opening quote
    chunks = []
    length = len(text)
    while pos < length:
        char = text[pos]
        if char == '"':
            return "".join(chunks), pos + 1
        if char == "\n":
            # Java string literals cannot span lines, so this is a malformed file.
            break
        if char == "\\" and pos + 1 < length:
            # Copy the escape pair as a unit so that an escaped quote (\") does not end the literal.
            chunks.append(text[pos:pos + 2])
            pos += 2
        else:
            chunks.append(char)
            pos += 1
    raise ValueError("unterminated string literal")


def parse_arguments(text: str, pos: int, max_args: int) -> List[Optional[str]]:
    """
    Reads up to max_args comma-separated arguments of a call.

    Only literal strings can become keys at build time. Any other argument is reported
    as None, so the caller can skip it instead of guessing its value.

    @param text the complete Java source text
    @param pos the position directly after the opening parenthesis
    @param max_args the maximum number of arguments to read
    @return the arguments in order, where None marks a non-literal argument
    @throws ValueError if a string literal inside the arguments is unterminated
    """
    # None marks an argument that is not a literal (variable, method call, ...),
    # because such a value cannot be turned into a key at build time.
    args: List[Optional[str]] = []
    length = len(text)
    while len(args) < max_args:
        pos = skip_whitespace_and_comments(text, pos)
        if pos >= length or text[pos] != '"':
            args.append(None)
            break

        parts = []
        dynamic = False
        while True:
            literal, pos = parse_string_literal(text, pos)
            parts.append(literal)
            pos = skip_whitespace_and_comments(text, pos)
            if pos >= length or text[pos] != "+":
                break
            pos = skip_whitespace_and_comments(text, pos + 1)
            if pos >= length or text[pos] != '"':
                # Concatenation with a variable: the final text is unknown at build time.
                dynamic = True
                break

        if dynamic:
            args.append(None)
            break
        # Concatenated literals form one logical text, as the Java compiler would join them.
        args.append("".join(parts))

        pos = skip_whitespace_and_comments(text, pos)
        if pos >= length or text[pos] != ",":
            # A closing parenthesis (or anything unexpected) ends the argument list.
            break
        pos += 1
    return args


def find_calls(text: str, source_name: str) -> Iterator[Tuple[str, List[Optional[str]], int]]:
    line = 1
    last = 0
    for match in CALL_PATTERN.finditer(text):
        # Counting only the newlines between matches keeps line numbering linear
        # in file size, instead of recounting from the start for every call.
        line += text.count("\n", last, match.start())
        last = match.start()
        method = match.group(1)
        # getString takes up to two arguments (text and discriminator), getMessage only one.
        # Stopping early avoids reading arguments that are never used.
        max_args = 2 if method.startswith("getString") else 1
        try:
            args = parse_arguments(text, match.end(), max_args)
        except ValueError as exc:
            logging.warning("%s:%d: %s", source_name, line, exc)
            continue
        yield method, args, line


# ---------------------------------------------------------------------------
# Key and text conversion (mirrors the Perl rules)
# ---------------------------------------------------------------------------

def make_key(raw: str) -> str:
    """
    Builds a property key from the source text of a translatable string.

    Property keys are read by the properties parser, where spaces, separators and the
    comment character have special meaning. Replacing them keeps keys unambiguous and
    stable across runs.

    @param raw the text, including the discriminator if present, as written in the source
    @return the normalised key
    """
    # Property keys must avoid characters that are special in properties files
    # or that make the key hard to handle; these are replaced by underscores.
    key = raw.replace(" ", "_").replace("=", "_").replace(":", "_").replace("#", "_")
    # The two-character sequence backslash-n is a Java escape, not a line break,
    # so it is replaced before the general escape handling below.
    key = key.replace("\\n", "_")
    # Remaining escapes such as \' or \" are reduced to the plain character, so the
    # key reads like the visible text rather than like Java source.
    key = re.sub(r"\\([^\\])", r"\1", key)
    # Any backslash left over is a literal escaped backslash; it is not valid in a key.
    key = key.replace("\\", "_")
    return key.replace("'", "_")


def convert_message_format(txt: str) -> str:
    # Placeholders are renumbered sequentially, because the properties file must
    # match the argument order of the translated MessageFormat pattern.
    counter = 0

    def replace(match: "re.Match[str]") -> str:
        """
        Replaces one placeholder with its sequentially numbered form.

        The counter lives in the enclosing scope, because re.sub calls this function once
        per match in document order, which keeps the numbering sequential.

        @param match the regex match of a single placeholder
        @return the replacement placeholder text
        """
        nonlocal counter
        counter += 1
        body = match.group(1)
        if CHOICE_PATTERN.search(body):
            # Keep the ", choice, ..." part, because the translator needs the plural/choice
            # variants; drop the original argument index, which is replaced by the counter.
            rest = ARGUMENT_INDEX_PATTERN.sub(",", body, count=1)
            return "{%d%s}" % (counter, rest)
        # Other format types (number, date, ...) are reduced to a plain placeholder,
        # because the translation only needs the argument position.
        return "{%d}" % counter

    txt = re.sub(r"\{([^}]+)\}", replace, txt)
    # Quoted placeholders must be doubled so that MessageFormat treats them as literal text.
    return QUOTED_PLACEHOLDER_PATTERN.sub(r"''{\1}''", txt)


def convert_text(txt: str) -> str:
    # A literal ampersand is doubled because the translation tooling uses "&" as a
    # mnemonic marker; a single "&" would be interpreted as one.
    txt = txt.replace("&", "&&")
    # Java escapes like \' or \" are removed, but \n and \\ are kept on purpose:
    # they are meaningful in properties values and must survive the conversion.
    txt = re.sub(r"\\([^\\n])", r"\1", txt)
    return SPECIAL_TRANSLATIONS.get(txt, txt)


def build_key_and_text(method: str, args: List[Optional[str]]) -> Optional[Tuple[str, str]]:
    """
    Derives the property key and the default text from one translatable call.

    The discriminator is part of the key, so the same text used in two different contexts
    becomes two separate entries. Only getMessage uses MessageFormat, so only its text
    receives placeholder conversion.

    @param method the called method name, e.g. getString or getMessage
    @param args the parsed arguments: the text first, then an optional discriminator
    @return a tuple (key, text), or None if the text is empty
    """
    main_text = args[0]
    if not main_text:
        # An empty text cannot form a meaningful key, so the call is skipped.
        return None

    key_source = main_text
    if len(args) > 1 and args[1]:
        # The discriminator keeps keys unique when the same text is used in different contexts.
        key_source += "___" + args[1]
    key = make_key(key_source)

    text = main_text
    if method == "getMessage":
        # Only getMessage uses MessageFormat, so only its text needs placeholder conversion.
        text = convert_message_format(text)
    return key, convert_text(text)


def register(entries: Dict[str, Entry], key: str, text: str, source_name: str) -> None:
    existing = entries.get(key)
    if existing is not None:
        # The first occurrence keeps its text and file, so the output stays stable
        # when the same text is used again elsewhere in the source.
        logging.debug("Duplicate key: %s", key)
        if existing.status == Status.REMOVED:
            # The key is still used in the source, so it must not be reported as removed.
            existing.status = Status.FOUND
        return

    if key.startswith("+++"):
        # Internal keys are not shown to translators, so they get no default text.
        text = ""
    logging.debug("New key %r from %s", key, source_name)
    entries[key] = Entry(text, source_name, Status.NEW)


def collect_source(path: str, entries: Dict[str, Entry]) -> None:
    """
    Scans one Java source file and registers all keys found in it.

    The file is read as UTF-8, because the project sources are known to be UTF-8.
    Calls with dynamic keys are reported, because they cannot be translated statically.

    @param path the path of the Java file
    @param entries the entries collected so far; updated in place
    @throws UnicodeDecodeError if the file is not valid UTF-8; the caller reports it
    @throws OSError if the file cannot be read
    """
    with open(path, encoding=SOURCE_ENCODING) as handle:
        text = handle.read()

    # Forward slashes keep the "# file:" comments identical across operating systems,
    # so a properties file generated on Windows matches one generated on Linux.
    source_name = path.replace(os.sep, "/")
    logging.debug("Scanning %s", source_name)
    for method, args, line in find_calls(text, source_name):
        if not args or args[0] is None:
            # Dynamic keys cannot be translated statically, so they are reported for manual review.
            logging.warning("%s:%d: dynamic key ignored", source_name, line)
            continue
        result = build_key_and_text(method, args)
        if result is None:
            logging.debug("Skipped empty text at %s:%d", source_name, line)
            continue
        key, text_value = result
        register(entries, key, text_value, source_name)


def collect_sources(root: str, entries: Dict[str, Entry]) -> None:
    for dirpath, dirnames, filenames in os.walk(root):
        # Hidden directories such as .git contain no sources of interest and can be large,
        # so skipping them saves time without losing keys.
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        # Sorting makes the result reproducible, including the file of duplicate keys.
        for filename in sorted(filenames):
            if not filename.lower().endswith(".java"):
                continue
            path = os.path.join(dirpath, filename)
            try:
                collect_source(path, entries)
            except UnicodeDecodeError as exc:
                # A file that is not valid UTF-8 is skipped with an error message, so one
                # broken file does not hide the results of all others.
                logging.error("cannot decode %s: %s", path, exc)


# ---------------------------------------------------------------------------
# Properties file I/O
# ---------------------------------------------------------------------------

def unescape_unicode(value: str) -> str:
    """
    Decodes the Unicode escapes of a properties value back into characters.

    Java writes a character outside the Basic Multilingual Plane as two escapes, a
    surrogate pair. They are combined here, because the character must be a single
    code point again to be written back correctly.

    @param value the escaped text as read from the properties file
    @return the text with all Unicode escapes replaced by their characters
    """
    decoded = UNICODE_ESCAPE_PATTERN.sub(lambda m: chr(int(m.group(1), 16)), value)
    # Java writes characters outside the BMP as two \u escapes (surrogate pair);
    # they are combined here into a single character so they can be written back correctly.
    return decoded.encode("utf-16", "surrogatepass").decode("utf-16", "surrogatepass")


def escape_value(value: str, keep_latin1: bool) -> str:
    out = []
    for char in value:
        code = ord(char)
        if code < 0x80 or (keep_latin1 and code <= 0xFF):
            out.append(char)
        else:
            # Java properties use UTF-16 code units, so characters beyond the BMP
            # are written as surrogate pairs.
            units = char.encode("utf-16-be", "surrogatepass")
            for i in range(0, len(units), 2):
                out.append("\\u%04x" % int.from_bytes(units[i:i + 2], "big"))
    return "".join(out)


def read_properties(path: str) -> Dict[str, Entry]:
    """
    Reads an existing properties file, including the "# file:" assignment comments.

    Every entry starts as removed. Only keys that are still used in the source become
    found again, which lets the output report keys that no longer exist.

    @param path the properties file to read
    @return the entries keyed by property key
    @throws OSError if the file cannot be read
    """
    entries: Dict[str, Entry] = {}
    current_file = "global"
    with open(path, encoding=PROPERTIES_ENCODING) as handle:
        for raw_line in handle:
            line = raw_line.rstrip("\r\n")
            if line.startswith("#"):
                # "# file:" comments written by this script assign the following keys to a source file.
                match = FILE_COMMENT_PATTERN.match(line)
                if match:
                    # The file name was escaped when written, so it must be unescaped to
                    # round-trip correctly with non-ASCII paths.
                    current_file = unescape_unicode(match.group(1))
                continue
            if "=" not in line:
                continue
            # Only the first "=" separates key and value, because values may contain "=".
            key, value = line.split("=", 1)
            # Keys start as REMOVED and become FOUND only if the source still uses them.
            entries[key] = Entry(unescape_unicode(value), current_file, Status.REMOVED)
    return entries


def render(entries: Dict[str, Entry], sort_by_file: bool, show_file: bool,
           keep_latin1: bool, skip_removed: bool) -> str:
    groups: Dict[str, Dict[Status, List[Tuple[str, Entry]]]] = {}
    for key, entry in entries.items():
        # Without -s all keys share one section, as in the Perl version, so that
        # the output is a single flat list that is easy to diff.
        file_name = entry.source_file if sort_by_file else "global"
        groups.setdefault(file_name, {}).setdefault(entry.status, []).append((key, entry))

    lines = [
        "# Property File created by i18n_make_keys.py:",
        "# ------------------------------------------",
    ]
    for file_name in sorted(groups):
        # File names are escaped like values, because a non-Latin-1 path would otherwise
        # fail when the output is encoded.
        lines.append("# file: %s" % escape_value(file_name, keep_latin1))
        for status in sorted(groups[file_name]):
            if status == Status.REMOVED:
                if skip_removed:
                    continue
                lines.append("# removed keys in %s (these keys do not exist in the source code any more):"
                             % file_name)
            elif status == Status.NEW:
                lines.append("# new keys in %s:" % file_name)

            items = groups[file_name][status]
            # Case-insensitive sorting keeps related keys together; the exact key breaks ties,
            # so the order is deterministic. With -s the exact order is kept, as in Perl.
            items.sort(key=lambda item: item[0] if sort_by_file else (item[0].lower(), item[0]))
            for key, entry in items:
                line = "%s=%s" % (escape_value(key, keep_latin1), escape_value(entry.text, keep_latin1))
                if show_file:
                    # The source file is appended as a trailing comment for manual review;
                    # it is written after the value so the key=value pair stays unchanged.
                    line += "\t\t### " + escape_value(entry.source_file, keep_latin1)
                lines.append(line)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    """
    Entry point: reads the properties file, scans the sources and writes the result.

    Logging goes to stderr so that stdout stays a clean properties file when redirected.
    Only file errors are turned into an exit code, because they are the expected failure
    cases of a command-line tool and should not produce a traceback.

    @param argv optional command-line arguments, defaults to sys.argv
    @return process exit code: 0 on success, 1 on file errors
    """
    parser = argparse.ArgumentParser(
        description="Create or update a Java property file from International.getString/getMessage "
                    "calls in all .java files below the current directory.")
    parser.add_argument("-u", "--update", action="store_true",
                        help="update the properties file in place instead of writing to stdout")
    parser.add_argument("-s", "--sort-by-file", action="store_true",
                        help="group keys by source file")
    parser.add_argument("-f", "--show-file", action="store_true",
                        help="append the source file of each key as comment")
    parser.add_argument("-i", "--iso", action="store_true",
                        help="keep ISO-8859-1 characters unescaped")
    parser.add_argument("-d", "--debug", action="store_true",
                        help="print debug messages to stderr")
    parser.add_argument("-r", "--remove-old", action="store_true",
                        help="omit keys that no longer exist in the source")
    parser.add_argument("properties", help="existing properties file")
    args = parser.parse_args(argv)

    # Log output goes to stderr, so that stdout stays a clean property file
    # when the output is redirected.
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.WARNING,
                        format="%(levelname)s: %(message)s")

    try:
        entries = read_properties(args.properties)
        collect_sources(".", entries)
        text = render(entries,
                      sort_by_file=args.sort_by_file,
                      show_file=args.show_file,
                      keep_latin1=args.iso,
                      skip_removed=args.remove_old)
        if args.update:
            # LF line endings are fixed so the generated file does not differ between runs.
            with open(args.properties, "w", encoding=PROPERTIES_ENCODING, newline="\n") as handle:
                handle.write(text)
        else:
            # Writing raw bytes avoids console encoding problems on Windows.
            sys.stdout.buffer.write(text.encode(PROPERTIES_ENCODING))
    except OSError as exc:
        logging.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
