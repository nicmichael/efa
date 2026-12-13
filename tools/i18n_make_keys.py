#!/usr/bin/env python3
"""Create or update a Java property file from International.getString/getMessage calls.

Python port of make_i18n_keys.pl. Scans all .java files below the current
directory, including calls whose arguments span several lines.

Requirements: Python 3.7 or newer. Only the standard library is used,
so no packages need to be installed.

Version: 2.0.3

Changelog:
    2.0.3 (2026-12-13): Changes to version 2.0.2:
        - Keys of the existing properties file are unescaped like values, so an escaped
          character such as backslash-exclamation mark is matched against the source key
          instead of being reported as removed and added.
    2.0.2 (2026-12-13): Changes to version 2.0.1:
        - Java unicode escapes (backslash-u followed by four hex digits) in the source are decoded
          before keys and texts are built, so "Reservierung_f<u-escape 00fc>r_{boat}" is no longer
          reported as a new key.
    2.0.1 (2026-12-13): Changes to version 2.0.0:
        - Header and other comments of the existing file are kept in the update file. Only the
          outdated "# removed keys in" comment is dropped.
    2.0.0 (2026-12-13): Changes to version 1.3.0:
        - The script writes three files next to the properties file: <name>.update.properties
          (the existing file with new entries inserted at their sorted position), <name>.added.properties
          (new entries only) and <name>.removed.properties (removed entries only).
        - Removed entries stay in the update file, so the update file can replace the source file.
        - Lines of the existing file are copied unchanged, so their escapes and order are kept.
        - Generator marker comments ("# file:", "# new keys", "# removed keys") are dropped.
          (Changed in 2.0.1: only "# removed keys" is dropped now.)
        - Options -u, -s, -f and -r were removed, because the three files replace them.
    1.3.0 (2026-12-13): Changes to version 1.2.0:
        - Keys that occur only inside Java comments are no longer created as new keys.
        - Keys that occur inside Java comments are not reported as removed, so they stay
          in the result.
        - Constants declared inside comments are ignored when resolving dynamic keys.
    1.2.0 (2026-12-13): Changes to the initial version:
        - The default output is sorted with the same rule as i18n_sort_properties.py (umlauts
          folded, escapes decoded, case-insensitive). The rule is copied, not imported, so this
          script runs on its own. With -s the exact key order is kept.
    1.1.0 (2026-12-13): Changes to the initial version:
        - Calls whose method name and parenthesis are split across lines are recognised.
        - Keys in the properties file are unescaped like values, so escaped and literal
          umlauts match and are no longer reported as new and removed.
        - Dynamic keys that name a final String constant are resolved to its literal value.
          Resolution uses the declaration in the same file first, otherwise a constant
          declared exactly once in the whole project.
        - Names that are also declared as non-final String variables in the same file are
          not resolved, because their value is not known statically.
        - Every method is documented.
    1.0.0 (2026-12-13): Initial version. Python port of make_i18n_keys.pl.
"""

import argparse
import logging
import os
import re
import sys
from dataclasses import dataclass
from enum import IntEnum
from typing import Dict, Iterator, List, Optional, Set, Tuple

# Java properties files are ISO-8859-1 by specification; characters outside
# this range must be stored as \uXXXX escapes.
PROPERTIES_ENCODING = "iso-8859-1"

# Java sources are assumed to be UTF-8 (confirmed by the project owner).
SOURCE_ENCODING = "utf-8"

# Java is case-sensitive, so the class name must match exactly. The group captures
# the method name (getString, getStringWithMnemonic, getMessage, ...). Whitespace and
# line breaks are allowed around the dot, because chained calls are often split across lines.
CALL_PATTERN = re.compile(r"International\s*\.\s*(getString\w*|getMessage)\s*\(")

UNICODE_ESCAPE_PATTERN = re.compile(r"\\u([0-9a-fA-F]{4})")

# Any properties escape: either a Unicode escape (group 1) or a backslash followed by any
# other character (group 2). Properties files may escape ordinary characters such as "!"
# or ":", so both forms are needed to read the keys exactly as Java does.
KEY_ESCAPE_PATTERN = re.compile(r"\\(?:u([0-9a-fA-F]{4})|(.))", re.DOTALL)


# German umlauts are sorted as their two-letter transliteration, so that a key starting
# with "Ä" is found among the "AE" keys. ß is sorted as "ss". This is a copy of the rule in
# i18n_sort_properties.py; both must stay identical so that the generated file order matches.
UMLAUT_FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})

# The "removed keys in" comment written by the old generator lists an outdated review state,
# so it is dropped from the update file. All other comments, including the header lines,
# are kept as they are. The pattern matches only at the start of a line.
REMOVED_KEYS_COMMENT_PATTERN = re.compile(r"# removed keys in ")

CHOICE_PATTERN = re.compile(r", *choice *,")
ARGUMENT_INDEX_PATTERN = re.compile(r"^[^,]+,")

# A plain Java identifier, used to recognise a reference to a String constant as argument.
IDENTIFIER_PATTERN = re.compile(r"[A-Za-z_$][\w$]*")

# Only "final String" declarations are collected as constants, because a non-final String
# may change at runtime, so its literal value would not be the key used at runtime.
# Java allows "static" before or after "final" (e.g. "final static"), so both orders are
# accepted; otherwise such constants would silently stay unresolved.
STRING_CONSTANT_PATTERN = re.compile(r"\b(?:static\s+)*final\s+(?:static\s+)*String\s+([A-Za-z_$][\w$]*)\s*=\s*")

# Every String-typed name followed by a declaration end ("=", ";", "," or ")"): fields,
# locals and parameters alike. Counting these per name reveals non-final variables that
# share a name with a constant. Array types and method declarations are not matched.
STRING_DECLARATION_PATTERN = re.compile(r"\bString\s+([A-Za-z_$][\w$]*)\s*[=;,)]")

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


@dataclass
class ConstantInfo:
    """
    The String constant declarations of one Java source file.

    declared maps each constant name to the list of its declared literal values (None where
    the initialiser is not a literal). shadowed holds names that also occur as non-final
    String variables or parameters in the same file.
    """
    declared: Dict[str, List[Optional[str]]]
    shadowed: Set[str]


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
    """
    Reads one double-quoted string literal and returns its content without the quotes.

    Escape sequences are kept verbatim, because keys and texts are derived from the source
    as written and the later conversion steps depend on that.

    @param text the complete Java source text
    @param pos the position of the opening quote
    @return a tuple of the raw literal content and the position after the closing quote
    @throws ValueError if the literal is not terminated on the same line
    """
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


def parse_literal_concatenation(text: str, pos: int) -> Tuple[Optional[str], int]:
    """
    Reads one or more string literals joined with "+".

    Concatenated literals form one logical text, as the Java compiler would join them.
    A concatenation with a variable makes the text unknown at build time, so None is returned.

    @param text the complete Java source text
    @param pos the position of the opening quote of the first literal
    @return a tuple of the joined text (or None if dynamic) and the position after it
    @throws ValueError if a string literal is unterminated
    """
    parts: List[str] = []
    length = len(text)
    while True:
        literal, pos = parse_string_literal(text, pos)
        parts.append(literal)
        pos = skip_whitespace_and_comments(text, pos)
        if pos >= length or text[pos] != "+":
            return "".join(parts), pos
        pos = skip_whitespace_and_comments(text, pos + 1)
        if pos >= length or text[pos] != '"':
            # Concatenation with a variable: the final text is unknown at build time.
            return None, pos


def parse_constant_reference(text: str, pos: int, constants: Dict[str, str]) -> Tuple[Optional[str], int]:
    """
    Resolves an argument that is a bare identifier naming a known String constant.

    The identifier must be followed directly by "," or ")". Anything else, such as a method
    call or a field access, is an expression whose value cannot be known statically.

    @param text the complete Java source text
    @param pos the position of the argument, after whitespace
    @param constants the String constants of the same source file
    @return a tuple of the constant's value (or None if unknown) and the position where
            the argument ends
    """
    match = IDENTIFIER_PATTERN.match(text, pos)
    if match is None:
        return None, pos
    end = skip_whitespace_and_comments(text, match.end())
    if end >= len(text) or text[end] not in ",)":
        return None, pos
    return constants.get(match.group(0)), end


def parse_arguments(text: str, pos: int, max_args: int, constants: Dict[str, str]) -> List[Optional[str]]:
    """
    Reads up to max_args comma-separated arguments of a call.

    Only literal strings, or references to String constants of the same file, can become
    keys at build time. Any other argument is reported as None, so the caller can skip it
    instead of guessing its value.

    @param text the complete Java source text
    @param pos the position directly after the opening parenthesis
    @param max_args the maximum number of arguments to read
    @param constants the String constants of the same source file
    @return the arguments in order, where None marks an argument that cannot be resolved
    @throws ValueError if a string literal inside the arguments is unterminated
    """
    # The argument list ends at the first unresolvable argument, because the position of
    # any following argument would be unknown.
    args: List[Optional[str]] = []
    length = len(text)
    while len(args) < max_args:
        pos = skip_whitespace_and_comments(text, pos)
        if pos < length and text[pos] == '"':
            value, pos = parse_literal_concatenation(text, pos)
        else:
            value, pos = parse_constant_reference(text, pos, constants)
        args.append(value)
        if value is None:
            break
        pos = skip_whitespace_and_comments(text, pos)
        if pos >= length or text[pos] != ",":
            # A closing parenthesis (or anything unexpected) ends the argument list.
            break
        pos += 1
    return args


def read_constant_value(text: str, pos: int) -> Optional[str]:
    """
    Reads the value of a String constant initialiser, if it is a literal.

    @param text the complete Java source text
    @param pos the position directly after the "=" of the declaration
    @return the literal value, or None if the initialiser is not a plain literal
    """
    pos = skip_whitespace_and_comments(text, pos)
    if pos >= len(text) or text[pos] != '"':
        return None
    try:
        value, _ = parse_literal_concatenation(text, pos)
    except ValueError:
        return None
    return value


def collect_constant_info(text: str) -> ConstantInfo:
    """
    Collects the final String constant declarations of one Java source file.

    Every declaration is recorded, including repeated ones, because a name declared twice
    would have a scope-dependent value and must not be resolved elsewhere either.

    @param text the complete Java source text
    @return the constant declarations and the names shadowed by non-final String variables
    """
    declared: Dict[str, List[Optional[str]]] = {}
    for match in STRING_CONSTANT_PATTERN.finditer(text):
        declared.setdefault(match.group(1), []).append(read_constant_value(text, match.end()))

    # A String-typed name that appears more often than it is declared as a final constant
    # means a non-final variable or parameter of the same name exists in this file, so a
    # reference to that name must not be resolved to a project constant.
    string_counts: Dict[str, int] = {}
    for match in STRING_DECLARATION_PATTERN.finditer(text):
        name = match.group(1)
        string_counts[name] = string_counts.get(name, 0) + 1
    shadowed = {name for name, count in string_counts.items()
                if count > len(declared.get(name, []))}
    return ConstantInfo(declared, shadowed)


def resolve_file_constants(info: ConstantInfo, index: Dict[str, List[Optional[str]]]) -> Dict[str, str]:
    """
    Determines which constant names can be resolved within one Java source file.

    A constant declared in the file itself takes precedence over constants of other files,
    because the Java compiler binds the reference to that declaration. For names declared
    only elsewhere, the project-wide declaration is used, but only if it is the single
    declaration of that name in the whole project; otherwise the value is ambiguous.

    @param info the constant declarations of this file
    @param index all declarations of the project, keyed by constant name
    @return a dict from constant name to its literal value, containing only resolvable names
    """
    resolved: Dict[str, str] = {}
    for name, values in index.items():
        if name in info.shadowed:
            continue
        # Local declarations decide if present; the project-wide list is only used otherwise.
        candidates = info.declared.get(name, values)
        if len(candidates) == 1 and candidates[0] is not None:
            resolved[name] = candidates[0]
    return resolved


def blank_out(segment: str) -> str:
    """
    Replaces every character of a segment with a space, keeping line breaks.

    @param segment the text to blank out
    @return a string of the same length with spaces instead of characters
    """
    # Line breaks are kept so that line numbers computed on a blanked view stay correct.
    return "".join("\n" if char == "\n" else " " for char in segment)


def split_code_and_comments(text: str) -> Tuple[str, str]:
    """
    Separates Java source into a code view and a comment view of equal length.

    Each view keeps its own characters at their original positions and replaces the other
    characters with spaces. String and character literals belong to the code, so a "//"
    inside a literal such as an URL does not start a comment.

    @param text the complete Java source text
    @return a tuple (code, comments) with the same length and line breaks as the input
    """
    # Both views share the positions of the original file, so any match in one view
    # can be reported with the line number of the original source.
    code: List[str] = []
    comments: List[str] = []
    length = len(text)
    pos = 0
    while pos < length:
        is_comment = False
        if text.startswith("//", pos):
            # A line comment ends at the line break, which itself stays in the code view.
            end = text.find("\n", pos)
            end = length if end == -1 else end
            is_comment = True
        elif text.startswith("/*", pos):
            end = text.find("*/", pos + 2)
            end = length if end == -1 else end + 2
            is_comment = True
        elif text[pos] in "\"'":
            # Literals are scanned as a whole, so that comment markers inside them are
            # not mistaken for the start of a comment. Escape pairs are skipped as units.
            quote = text[pos]
            end = pos + 1
            while end < length and text[end] != quote and text[end] != "\n":
                end += 2 if text[end] == "\\" else 1
            end = min(end + 1, length)
        else:
            # Ordinary code is taken one character at a time, so that the next comment
            # marker is detected right after it.
            end = pos + 1

        segment = text[pos:end]
        if is_comment:
            code.append(blank_out(segment))
            comments.append(segment)
        else:
            code.append(segment)
            comments.append(blank_out(segment))
        pos = end
    return "".join(code), "".join(comments)


def find_calls(text: str, source_name: str,
               constants: Dict[str, str]) -> Iterator[Tuple[str, List[Optional[str]], int]]:
    """
    Finds all translatable calls in a Java source text and parses their arguments.

    Calls whose arguments cannot be parsed are logged and skipped, so one malformed call does
    not stop the scan of the rest of the file.

    @param text the complete Java source text
    @param source_name the file name used in log messages
    @param constants the resolvable String constants of the file
    @return a generator of tuples (method name, parsed arguments, line number)
    """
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
            args = parse_arguments(text, match.end(), max_args, constants)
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
    """
    Converts the placeholders of a MessageFormat text to sequentially numbered form.

    @param txt the text of a getMessage call as written in the source
    @return the text with renumbered placeholders and doubled quotes around quoted placeholders
    """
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
    """
    Converts the Java escapes and the mnemonic markers of a text to properties conventions.

    @param txt the text as written in the source
    @return the converted text, or the fixed translation if one is defined for it
    """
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
    """
    Adds a key found in the source to the entries, or marks an existing key as used.

    @param entries the entries collected so far; updated in place
    @param key the property key
    @param text the default text for the key
    @param source_name the source file in which the key was found
    """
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


def collect_source(path: str, text: str, constants: Dict[str, str], entries: Dict[str, Entry]) -> None:
    """
    Scans the text of one Java source file and registers all keys found in it.

    Calls with dynamic keys are reported, because they cannot be translated statically.

    @param path the path of the Java file
    @param text the complete source text, already decoded
    @param constants the String constants resolvable in this file
    @param entries the entries collected so far; updated in place
    """
    # Forward slashes keep the "# file:" comments identical across operating systems,
    # so a properties file generated on Windows matches one generated on Linux.
    source_name = path.replace(os.sep, "/")
    logging.debug("Scanning %s", source_name)
    for method, args, line in find_calls(text, source_name, constants):
        if not args or args[0] is None:
            # Unresolvable keys cannot be translated statically, so they are reported for manual review.
            logging.warning("%s:%d: dynamic key ignored", source_name, line)
            continue
        result = build_key_and_text(method, args)
        if result is None:
            logging.debug("Skipped empty text at %s:%d", source_name, line)
            continue
        key, text_value = result
        register(entries, key, text_value, source_name)


def read_java_sources(root: str) -> List[Tuple[str, str]]:
    """
    Reads all Java sources below a directory tree.

    The file is read as UTF-8, because the project sources are known to be UTF-8.
    A file that cannot be decoded is reported and skipped, so one broken file does not hide
    the results of all others.

    @param root the directory to search, searched recursively
    @return a list of tuples (path, text) in a deterministic order
    @throws OSError if a directory or file cannot be read
    """
    sources: List[Tuple[str, str]] = []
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
                with open(path, encoding=SOURCE_ENCODING) as handle:
                    sources.append((path, handle.read()))
            except UnicodeDecodeError as exc:
                logging.error("cannot decode %s: %s", path, exc)
    return sources


def collect_sources(root: str, entries: Dict[str, Entry]) -> None:
    """
    Collects the keys of all Java sources below a directory tree.

    All files are read first, because a constant may be declared in a file that is scanned
    later. Constants are then resolved per file against the project-wide declarations.

    @param root the directory to search, searched recursively
    @param entries the entries collected so far; updated in place
    @throws OSError if a directory or file cannot be read
    """
    sources = read_java_sources(root)
    # Commented-out code is not compiled, so only the code view is used for constants and
    # for creating new keys; the comment view is used separately below.
    views = {path: split_code_and_comments(text) for path, text in sources}
    infos = {path: collect_constant_info(code) for path, (code, _comments) in views.items()}

    # The project-wide index is needed so that a constant used in one file but declared in
    # another can be resolved; without it, such references would be reported as dynamic.
    index: Dict[str, List[Optional[str]]] = {}
    for info in infos.values():
        for name, values in info.declared.items():
            index.setdefault(name, []).extend(values)

    comment_keys: Set[str] = set()
    for path, (code, comments) in views.items():
        constants = resolve_file_constants(infos[path], index)
        collect_source(path, code, constants, entries)
        comment_keys |= collect_comment_keys(path, comments, constants)

    # A key that exists only in the properties file but is still mentioned in a comment is kept
    # as found, so that commented-out code does not cause it to be reported as removed.
    # Keys that occur only in comments are never created, so they are not added here.
    for key in comment_keys:
        entry = entries.get(key)
        if entry is not None and entry.status == Status.REMOVED:
            entry.status = Status.FOUND


def collect_comment_keys(path: str, comments: str, constants: Dict[str, str]) -> Set[str]:
    """
    Collects the keys of translatable calls that occur inside comments of one Java file.

    Calls in comments are never compiled, so they must not create keys. Their keys are
    returned only so that existing keys referenced by a comment are not reported as removed.

    @param path the path of the Java file
    @param comments the comment view of the source, as returned by split_code_and_comments
    @param constants the String constants resolvable in this file
    @return the set of keys found in comments
    """
    source_name = path.replace(os.sep, "/")
    keys: Set[str] = set()
    for method, args, _line in find_calls(comments, source_name, constants):
        # Unresolvable arguments are skipped silently here, because they are not part of the
        # compiled code and must not produce warnings about commented-out calls.
        if not args or args[0] is None:
            continue
        result = build_key_and_text(method, args)
        if result is not None:
            keys.add(result[0])
    return keys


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


def unescape_key(raw: str) -> str:
    """
    Decodes all escapes of a property key, so that it can be compared with source keys.

    A backslash before an ordinary character is removed, as the properties format specifies.
    The whole key is decoded in one pass, so that an escaped backslash is not read again as
    the start of another escape.

    @param raw the key as written in the properties file
    @return the key with all escapes replaced by their characters
    """
    # One pass is needed: decoding Unicode escapes first and removing backslashes afterwards
    # would misread an escaped backslash that is followed by "u".
    decoded = KEY_ESCAPE_PATTERN.sub(
        lambda m: chr(int(m.group(1), 16)) if m.group(1) is not None else m.group(2), raw)
    # Surrogate pairs are combined as in unescape_unicode, so the key is a single character sequence.
    return decoded.encode("utf-16", "surrogatepass").decode("utf-16", "surrogatepass")


def escape_value(value: str, keep_latin1: bool) -> str:
    """
    Escapes a text so that it can be written into a properties file.

    @param value the text to escape
    @param keep_latin1 if True, characters up to U+00FF are kept unescaped
    @return the escaped text
    """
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


def read_property_lines(path: str) -> List[str]:
    """
    Reads a properties file as raw lines, without decoding escapes.

    The raw lines are used for the update file, so that untouched entries are written back
    exactly as they are, including their escapes and their order.

    @param path the properties file to read
    @return the lines without their line breaks
    @throws OSError if the file cannot be read
    """
    with open(path, encoding=PROPERTIES_ENCODING) as handle:
        text = handle.read()
    lines = text.split("\n")
    # A final line break produces an empty last element, which is not a line of the file.
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def has_line_continuation(text: str) -> bool:
    """
    Tells whether a properties line continues on the next line.

    A line continues only if it ends with an odd number of backslashes, because an even number
    means the last backslash is itself escaped.

    @param text the logical line read so far
    @return True if the line continues on the next line
    """
    trailing = len(text) - len(text.rstrip("\\"))
    return trailing % 2 == 1


def parse_logical_entries(lines: List[str]) -> List[Tuple[int, int, str, str]]:
    """
    Finds the key/value entries of a properties file together with their line positions.

    A value may continue on following lines. Such an entry is handled as one unit, so that
    all of its lines move together when a new entry is inserted before or after it.

    @param lines the raw lines of the file
    @return a list of tuples (first line index, last line index, key, value) with keys and
            values unescaped
    """
    entries: List[Tuple[int, int, str, str]] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.lstrip()
        # Blank lines and comments carry no entry; "!" also starts a comment in properties files.
        if stripped == "" or stripped[0] in "#!":
            index += 1
            continue
        start = index
        logical = line
        while has_line_continuation(logical) and index + 1 < len(lines):
            # The backslash is removed, and leading blanks of the next line are not part of the value,
            # as the properties format specifies.
            logical = logical[:-1] + lines[index + 1].lstrip()
            index += 1
        if "=" in logical:
            # Only the first "=" separates key and value, because values may contain "=".
            key, value = logical.split("=", 1)
            # Keys are unescaped fully, so that they match the keys derived from the source.
            entries.append((start, index, unescape_key(key), unescape_unicode(value)))
        index += 1
    return entries


def german_sort_key(key: str) -> Tuple[str, str]:
    """
    Returns the sort key used for the flat output, i.e. without grouping by source file.

    The rule is the same as the default mode of i18n_sort_properties.py: escapes are decoded,
    the key is lowercased and umlauts are folded to their two-letter forms. The raw key is the
    second element, so keys that compare equal after folding keep a fixed relative order.

    @param key the property key
    @return a tuple used as sort key
    """
    # Decoding first makes escaped and literal umlauts sort identically, as they do in the
    # sort tool; without it, "\u00c4ndere" would be placed after "Verwendet".
    decoded = UNICODE_ESCAPE_PATTERN.sub(lambda m: chr(int(m.group(1), 16)), key)
    # Lowercasing before folding also covers the uppercase umlauts Ä, Ö and Ü.
    return decoded.lower().translate(UMLAUT_FOLD), key


def sorted_keys(entries: Dict[str, Entry], status: Status) -> List[str]:
    """
    Returns the keys with the given status in the German sort order.

    @param entries the entries keyed by property key
    @param status the status to select
    @return the selected keys, sorted with german_sort_key
    """
    # Sorting with the same rule as the existing file keeps new entries comparable to it.
    keys = [key for key, entry in entries.items() if entry.status == status]
    return sorted(keys, key=german_sort_key)


def format_entry(key: str, text: str, keep_latin1: bool) -> str:
    """
    Formats one key and its text as a properties line.

    @param key the property key
    @param text the text of the entry
    @param keep_latin1 if True, ISO-8859-1 characters are written unescaped
    @return the line "key=text" with escapes applied
    """
    return "%s=%s" % (escape_value(key, keep_latin1), escape_value(text, keep_latin1))


def build_update_lines(lines: List[str], positions: List[Tuple[int, int, str, str]],
                       new_keys: List[str], entries: Dict[str, Entry], keep_latin1: bool) -> List[str]:
    """
    Builds the update file: the existing lines with the new entries inserted at their sorted place.

    A new entry is placed directly after the existing entry that sorts just before it, so the
    file keeps its order. An entry that sorts before all existing entries goes in front of the
    first one. Removed entries are kept, because they are only listed in the removed file for review.

    @param lines the raw lines of the existing file
    @param positions the entries of the existing file with their line positions
    @param new_keys the keys to insert, in German sort order
    @param entries all entries, used for the text of the new keys
    @param keep_latin1 if True, ISO-8859-1 characters are written unescaped
    @return the lines of the update file without line breaks
    """
    before: Dict[int, List[str]] = {}
    after: Dict[int, List[str]] = {}
    tail: List[str] = []
    for key in new_keys:
        line = format_entry(key, entries[key].text, keep_latin1)
        new_sort = german_sort_key(key)
        predecessor = None
        for position in positions:
            position_sort = german_sort_key(position[2])
            if position_sort <= new_sort and (predecessor is None or position_sort >= german_sort_key(predecessor[2])):
                predecessor = position
        if predecessor is not None:
            # The last line of the predecessor is the anchor, so that a multi-line value stays intact.
            after.setdefault(predecessor[1], []).append(line)
        elif positions:
            before.setdefault(positions[0][0], []).append(line)
        else:
            tail.append(line)

    output: List[str] = []
    for index, line in enumerate(lines):
        output.extend(before.get(index, []))
        # The outdated "removed keys in" comment describes a past review state, not the file content.
        if not REMOVED_KEYS_COMMENT_PATTERN.match(line):
            output.append(line)
        output.extend(after.get(index, []))
    output.extend(tail)
    return output


def write_lines(path: str, lines: List[str]) -> None:
    """
    Writes lines to a properties file with ISO-8859-1 encoding and LF line endings.

    @param path the file to write
    @param lines the lines without line breaks
    @throws OSError if the file cannot be written
    """
    # The encoding and line endings match the source file, so untouched lines stay byte-identical.
    with open(path, "w", encoding=PROPERTIES_ENCODING, newline="\n") as handle:
        handle.write("".join(line + "\n" for line in lines))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    """
    Entry point: reads the properties file, scans the sources and writes three files.

    The files are written next to the properties file: <name>.update.properties, the existing
    file with new entries inserted; <name>.added.properties, new entries only; and
    <name>.removed.properties, removed entries only.

    Logging goes to stderr. Only file errors are turned into an exit code, because they are
    the expected failure cases of a command-line tool and should not produce a traceback.

    @param argv optional command-line arguments, defaults to sys.argv
    @return process exit code: 0 on success, 1 on file errors
    """
    parser = argparse.ArgumentParser(
        description="Create the update, added and removed property files from "
                    "International.getString/getMessage calls in all .java files below the current directory.")
    parser.add_argument("-i", "--iso", action="store_true",
                        help="keep ISO-8859-1 characters unescaped in the added and removed files")
    parser.add_argument("-d", "--debug", action="store_true",
                        help="print debug messages to stderr")
    parser.add_argument("properties", help="existing properties file, e.g. efa_de.properties")
    args = parser.parse_args(argv)

    # Log output goes to stderr, so that the generated files are not mixed with messages.
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.WARNING,
                        format="%(levelname)s: %(message)s")

    try:
        lines = read_property_lines(args.properties)
        positions = parse_logical_entries(lines)
        entries: Dict[str, Entry] = {}
        for _first, _last, key, value in positions:
            # Every existing key starts as removed and becomes found if the source still uses it.
            entries[key] = Entry(value, "global", Status.REMOVED)
        collect_sources(".", entries)

        new_keys = sorted_keys(entries, Status.NEW)
        removed_keys = sorted_keys(entries, Status.REMOVED)
        base, ext = os.path.splitext(args.properties)
        write_lines(base + ".update" + ext,
                    build_update_lines(lines, positions, new_keys, entries, args.iso))
        write_lines(base + ".added" + ext,
                    [format_entry(key, entries[key].text, args.iso) for key in new_keys])
        write_lines(base + ".removed" + ext,
                    [format_entry(key, entries[key].text, args.iso) for key in removed_keys])
    except OSError as exc:
        logging.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())