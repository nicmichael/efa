#!/usr/bin/env python3
"""
Converts an ISO-8859-1 encoded text file into a Java .properties file.

The output is pure ASCII: every non-ASCII character is written as a \\uXXXX escape,
because java.util.Properties only understands this escape form.

Usage: python i18n_isotxt2props.py <infile>
The result is written next to the input file as <infile>.properties.

Requirements: Python 3.8 or newer. Only the standard library is used,
so no packages need to be installed.

Version: 1.0.0

Changelog:
    1.0.0 (2026-12-13): Initial version. Python port of isotxt2props.pl.
"""

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

# The source files are ISO-8859-1; decoding them with this codec never fails,
# because every byte maps to exactly one code point in the range 0-255.
SOURCE_ENCODING = "iso-8859-1"

# Java's Properties format is plain ASCII once escaped, so the output uses ASCII
# to avoid any dependence on the default encoding of the reading application.
TARGET_ENCODING = "ascii"

OUTPUT_SUFFIX = ".properties"

# Matches a comment line; a lone "#" is deliberately not treated as a comment,
# which preserves the behaviour of the original Perl script.
COMMENT_PATTERN = re.compile(r"#.+")

# Matches a key=value entry. The key is anchored by the first '=' in the line,
# so values may contain further '=' characters without being split.
ENTRY_PATTERN = re.compile(r"[^=]+=.*")


def escape_non_ascii(text):
    """
    Replaces every character above 7-bit ASCII with a Java unicode escape.

    Java's Properties.load() reads \\uXXXX sequences but not Python-style \\xXX
    sequences, so this format is used instead of Python's unicode_escape codec.

    @param text the text to escape
    @return the text containing only ASCII characters
    """
    return "".join(
        ch if ord(ch) < 0x80 else "\\u%04x" % ord(ch)
        for ch in text
    )


def convert_line(line):
    """
    Converts a single source line into a properties line.

    Comments are passed through unchanged, entries are kept as-is, and any other
    line is dropped, because it cannot be represented as a valid properties entry.

    @param line the line without its line terminator
    @return the converted line, or None if the line must be skipped
    """
    if COMMENT_PATTERN.match(line):
        return line

    match = ENTRY_PATTERN.search(line)
    if match:
        # group(0) is the complete "key=value" text, so it is reused directly
        # instead of rebuilding it from its parts.
        return match.group(0)

    return None


def convert_file(source):
    """
    Reads the source file and writes the converted properties file next to it.

    The output is written line by line, so memory use stays constant regardless
    of the input size. Skipped lines are reported on stderr with their line number,
    because silently dropped entries would otherwise go unnoticed during QA.

    The result is first written to a temporary file in the target directory and
    then moved into place. An existing .properties file therefore survives intact
    if the conversion fails halfway. The temporary file must live in the same
    directory, because os.replace() is only atomic within one filesystem.

    @param source path of the ISO-8859-1 input file
    @return path of the written .properties file
    @throws OSError if the input cannot be read or the output cannot be written
    """
    target = source.with_name(source.name + OUTPUT_SUFFIX)

    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        # newline="" on the reader keeps the original line terminators visible, so
        # the terminator can be removed explicitly and a consistent one written back.
        with source.open("r", encoding=SOURCE_ENCODING, newline="") as src, \
                os.fdopen(fd, "w", encoding=TARGET_ENCODING, newline="\n") as dst:
            for line_number, raw_line in enumerate(src, start=1):
                line = raw_line.rstrip("\r\n")
                converted = convert_line(line)
                if converted is None:
                    # Blank lines are normal separators in .properties files, so they
                    # are skipped without a warning; any other dropped line is reported.
                    if line.strip():
                        print(f"Warning: {source}:{line_number}: no '=' found, line skipped: {line!r}",
                              file=sys.stderr)
                    continue
                # Every converted line is terminated so that the entries stay separate
                # lines in the properties file; concatenated entries would be unreadable.
                dst.write(escape_non_ascii(converted) + "\n")

        os.replace(tmp_path, target)
    except BaseException:
        # Removing the partial temporary file on any failure, including interrupts,
        # keeps stray *.tmp files from accumulating next to the real output.
        tmp_path.unlink(missing_ok=True)
        raise

    return target


def main(argv=None):
    """
    Entry point of the converter.

    @param argv optional command-line arguments, defaults to sys.argv
    @return process exit code: 0 on success, 1 on failure
    """
    parser = argparse.ArgumentParser(
        description="Convert an ISO-8859-1 text file into a Java .properties file."
    )
    parser.add_argument("infile", type=Path, help="ISO-8859-1 input file")
    args = parser.parse_args(argv)

    # Checking up front gives a clear message instead of a low-level I/O error.
    if not args.infile.is_file():
        print(f"Error: cannot open {args.infile}", file=sys.stderr)
        return 1

    print(f"Creating {args.infile}{OUTPUT_SUFFIX} ...")
    try:
        convert_file(args.infile)
    except OSError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
