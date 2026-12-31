#!/usr/bin/env python3
"""
Reports for every .java file below a directory whether it is marked as i18n complete.

Python port of find_i18n_status.pl. A file counts as complete when a line of it
contains the marker "@i18n complete". The result is printed sorted by path.

Usage: python i18n_find_status.py [root]
The default root is the current directory.

Requirements: Python 3.8 or newer. Only the standard library is used,
so no packages need to be installed.

Version: 1.0.0

Changelog:
    1.0.0 (2026-12-13): Initial version. Python port of find_i18n_status.pl.
"""

import argparse
import os
import sys
from pathlib import Path
from typing import Dict

COMPLETE_MARKER = "@i18n complete"

# Source files are read as ISO-8859-1, which never fails on any byte sequence. A file
# with foreign bytes therefore cannot abort the scan, and the ASCII marker still matches.
SOURCE_ENCODING = "iso-8859-1"


def is_complete(path):
    """
    Checks whether a source file contains the completion marker.

    The file is read line by line and reading stops at the first match, so large files
    are not loaded into memory and no time is spent after the answer is known.

    @param path the source file to check
    @return True if the marker occurs in the file, otherwise False
    @throws OSError if the file cannot be read
    """
    with open(path, "r", encoding=SOURCE_ENCODING) as handle:
        for line in handle:
            if COMPLETE_MARKER in line:
                return True
    return False


def collect_status(directory, status):
    """
    Records the completion state of all .java files below a directory, recursively.

    Entries are visited in sorted order, so the traversal is deterministic. Hidden
    directories are not treated specially, which matches the original script.

    @param directory the directory to scan; paths are built with forward slashes
    @param status the dict to fill with path to completion state, updated in place
    @throws OSError if a directory or file cannot be read
    """
    with os.scandir(directory) as iterator:
        children = sorted(iterator, key=lambda entry: entry.name)
    for entry in children:
        path = "%s/%s" % (directory, entry.name)
        if entry.is_dir():
            collect_status(path, status)
        elif entry.name.lower().endswith(".java"):
            status[path] = is_complete(path)


def main(argv=None):
    """
    Entry point: scans the directory tree and prints the status of every source file.

    Output is written with backslash escapes for characters the console cannot show,
    because file names may contain characters outside the console code page. File
    errors are turned into an exit code instead of a traceback.

    @param argv optional command-line arguments, defaults to sys.argv
    @return process exit code: 0 on success, 1 on file errors
    """
    parser = argparse.ArgumentParser(
        description="Report for every .java file whether it is marked as i18n complete."
    )
    parser.add_argument("root", nargs="?", default=".", help="directory to scan (default: current directory)")
    args = parser.parse_args(argv)

    if not Path(args.root).is_dir():
        print("Error: cannot open directory: %s" % args.root, file=sys.stderr)
        return 1

    # Console code pages cannot show every file name, and a UnicodeEncodeError would stop
    # the report halfway. Escaping such characters keeps the report complete.
    sys.stdout.reconfigure(errors="backslashreplace")

    status: Dict[str, bool] = {}
    try:
        collect_status(args.root, status)
    except OSError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1

    for path in sorted(status):
        print("%-68s - %s" % (path, "completed" if status[path] else "open"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
