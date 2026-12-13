#!/usr/bin/env python3
"""Sort the entries of a Java .properties file into a deterministic order.

Leading comment lines are kept, every key is written once in the chosen order,
and the original text of each entry is preserved, so a diff against the generator
output shows only real changes.

Requirements: Python 3.6 or newer. Only the standard library is used,
so no packages need to be installed.

Version: 1.0.0

Changelog:
    1.0.0 (2026-12-13): Initial version.
"""

import argparse
import logging
import sys
from typing import Dict, Iterator, List, Tuple

# Java properties files are ISO-8859-1 by specification. Reading and writing with
# the same encoding keeps \uXXXX escapes and all other bytes exactly as they were.
PROPERTIES_ENCODING = "iso-8859-1"


def logical_lines(handle) -> Iterator[str]:
    """
    Yields the logical lines of a properties file, joining continuation lines.

    Java treats a line ending in an unescaped backslash as continued on the next line.
    Joining such lines keeps a multi-line value together, so it is sorted as one entry
    instead of being split into unrelated lines.

    @param handle an open text file with the properties content
    @return an iterator of logical lines without line terminators
    """
    # Java treats a line ending in an odd number of backslashes as continued on the next line.
    # Joining such lines keeps a multi-line value together as one entry, so it is not split
    # and sorted as two unrelated lines.
    pending = None
    for raw in handle:
        # Line endings are stripped here so that the output always uses the single
        # line-ending style chosen in main(), regardless of the input file.
        line = raw.rstrip("\r\n")
        if pending is not None:
            # Leading whitespace of a continuation line is ignored by Java, so it is
            # removed here to produce the same value that Java would read.
            line = pending + line.lstrip()
            pending = None
        # Only an odd number of trailing backslashes continues a line; an even number
        # is an escaped backslash that ends the value.
        trailing = len(line) - len(line.rstrip("\\"))
        if trailing % 2 == 1:
            # The continuation backslash itself is removed, because it is syntax and not part of the value.
            pending = line[:-1]
            continue
        yield line
    if pending is not None:
        # A file that ends with a continuation backslash still contains that entry, so it is
        # emitted instead of being silently dropped.
        yield pending


def read_properties(path: str) -> Tuple[List[str], Dict[str, str]]:
    comments: List[str] = []
    entries: Dict[str, str] = {}
    with open(path, encoding=PROPERTIES_ENCODING) as handle:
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
            # Java uses the first unescaped separator; the generator never writes "=" into a key,
            # so the first "=" is the separator here too.
            key = stripped.split("=", 1)[0]
            if key in entries:
                # Java loads the last occurrence, so the last one wins here as well. Warning
                # makes the removal of the earlier duplicate visible instead of silent.
                logging.warning("duplicate key %s, keeping the last occurrence", key)
            # The whole original line is stored, not a re-built "key=value" string,
            # so that spacing and escapes in the value are preserved exactly.
            entries[key] = line
    return comments, entries


def sort_key(key: str, mode: str) -> Tuple[str, str]:
    """
    Returns the sort key for a property key in the chosen mode.

    Case-insensitive ordering matches the generator output. The exact key is the second
    tuple element, so keys that differ only in case keep a fixed relative order.

    @param key the property key
    @param mode "ascii" for code point order, any other value for case-insensitive order
    @return a tuple used as sort key
    """
    if mode == "ascii":
        # Plain code-point order, identical to Java's String.compareTo. Useful when the
        # file must match a sort done by a Java tool.
        return key, key
    # Case-insensitive order matches the generator; the exact key breaks ties so that
    # keys differing only in case always appear in the same order.
    return key.lower(), key


def render(comments: List[str], entries: Dict[str, str], mode: str) -> str:
    # Comments come first, so the file header stays at the top as in the generator output.
    lines = list(comments)
    for key in sorted(entries, key=lambda k: sort_key(k, mode)):
        lines.append(entries[key])
    # A trailing newline is added because POSIX text files end with one; without it, some
    # tools report the last line as incomplete and diffs show a spurious change.
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    """
    Entry point: sorts the given properties file to stdout or to the output file.

    Warnings go to stderr so that stdout stays a clean properties file when redirected.
    File errors become an exit code, because they are the expected failure cases of a
    command-line tool and should not produce a traceback.

    @param argv optional command-line arguments, defaults to sys.argv
    @return process exit code: 0 on success, 1 on file errors
    """
    parser = argparse.ArgumentParser(description="Sort the entries of a Java properties file.")
    parser.add_argument("properties", help="properties file to sort")
    parser.add_argument("-o", "--output",
                        help="write the result to this file instead of stdout")
    parser.add_argument("--mode", choices=["lower", "ascii"], default="lower",
                        help="sort order: case-insensitive (default) or plain ASCII")
    args = parser.parse_args(argv)

    # Warnings go to stderr, so that stdout stays a clean property file when it is redirected.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    try:
        comments, entries = read_properties(args.properties)
        text = render(comments, entries, args.mode)
        if args.output:
            # LF endings are fixed so the output does not change between runs.
            with open(args.output, "w", encoding=PROPERTIES_ENCODING, newline="\n") as handle:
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
