#!/usr/bin/env python3
"""Sort the entries of a Java .properties file into a deterministic order.

Leading comment lines are kept, every key is written once in the chosen order,
and the original text of each entry is preserved, so a diff against the generator
output shows only real changes.

Requirements: Python 3.6 or newer. Only the standard library is used,
so no packages need to be installed.

Version: 1.2.0

Changelog:
    1.2.0 (2026-12-13): Changes to the initial version:
        - The sort rule of the default mode is a copy of the one in i18n_make_keys.py, which
          is used for its flat output. Both must stay identical so that the orders match.
        - The "ascii" mode gives the exact key order, the same order i18n_make_keys.py keeps
          with -s.
        - Duplicate comment in logical_lines removed.
    1.1.0 (2026-12-13): Changes to the initial version:
        - The default sort order folds German umlauts (ä, ö, ü, ß) into their two-letter
          forms and decodes unicode escapes.
        - Comment lines are not joined as continuation lines.
        - Keys end at the first unescaped "=", ":" or whitespace, as in Java.
        - Empty input gives empty output.
        - The written file is read back and compared with the input, ignoring order.
          Mismatches give exit code 2.
        - Output to stdout is checked before anything is printed.
        - Writing to the input file is refused.
        - All functions are documented.
    1.0.0 (2026-12-13): Initial version.
"""

import argparse
import io
import logging
import os
import re
import sys
from typing import Dict, Iterator, List, Tuple

# Java properties files are ISO-8859-1 by specification. Reading and writing with
# the same encoding keeps \uXXXX escapes and all other bytes exactly as they were.
PROPERTIES_ENCODING = "iso-8859-1"

# German umlauts are sorted as their two-letter transliteration, so that a key starting
# with "Ä" is found among the "AE" keys. ß is sorted as "ss", the usual convention.
# This is a copy of the rule in i18n_make_keys.py; both must stay identical so that the
# order of the generated file matches the order produced by this script.
UMLAUT_FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})

# Java writes non-ASCII characters as \uXXXX escapes, so the escapes are decoded for
# sorting; without this, escaped and literal umlauts would sort in different places.
UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")

# Java ends a key at the first unescaped "=", ":" or whitespace. Escaped characters are
# matched as a unit, so an escaped separator stays part of the key.
KEY_PATTERN = re.compile(r"(?:\\.|[^\\=:\s])*")


def logical_lines(handle) -> Iterator[str]:
    """
    Yields the logical lines of a properties file, joining continuation lines.

    Java treats a line ending in an unescaped backslash as continued on the next line.
    Joining such lines keeps a multi-line value together, so it is sorted as one entry
    instead of being split into unrelated lines.

    @param handle an open text file with the properties content
    @return an iterator of logical lines without line terminators
    """
    pending = None
    for raw in handle:
        # Line endings are stripped here so that the output always uses the single
        # line-ending style chosen in main(), regardless of the input file.
        line = raw.rstrip("\r\n")
        if pending is None and line.lstrip().startswith(("#", "!")):
            # Java does not continue comment lines, so a comment ending in a backslash must
            # not swallow the following entry.
            yield line
            continue
        if pending is not None:
            # Leading whitespace of a continuation line is ignored by Java, so it is
            # removed here to produce the same value that Java would read.
            line = pending + line.lstrip()
            pending = None
        # Only an odd number of trailing backslashes continues a line; an even number
        # is an escaped backslash that ends the value.
        trailing = len(line) - len(line.rstrip("\\"))
        if trailing % 2 == 1:
            # The continuation backslash is syntax and not part of the value, so it is removed.
            pending = line[:-1]
            continue
        yield line
    if pending is not None:
        # A file that ends with a continuation backslash still contains that entry, so it is
        # emitted instead of being silently dropped.
        yield pending


def parse_properties(handle) -> Tuple[List[str], List[Tuple[str, str]]]:
    """
    Splits the content of a properties file into comment lines and entries.

    Entries are returned in file order and duplicates are kept, so that the caller decides
    how to resolve them. This lets the same parser check both the input and the output.

    @param handle an open text file with the properties content
    @return a tuple of the comment lines and a list of (raw key, original entry line) pairs
    """
    comments: List[str] = []
    pairs: List[Tuple[str, str]] = []
    for line in logical_lines(handle):
        stripped = line.strip()
        if not stripped:
            # Blank lines carry no content and would only add noise to the diff.
            continue
        if stripped.startswith(("#", "!")):
            # Comments are kept in their original position at the top, because they
            # document the file and removing them would hide that information.
            comments.append(line)
            continue
        # The key is the raw text up to the first unescaped separator, so escapes in
        # the key are compared exactly as they are written in the file.
        key = KEY_PATTERN.match(stripped).group(0)
        # The whole original line is kept, not a re-built "key=value" string, so that
        # spacing and escapes in the value are preserved exactly.
        pairs.append((key, line))
    return comments, pairs


def read_properties(path: str) -> Tuple[List[str], Dict[str, str]]:
    """
    Reads a properties file and separates its comments from its entries.

    Duplicate keys are resolved like Java does: the last occurrence wins, and each
    removed earlier occurrence is logged as a warning so that it is not silent.

    @param path path of the properties file, read as ISO-8859-1
    @return a tuple of the comment lines in file order and a dict from raw key to the
            original entry line
    @raises OSError if the file cannot be opened or read
    """
    with open(path, encoding=PROPERTIES_ENCODING) as handle:
        comments, pairs = parse_properties(handle)
    entries: Dict[str, str] = {}
    for key, line in pairs:
        if key in entries:
            logging.warning("duplicate key %s, keeping the last occurrence", key)
        entries[key] = line
    return comments, entries


def verify_output(input_path: str, output_handle) -> List[str]:
    """
    Checks that the sorted output has the same content as the input, ignoring order.

    The input is compared in its collapsed form, so duplicate keys in the input are expected
    to be reduced to their last occurrence. The output must not contain duplicate keys,
    because a duplicate there would mean that the sorting lost track of an entry.

    @param input_path path of the original properties file
    @param output_handle open text file or io.StringIO with the sorted content, so that the
           same check works for a written file and for text that is printed to stdout
    @return a list of human-readable differences; empty if the contents match
    @raises OSError if the input file cannot be read
    """
    with open(input_path, encoding=PROPERTIES_ENCODING) as handle:
        in_comments, in_pairs = parse_properties(handle)
    out_comments, out_pairs = parse_properties(output_handle)

    problems: List[str] = []
    if in_comments != out_comments:
        # Comments keep their order in the output, so a plain list comparison is correct here.
        problems.append("comment lines differ")
    # dict() keeps the last occurrence, matching how duplicates are resolved in read_properties.
    expected = dict(in_pairs)
    actual = dict(out_pairs)
    if len(actual) != len(out_pairs):
        problems.append("output contains duplicate keys")
    for key in sorted(expected.keys() - actual.keys()):
        problems.append("key missing in output: %s" % key)
    for key in sorted(actual.keys() - expected.keys()):
        problems.append("key not in input: %s" % key)
    for key in sorted(expected.keys() & actual.keys()):
        if expected[key] != actual[key]:
            problems.append("content differs for key: %s" % key)
    return problems


def sort_key(key: str, mode: str) -> Tuple[str, str]:
    """
    Returns the sort key for a property key in the chosen mode.

    In the default mode, escapes are decoded, umlauts are folded to their two-letter forms
    and the result is lowercased. The exact key is the second tuple element, so keys that
    compare equal after folding keep a fixed relative order.

    @param key the raw property key as written in the file
    @param mode "ascii" for exact code point order (the order i18n_make_keys.py keeps with -s),
           any other value for the German-aware order
    @return a tuple used as sort key
    """
    if mode == "ascii":
        # Plain code-point order, identical to Java's String.compareTo. Useful when the
        # file must match a sort done by a Java tool.
        return key, key
    # Decoding first lets escaped and literal umlauts sort identically. The original key
    # is kept as the second element, so the output text is never changed by the sorting.
    decoded = UNICODE_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), key)
    # Lowercasing before folding covers the uppercase umlauts Ä, Ö and Ü as well.
    return decoded.lower().translate(UMLAUT_FOLD), key


def render(comments: List[str], entries: Dict[str, str], mode: str) -> str:
    """
    Builds the output text: comments first, then the entries in sorted order.

    @param comments comment lines to keep at the top, in file order
    @param entries dict from raw key to the original entry line
    @param mode sort mode passed to sort_key
    @return the complete file content with LF line endings, or an empty string if there
            is nothing to write
    """
    lines = list(comments)
    for key in sorted(entries, key=lambda k: sort_key(k, mode)):
        lines.append(entries[key])
    if not lines:
        # An empty input stays empty; a lone newline would be a spurious change in a diff.
        return ""
    # A trailing newline is added because POSIX text files end with one; without it, some
    # tools report the last line as incomplete and diffs show a spurious change.
    return "\n".join(lines) + "\n"


def is_same_file(path_a: str, path_b: str) -> bool:
    """
    Tells whether two paths refer to the same file.

    Paths are resolved through symlinks and compared case-insensitively where the platform
    requires it, because Windows paths differing only in case still name the same file.

    @param path_a first path
    @param path_b second path
    @return True if both paths resolve to the same location
    """
    return os.path.normcase(os.path.realpath(path_a)) == os.path.normcase(os.path.realpath(path_b))


def main(argv=None) -> int:
    """
    Entry point: sorts the given properties file to stdout or to the output file.

    Warnings go to stderr so that stdout stays a clean properties file when redirected.
    File errors become an exit code, because they are the expected failure cases of a
    command-line tool and should not produce a traceback.

    @param argv optional command-line arguments, defaults to sys.argv
    @return process exit code: 0 on success, 1 on file errors or if the output path is
            the input path, 2 if the output file does not match the input content
    """
    parser = argparse.ArgumentParser(description="Sort the entries of a Java properties file.")
    parser.add_argument("properties", help="properties file to sort")
    parser.add_argument("-o", "--output",
                        help="write the result to this file instead of stdout")
    parser.add_argument("--mode", choices=["lower", "ascii"], default="lower",
                        help="sort order: German-aware, case-insensitive (default) or exact "
                             "code point order (same as i18n_make_keys.py -s)")
    args = parser.parse_args(argv)

    # Warnings go to stderr, so that stdout stays a clean property file when it is redirected.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    # Writing to the input file would destroy the original before the check can compare
    # against it, so the check would pass while proving nothing. Such a call is refused.
    if args.output and is_same_file(args.properties, args.output):
        logging.error("output file must differ from the input file: %s", args.output)
        return 1
    try:
        comments, entries = read_properties(args.properties)
        text = render(comments, entries, args.mode)
        if args.output:
            # LF endings are fixed so the output does not change between runs.
            with open(args.output, "w", encoding=PROPERTIES_ENCODING, newline="\n") as handle:
                handle.write(text)
            # The written file is read back and compared, so that a failed or incomplete
            # write is detected instead of being reported as success.
            with open(args.output, encoding=PROPERTIES_ENCODING) as handle:
                problems = verify_output(args.properties, handle)
        else:
            # The text is verified before anything is printed, so that stdout never
            # carries a result that does not match the input.
            problems = verify_output(args.properties, io.StringIO(text))
            if not problems:
                # Writing raw bytes avoids console encoding problems on Windows.
                sys.stdout.buffer.write(text.encode(PROPERTIES_ENCODING))
        if problems:
            for problem in problems:
                logging.error("verification failed: %s", problem)
            return 2
    except OSError as exc:
        logging.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
