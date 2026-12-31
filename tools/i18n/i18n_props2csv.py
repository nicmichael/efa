#!/usr/bin/env python3
"""
Converts a Java .properties file into two text files: a UTF-8 CSV-like file and
an ISO-8859-1 text file. Python port of props2csv.pl.

Escape sequences such as \\uXXXX are decoded into the real characters in both
outputs. Comment lines are written only to the text file, because the CSV file
is meant to contain key=value entries only.

Usage: python i18n_props2csv.py <infile>
The results are written next to the input file as <infile>.csv and <infile>.txt.

Requirements: Python 3.8 or newer. Only the standard library is used,
so no packages need to be installed.

Version: 1.0.0

Changelog:
    1.0.0 (2026-12-13): Initial version. Python port of props2csv.pl.
"""

import argparse
import codecs
import os
import re
import sys
import tempfile
from pathlib import Path

# Properties files are ISO-8859-1 by specification. Reading with this codec never
# fails, and the characters that remain after reading are the raw bytes of the file.
SOURCE_ENCODING = "iso-8859-1"

# The CSV output is UTF-8, so that all characters survive regardless of the
# platform's default encoding.
CSV_ENCODING = "utf-8"

# The text output stays ISO-8859-1. Characters outside this range cannot be written,
# so the run is aborted with the line number instead of silently producing "?" characters
# that the translator would not see in the source.
TEXT_ENCODING = "iso-8859-1"

CSV_SUFFIX = ".csv"
TEXT_SUFFIX = ".txt"

# Matches a comment line; a lone "#" is deliberately not treated as a comment,
# which preserves the behaviour of the original Perl script.
COMMENT_PATTERN = re.compile(r"#.+")

# Matches a key=value entry. The key is anchored by the first '=' in the line,
# so values may contain further '=' characters without being split.
ENTRY_PATTERN = re.compile(r"[^=]+=.*")


class ConversionError(ValueError):
    """Raised when a line cannot be converted, e.g. because of a malformed escape."""


def convert_line(line):
    """
    Splits a source line into its CSV part and its text part.

    Comments only belong to the text output, so the CSV part is None for them.
    Entries belong to both outputs. Any other line belongs to neither output.

    @param line the line without its line terminator
    @return a tuple (csv_part, text_part); each element is a string or None
    """
    if COMMENT_PATTERN.match(line):
        return None, line

    match = ENTRY_PATTERN.search(line)
    if match:
        # group(0) is the complete "key=value" text, so it is reused for both outputs.
        return match.group(0), match.group(0)

    return None, None


def decode_escapes(text, source, line_number):
    """
    Replaces Java-style escape sequences such as \\uXXXX with the characters they denote.

    Python's unicode_escape codec works on bytes. The text is therefore encoded back
    to ISO-8859-1 first, which restores the original bytes exactly, because every
    character was read with that codec.

    A malformed escape is reported as a warning and the line is kept unchanged, so a
    single broken entry does not stop the conversion of the rest of the file.

    @param text the raw text of one line
    @param source the file name, used in warning messages
    @param line_number the line number, used in warning messages
    @return the decoded text, or the original text if decoding failed
    """
    try:
        return codecs.decode(text.encode(SOURCE_ENCODING), "unicode_escape")
    except UnicodeDecodeError as exc:
        print("Warning: %s:%d: invalid escape sequence, line kept unchanged: %r (%s)"
              % (source, line_number, text, exc), file=sys.stderr)
        return text


def check_encodable(text, encoding, source, line_number):
    """
    Verifies that a decoded line can be written in the given encoding.

    Escapes such as \\ud800 or \\u20ac decode to characters that the target encoding may
    not represent. Checking here reports the exact line and entry, instead of failing
    later during the write when that position is no longer known.

    @param text the decoded text of one line
    @param encoding the target encoding, e.g. "utf-8" or "iso-8859-1"
    @param source the file name, used in error messages
    @param line_number the line number, used in error messages
    @return the text unchanged
    @throws ConversionError if the text cannot be encoded in the given encoding
    """
    try:
        text.encode(encoding)
    except UnicodeEncodeError as exc:
        raise ConversionError("%s:%d: character cannot be encoded as %s: %r (%s)"
                              % (source, line_number, encoding, text, exc)) from exc
    return text


def collect_lines(source):
    """
    Reads the source file and builds the lines for both outputs in memory.

    Everything is converted before anything is written. A malformed line then stops
    the run without leaving behind outputs that were only partly generated.

    @param source path of the properties input file
    @return a tuple (csv_lines, text_lines) of decoded lines without terminators
    @throws ConversionError if a line cannot be converted
    @throws OSError if the input cannot be read
    """
    csv_lines = []
    text_lines = []
    with source.open("r", encoding=SOURCE_ENCODING, newline="") as src:
        for line_number, raw_line in enumerate(src, start=1):
            line = raw_line.rstrip("\r\n")
            csv_part, text_part = convert_line(line)
            if csv_part is None and text_part is None:
                # Blank lines are normal separators in .properties files, so they are
                # skipped without a warning; any other dropped line is reported.
                if line.strip():
                    print("Warning: %s:%d: no '=' found, line skipped: %r"
                          % (source, line_number, line), file=sys.stderr)
                continue
            # Entries carry the same text for both outputs, so the line is decoded once.
            # Decoding it per output would report a malformed escape twice.
            decoded = decode_escapes(text_part, source, line_number)
            if csv_part is not None:
                csv_lines.append(check_encodable(decoded, CSV_ENCODING, source, line_number))
            text_lines.append(check_encodable(decoded, TEXT_ENCODING, source, line_number))
    return csv_lines, text_lines


def write_temporary(target, lines, encoding, errors):
    """
    Writes lines to a temporary file next to the target and returns its path.

    The temporary file is created in the target directory, because os.replace() is
    only atomic within one filesystem. The caller moves it into place once all
    outputs have been written successfully.

    @param target the final path, used to pick the directory and the name prefix
    @param lines the lines to write, without line terminators
    @param encoding the output encoding
    @param errors the error handler for characters the encoding cannot represent
    @return the path of the temporary file
    @throws OSError if the file cannot be written
    """
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding=encoding, errors=errors, newline="\n") as dst:
            for line in lines:
                dst.write(line + "\n")
    except BaseException:
        # Removing the partial file on any failure keeps stray *.tmp files out of the directory.
        tmp_path.unlink(missing_ok=True)
        raise
    return tmp_path


def convert_file(source):
    """
    Converts the properties file into the CSV and the text output.

    Both outputs are written to temporary files first and moved into place only after
    both succeeded. A failure therefore never leaves one new output next to an old one
    that no longer matches it.

    @param source path of the properties input file
    @return a tuple (csv_path, text_path) of the written files
    @throws ConversionError if a line cannot be converted
    @throws OSError if the input cannot be read or the outputs cannot be written
    """
    csv_path = source.with_name(source.name + CSV_SUFFIX)
    text_path = source.with_name(source.name + TEXT_SUFFIX)

    csv_lines, text_lines = collect_lines(source)

    csv_tmp = write_temporary(csv_path, csv_lines, CSV_ENCODING, "strict")
    try:
        text_tmp = write_temporary(text_path, text_lines, TEXT_ENCODING, "strict")
    except BaseException:
        csv_tmp.unlink(missing_ok=True)
        raise

    os.replace(csv_tmp, csv_path)
    os.replace(text_tmp, text_path)
    return csv_path, text_path


def main(argv=None):
    """
    Entry point of the converter.

    @param argv optional command-line arguments, defaults to sys.argv
    @return process exit code: 0 on success, 1 on failure
    """
    parser = argparse.ArgumentParser(
        description="Convert a Java .properties file into a UTF-8 CSV file and an ISO-8859-1 text file."
    )
    parser.add_argument("infile", type=Path, help="properties input file")
    args = parser.parse_args(argv)

    # Checking up front gives a clear message instead of a low-level I/O error.
    if not args.infile.is_file():
        print("Error: cannot open %s" % args.infile, file=sys.stderr)
        return 1

    print("Creating %s%s ..." % (args.infile, CSV_SUFFIX))
    print("Creating %s%s ..." % (args.infile, TEXT_SUFFIX))
    try:
        convert_file(args.infile)
    except (ConversionError, OSError) as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1

    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
