#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generates the base file for the place picker of efa's ItemTypeLongLat
from a GeoNames dump.

Data source: GeoNames (https://www.geonames.org/), licensed under
Creative Commons Attribution 4.0 (CC BY 4.0). The attribution is shown in
efa's place picker, so keep the license notice when redistributing the data.

Download (Linux):
    wget https://download.geonames.org/export/dump/cities500.zip

Default files are looked up next to this script when their option is not given:
cities500.zip (or cities500.txt), admin1CodesASCII.txt, admin2Codes.txt and
alternateNamesV2.zip (or alternateNamesV2.txt). Missing optional files only
produce a warning.

Examples:
    # Default run with the default files next to this script. The default country
    # list keeps the output file size small and efa's place picker responsive.
    python3 generate_geonames_places.py

    # Only Germany, cities between 100,000 and 1,000,000 inhabitants
    python3 generate_geonames_places.py --input cities500.zip \
        --countries DE --min-population 100000 --max-population 1000000

    # Duplicate names get region and county added, e.g. "Bamberg (Bamberg, Bayern)".
    # The two code files are optional and are read from the GeoNames download
    # (https://download.geonames.org/export/dump/admin1CodesASCII.txt and admin2Codes.txt).
    python3 generate_geonames_places.py --input cities500.zip \
        --admin1 admin1CodesASCII.txt --admin2 admin2Codes.txt

    # Same, with local names (preferred name in the language of each country)
    python3 generate_geonames_places.py --input cities500.zip \
        --admin1 admin1CodesASCII.txt --admin2 admin2Codes.txt \
        --alternates alternateNamesV2.zip

    # Custom output location
    python3 generate_geonames_places.py --input cities500.txt --output ./places.tsv

Requirements: Python 3.4 or newer, standard library only.

Version: 1.0.0

Changelog:
    1.0.0 (2026-12-13): Version recorded for the first time; earlier changes are not known.
"""

import argparse
import csv
import io
import logging
import os
import re
import sys
import zipfile
from collections import Counter, namedtuple

# Directory of this script. All default paths are relative to it, so the script
# works from any current directory.
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Column positions of the GeoNames "cities" dump (tab separated, no header).
# Reference: https://download.geonames.org/export/dump/readme.txt
COL_NAME = 1
COL_LATITUDE = 4
COL_LONGITUDE = 5
COL_FEATURE_CLASS = 6
COL_COUNTRY = 8
COL_POPULATION = 14
COL_ADMIN1 = 10  # state, region or province code, e.g. "02" for Bayern in DE
COL_ADMIN2 = 11  # county code, e.g. "09162" for Landkreis Bamberg in DE

# admin1CodesASCII.txt and admin2Codes.txt: key, name, asciiname, GeoNames id.
COL_CODE_GEONAME_ID = 3

# alternateNamesV2.txt: alternateNameId, geonameid, isolanguage, name, isPreferredName, ...
COL_ALT_GEONAME_ID = 1
COL_ALT_LANGUAGE = 2
COL_ALT_NAME = 3
COL_ALT_PREFERRED = 4
# Language of the region and county names per country (ISO 639-1). The local
# language is used so that a place shows its names as the country itself does.
# Countries with several official languages get the one listed here. If GeoNames
# has no preferred name in that language, the English name is used instead.
COUNTRY_LANGUAGE = {
    "AD": "ca", "AL": "sq", "AT": "de", "AU": "en", "BA": "bs", "BE": "nl", "BG": "bg",
    "CA": "en", "CH": "de", "CY": "el", "CZ": "cs", "DE": "de", "DK": "da", "EE": "et",
    "ES": "es", "FI": "fi", "FR": "fr", "GB": "en", "GR": "el", "HR": "hr", "HU": "hu",
    "IE": "en", "IS": "is", "IT": "it", "LI": "de", "LT": "lt", "LU": "lb", "LV": "lv",
    "MC": "fr", "MD": "ro", "ME": "sr", "MK": "mk", "MT": "mt", "NL": "nl", "NO": "no",
    "NZ": "en", "PL": "pl", "PT": "pt", "RO": "ro", "RS": "sr", "SE": "sv", "SI": "sl",
    "SK": "sk", "SM": "it", "UA": "uk", "US": "en", "VA": "it", "XK": "sq",
}

# Fixed German region names for DE, AT and CH, keyed by GeoNames admin1 code. GeoNames
# often has no preferred German name for these regions (e.g. Lower Saxony would stay
# English), so the names are stored here. They take precedence over alternate names.
STATIC_REGION_NAMES = {
    # Germany (Bundesländer)
    "DE.01": "Baden-Württemberg", "DE.02": "Bayern", "DE.03": "Bremen",
    "DE.04": "Hamburg", "DE.05": "Hessen", "DE.06": "Niedersachsen",
    "DE.07": "Nordrhein-Westfalen", "DE.08": "Rheinland-Pfalz", "DE.09": "Saarland",
    "DE.10": "Schleswig-Holstein", "DE.11": "Brandenburg", "DE.12": "Mecklenburg-Vorpommern",
    "DE.13": "Sachsen", "DE.14": "Sachsen-Anhalt", "DE.15": "Thüringen", "DE.16": "Berlin",
    # Austria (Bundesländer)
    "AT.01": "Burgenland", "AT.02": "Kärnten", "AT.03": "Niederösterreich",
    "AT.04": "Oberösterreich", "AT.05": "Salzburg", "AT.06": "Steiermark",
    "AT.07": "Tirol", "AT.08": "Vorarlberg", "AT.09": "Wien",
    # Switzerland (Kantone)
    "CH.AG": "Aargau", "CH.AI": "Appenzell Innerrhoden", "CH.AR": "Appenzell Ausserrhoden",
    "CH.BE": "Bern", "CH.BL": "Basel-Landschaft", "CH.BS": "Basel-Stadt",
    "CH.FR": "Freiburg", "CH.GE": "Genf", "CH.GL": "Glarus", "CH.GR": "Graubünden",
    "CH.JU": "Jura", "CH.LU": "Luzern", "CH.NE": "Neuenburg", "CH.NW": "Nidwalden",
    "CH.OW": "Obwalden", "CH.SG": "St. Gallen", "CH.SH": "Schaffhausen", "CH.SO": "Solothurn",
    "CH.SZ": "Schwyz", "CH.TG": "Thurgau", "CH.TI": "Tessin", "CH.UR": "Uri",
    "CH.VD": "Waadt", "CH.VS": "Wallis", "CH.ZG": "Zug", "CH.ZH": "Zürich",
}

# One selected place. The admin keys point into the GeoNames code files and are
# None when the dump has no code for that level.
Place = namedtuple("Place", ["name", "country", "latitude", "longitude",
                             "population", "admin1_key", "admin2_key"])

# "P" marks populated places (cities, towns, villages). Other classes such as
# mountains or rivers are excluded because they are not meaningful as locations.
FEATURE_CLASS_POPULATED_PLACE = "P"

DEFAULT_COUNTRIES = "AD,AL,AT,AU,BA,BE,BG,CA,CH,CY,CZ,DE,DK,EE,ES,FI,FR,GB,GR,HR,HU,IE,IS,IT,LI,LT,LU,LV,MC,MD,ME,MK,MT,NL,NO,NZ,PL,PT,RO,RS,SE,SI,SK,SM,UA,US,VA,XK"
DEFAULT_MIN_POPULATION = 1000

# Header of the generated file. efa's loader uses it to skip the first line.
# Population is not written: efa does not display it, and the file stays smaller.
# It is still used for filtering.
OUTPUT_HEADER = ["name", "country", "latitude", "longitude"]

DEFAULT_OUTPUT = os.path.normpath(os.path.join(SCRIPT_DIR, "..", "cfg", "geonames_places.tsv"))

# Standard file names looked up next to this script when an option is not given.
# The first existing name in each list is used, so the .zip is preferred over the .txt.
DEFAULT_FILES = {
    "input": ("cities500.zip", "cities500.txt"),
    "admin1": ("admin1CodesASCII.txt",),
    "admin2": ("admin2Codes.txt",),
    "alternates": ("alternateNamesV2.zip", "alternateNamesV2.txt"),
}
GEONAMES_DUMP_URL = "https://download.geonames.org/export/dump/"

# The debug log sits next to this script. A fixed name lets the user find the
# latest log without searching.
LOG_FILE = os.path.join(SCRIPT_DIR, "generate_geonames_places.log")

# Module logger, so messages can be filtered by name and do not depend on the root logger.
log = logging.getLogger("generate_geonames_places")


def find_default_file(option):
    # Returns the first default file that exists next to this script, or None.
    for file_name in DEFAULT_FILES[option]:
        path = os.path.join(SCRIPT_DIR, file_name)
        if os.path.isfile(path):
            return path
    return None


def warn_if_missing(option, path):
    # Optional files may be absent. A warning tells the user what is skipped,
    # but the run continues because a usable base file is still produced.
    if path is None:
        sys.stderr.write("warning: no --%s given and no default file found next to the script "
                         "(expected one of: %s). Continuing without it.\n"
                         % (option, ", ".join(DEFAULT_FILES[option])))


def resolve_default_files(args, parser):
    # An explicit option always wins. Without it, the default file next to the
    # script is used, so a normal run needs no options at all.
    if args.input is None:
        args.input = find_default_file("input")
        if args.input is None:
            parser.error("no --input given and no default file found next to the script "
                         "(expected one of: %s). Download: %s"
                         % (", ".join(DEFAULT_FILES["input"]), GEONAMES_DUMP_URL))
    if args.admin1 is None:
        args.admin1 = find_default_file("admin1")
    if args.admin2 is None:
        args.admin2 = find_default_file("admin2")
    # Alternate names only replace the labels of the code files, so the default
    # alternate file is ignored when neither code file is in use.
    if args.alternates is None and (args.admin1 or args.admin2):
        args.alternates = find_default_file("alternates")

    warn_if_missing("admin1", args.admin1)
    warn_if_missing("admin2", args.admin2)
    if args.admin1 or args.admin2:
        warn_if_missing("alternates", args.alternates)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Filter a GeoNames dump by country and population and write a tab separated base file for efa."
    )
    parser.add_argument(
        "--input", default=None,
        help="GeoNames file, either the .txt or the .zip archive (default: cities500.zip next to this script)."
    )
    parser.add_argument(
        "--output", default=DEFAULT_OUTPUT,
        help="Output file (default: %(default)s)."
    )
    parser.add_argument(
        "--countries", default=DEFAULT_COUNTRIES,
        help="Comma separated ISO 3166-1 alpha-2 country codes, e.g. DE,AT,CH,FR (default: %(default)s)."
    )
    parser.add_argument(
        "--min-population", type=int, default=DEFAULT_MIN_POPULATION,
        help="Minimum number of inhabitants (default: %(default)s)."
    )
    parser.add_argument(
        "--max-population", type=int, default=None,
        help="Optional maximum number of inhabitants. Without this option there is no upper limit."
    )
    parser.add_argument(
        "--admin1", default=None,
        help="Optional GeoNames admin1CodesASCII.txt. Adds the region (e.g. Bayern) to duplicate place names."
    )
    parser.add_argument(
        "--admin2", default=None,
        help="Optional GeoNames admin2Codes.txt. Adds the county if the region does not separate duplicate names."
    )
    parser.add_argument(
        "--alternates", default=None,
        help="Optional GeoNames alternateNamesV2.zip or .txt. Replaces the English region and county names "
             "with the preferred name in the language of the country (see COUNTRY_LANGUAGE). "
             "Requires --admin1 and/or --admin2."
    )
    parser.add_argument(
        "--debug", action="store_true",
        help="Also print debug messages to the console. The debug log file %s is written in every run."
             % os.path.basename(LOG_FILE)
    )
    args = parser.parse_args(argv)
    # Defaults are resolved before validation, so the checks below see the
    # files that will actually be used.
    resolve_default_files(args, parser)

    # Validate here, so that a typo fails early with a clear message instead of
    # silently producing an empty or wrong file.
    args.countries = parse_countries(args.countries, parser)
    if args.min_population < 0:
        parser.error("--min-population must not be negative")
    if args.max_population is not None and args.max_population < args.min_population:
        parser.error("--max-population must not be smaller than --min-population")
    if args.alternates and not (args.admin1 or args.admin2):
        parser.error("--alternates needs --admin1 and/or --admin2")
    # The input files are not downloaded by this script. Checking them here
    # reports a missing file with its option name before any long processing starts.
    for option, path in (("--input", args.input), ("--admin1", args.admin1),
                         ("--admin2", args.admin2), ("--alternates", args.alternates)):
        if path and not os.path.isfile(path):
            parser.error("file not found for %s: %s" % (option, path))
    return args


def parse_countries(value, parser):
    codes = set()
    for part in value.split(","):
        code = part.strip().upper()
        if not code:
            continue
        if not re.fullmatch(r"[A-Z]{2}", code):
            parser.error("invalid country code: '%s' (expected two letters, e.g. DE)" % part.strip())
        codes.add(code)
    if not codes:
        parser.error("at least one country code is required")
    return codes


def iter_rows(source_path):
    # Opening the zip archive directly avoids a manual unzip step and keeps the
    # archive as the single source file the user has to manage.
    if source_path.lower().endswith(".zip"):
        with zipfile.ZipFile(source_path) as archive:
            members = [m for m in archive.namelist() if m.lower().endswith(".txt")]
            if not members:
                raise ValueError("no .txt file found in archive " + source_path)
            # GeoNames archives can contain more than one .txt file, e.g.
            # alternateNamesV2.zip also holds iso-languagecodes.txt. The data file
            # has the same base name as the archive, so it is preferred.
            data_name = os.path.splitext(os.path.basename(source_path))[0] + ".txt"
            member = data_name if data_name in members else members[0]
            with archive.open(member) as raw:
                # GeoNames files are UTF-8. QUOTE_NONE is required because GeoNames
                # names may contain quote characters that must not be interpreted.
                with io.TextIOWrapper(raw, encoding="utf-8", newline="") as text:
                    for row in csv.reader(text, delimiter="\t", quoting=csv.QUOTE_NONE):
                        yield row
    else:
        with io.open(source_path, "r", encoding="utf-8", newline="") as text:
            for row in csv.reader(text, delimiter="\t", quoting=csv.QUOTE_NONE):
                yield row


def clean_name(name):
    # Tabs or line breaks inside a name would corrupt the tab separated output.
    return re.sub(r"[\t\r\n]+", " ", name).strip()


def format_coordinate(value):
    # Four decimals (about 11 m) are precise enough for a place picker and keep
    # the file small. Trailing zeros are removed so the output stays compact and
    # identical between runs.
    text = "%.4f" % value
    return text.rstrip("0").rstrip(".")


def load_code_names(path):
    # Each code file row is: key, name, asciiname, GeoNames id. The id is kept so
    # the local alternate name can be looked up, because the code file names are English.
    entries = {}
    # utf-8-sig silently drops a byte order mark if an editor (e.g. Windows PowerShell)
    # added one. Without it, the first key would read as "\ufeffDE.02" and never match.
    with io.open(path, "r", encoding="utf-8-sig", newline="") as text:
        for row in csv.reader(text, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(row) > COL_CODE_GEONAME_ID:
                entries[row[0]] = (clean_name(row[1]), row[COL_CODE_GEONAME_ID].strip())
    return entries


def log_mapping(title, mapping):
    # Entries are written sorted, so two runs can be compared line by line with diff.
    # The title tells in the log which table the entries belong to.
    log.debug("%s: %d entries", title, len(mapping))
    for key in sorted(mapping):
        log.debug("%s: %s = %s", title, key, mapping[key])


def load_alternate_names(path, wanted):
    # alternateNamesV2 lists alternative names of all GeoNames features in all
    # languages. Only the preferred names listed in wanted, given as (GeoNames id,
    # language) pairs, are kept, so memory stays small even though the file is large.
    languages = set(language for _geoname_id, language in wanted)
    names = {}
    for row in iter_rows(path):
        if len(row) <= COL_ALT_PREFERRED:
            continue
        language = row[COL_ALT_LANGUAGE]
        if language not in languages or row[COL_ALT_PREFERRED] != "1":
            continue
        key = (row[COL_ALT_GEONAME_ID], language)
        # An empty name would replace the English fallback with nothing, so it is skipped.
        name = clean_name(row[COL_ALT_NAME])
        if key in wanted and name and key not in names:
            names[key] = name
    # The raw alternate names are logged here, before resolve_names maps them to
    # the codes, so a wrong GeoNames id or language can be told apart from a wrong mapping.
    log_mapping("alternate names", names)
    return names


def resolve_names(entries, alternate_names, overrides=None):
    # The country code is the first part of the key, e.g. "DE" in "DE.02". The local
    # name is used when one exists, otherwise the English name stays. Overrides come
    # first, because they cover regions where GeoNames has no usable local name.
    resolved = {}
    for key, (name, geoname_id) in entries.items():
        if overrides and key in overrides:
            resolved[key] = overrides[key]
            continue
        language = COUNTRY_LANGUAGE.get(key.split(".")[0])
        local_name = alternate_names.get((geoname_id, language)) if language else None
        resolved[key] = local_name or name
    return resolved


def disambiguate(places, admin1_entries, admin1_names, admin2_names):
    # Only names that occur more than once in the same country are ambiguous, so
    # all other places keep their plain name and the picker list stays short.
    name_counts = Counter((p.name, p.country) for p in places)
    regions = [admin1_names.get(p.admin1_key, "") if p.admin1_key else "" for p in places]
    # The region is tried first. The county is only added where name, country and
    # region still do not tell the places apart.
    region_counts = Counter((p.name, p.country, r) for p, r in zip(places, regions))
    labelled = []
    for place, region in zip(places, regions):
        qualifiers = []
        if name_counts[(place.name, place.country)] >= 2:
            if region_counts[(place.name, place.country, region)] > 1 and place.admin2_key:
                county = admin2_names.get(place.admin2_key, "")
                if county:
                    qualifiers.append(county)
            if region:
                qualifiers.append(region)
                # The English name is only available in the code entries, because
                # admin1_names already holds the local name. Logging both makes a wrong
                # translation or a wrong region easy to spot.
                english_region = admin1_entries.get(place.admin1_key, ("", ""))[0]
                log.debug("Region added: place=%s, country=%s, region_en=%s, region_local=%s",
                          place.name, place.country, english_region, region)
        labelled.append((place, qualifiers))

    # Labels that are still identical after region and county get the coordinates
    # appended, because a second check on the final labels is the only reliable way
    # to know which places still collide.
    label_counts = Counter((p.name, p.country, tuple(q)) for p, q in labelled)
    result = []
    for place, qualifiers in labelled:
        if label_counts[(place.name, place.country, tuple(qualifiers))] > 1:
            qualifiers = qualifiers + [place.latitude, place.longitude]
            log.debug("Coordinates added: place=%s, country=%s", place.name, place.country)
        if qualifiers:
            result.append(place._replace(name="%s (%s)" % (place.name, ", ".join(qualifiers))))
        else:
            result.append(place)
    return result


def select_places(rows, countries, min_population, max_population, stats, per_country):
    for row in rows:
        if len(row) <= COL_POPULATION:
            stats["malformed"] += 1
            continue
        if row[COL_FEATURE_CLASS] != FEATURE_CLASS_POPULATED_PLACE:
            continue
        country = row[COL_COUNTRY]
        if country not in countries:
            continue
        try:
            population = int(row[COL_POPULATION])
            latitude = float(row[COL_LATITUDE])
            longitude = float(row[COL_LONGITUDE])
        except ValueError:
            # Some GeoNames rows have an empty population. They are skipped,
            # because a place without a known size cannot be filtered reliably.
            stats["malformed"] += 1
            continue
        if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
            stats["malformed"] += 1
            continue
        if population < min_population:
            continue
        if max_population is not None and population > max_population:
            continue
        per_country[country] += 1
        # Admin keys follow the GeoNames code format, e.g. "DE.02" for a state and
        # "DE.02.09162" for a county. A county code is meaningless without its state.
        admin1 = row[COL_ADMIN1]
        admin2 = row[COL_ADMIN2]
        admin1_key = "%s.%s" % (country, admin1) if admin1 else None
        admin2_key = "%s.%s.%s" % (country, admin1, admin2) if admin1 and admin2 else None
        yield Place(clean_name(row[COL_NAME]), country,
                    format_coordinate(latitude), format_coordinate(longitude),
                    population, admin1_key, admin2_key)


def write_output(path, places):
    directory = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(directory):
        os.makedirs(directory)
    # Write to a temporary file first and replace the target afterwards. An
    # interrupted run then never leaves a half-written file that efa would load.
    tmp_path = path + ".tmp"
    try:
        with io.open(tmp_path, "w", encoding="utf-8", newline="\n") as out:
            out.write("\t".join(OUTPUT_HEADER) + "\n")
            # The population is only needed for selection, so it is not written.
            for place in places:
                out.write("\t".join([place.name, place.country,
                                     place.latitude, place.longitude]) + "\n")
        os.replace(tmp_path, path)
    except BaseException:
        # Remove the partial temporary file so that a failed run leaves no stray
        # .tmp file next to the target. The error is re-raised for the caller.
        # A failed removal must not hide the original error, so it is ignored here.
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise


def setup_logging(debug):
    # The log file is written on every run, so each run leaves a record of its
    # region decisions. Mode "w" truncates it, so it only holds the latest run.
    log.setLevel(logging.DEBUG)
    formatter = logging.Formatter("%(asctime)s %(levelname)s: %(message)s")
    handler = logging.FileHandler(LOG_FILE, mode="w", encoding="utf-8")
    handler.setFormatter(formatter)
    log.addHandler(handler)
    # Console output is opt-in, so normal runs only show the short summary.
    if debug:
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(formatter)
        log.addHandler(console)


def load_names(args):
    # Code files are optional and are read before the large city dump, so a wrong
    # path fails early with a message that names the affected option.
    try:
        admin1_entries = load_code_names(args.admin1) if args.admin1 else {}
        admin2_entries = load_code_names(args.admin2) if args.admin2 else {}
    # A file with invalid UTF-8 raises UnicodeDecodeError, which is a ValueError, so it is
    # caught here as well to report a clean message instead of a traceback.
    except (IOError, OSError, ValueError, csv.Error) as e:
        sys.stderr.write("error: cannot read code file: %s\n" % e)
        return None

    # Without alternate names, duplicate names keep the English labels. Only the
    # codes of the selected countries are needed, which keeps the lookup set small.
    alternate_names = {}
    if args.alternates:
        wanted = set()
        for key, (_name, geoname_id) in list(admin1_entries.items()) + list(admin2_entries.items()):
            country = key.split(".")[0]
            if country in args.countries and country in COUNTRY_LANGUAGE:
                wanted.add((geoname_id, COUNTRY_LANGUAGE[country]))
        try:
            alternate_names = load_alternate_names(args.alternates, wanted)
        except (IOError, OSError, ValueError, zipfile.BadZipfile, csv.Error) as e:
            sys.stderr.write("error: cannot read alternate names: %s\n" % e)
            return None
    return (admin1_entries, admin2_entries,
            resolve_names(admin1_entries, alternate_names, STATIC_REGION_NAMES),
            resolve_names(admin2_entries, alternate_names))


def print_summary(args, stats, per_country, places):
    # The summary lets the user check the result without opening the output file.
    sys.stderr.write("written: %s (%d places)\n" % (os.path.abspath(args.output), len(places)))
    # Only countries with matches are listed, so the summary stays short even
    # when the default list of many countries is used.
    for country in sorted(per_country):
        sys.stderr.write("  %s: %d\n" % (country, per_country[country]))
    if stats["malformed"]:
        sys.stderr.write("skipped malformed rows: %d\n" % stats["malformed"])
    sys.stderr.write("Attribution: GeoNames (https://www.geonames.org/), CC BY 4.0\n")


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    stats = Counter()
    per_country = Counter()
    try:
        setup_logging(args.debug)
    except (IOError, OSError) as e:
        sys.stderr.write("error: cannot open log file: %s\n" % e)
        return 1

    loaded = load_names(args)
    if loaded is None:
        return 1
    admin1_entries, admin2_entries, admin1_names, admin2_names = loaded

    try:
        rows = iter_rows(args.input)
        places = list(select_places(rows, args.countries, args.min_population,
                                    args.max_population, stats, per_country))
    except (IOError, OSError, ValueError, zipfile.BadZipfile, csv.Error) as e:
        sys.stderr.write("error: cannot read input: %s\n" % e)
        return 1

    places = disambiguate(places, admin1_entries, admin1_names, admin2_names)

    # Sorting by name and then by country gives an alphabetical file that is easy
    # to scan. The country only breaks ties between identical names, so the order
    # stays deterministic and regenerated files can be compared with diff.
    places.sort(key=lambda p: (p.name, p.country))
    # An empty result would replace a working base file with a header-only one,
    # so the existing file is kept and the run fails instead.
    if not places:
        sys.stderr.write("error: no places matched the filters, output not written\n")
        return 1
    try:
        write_output(args.output, places)
    except (IOError, OSError) as e:
        sys.stderr.write("error: cannot write output: %s\n" % e)
        return 1

    # The final labels for regions and counties are logged last, because they are
    # what ends up in the output. This makes a wrong region name visible in the log.
    log_mapping("resolved admin1 names", admin1_names)
    log_mapping("resolved admin2 names", admin2_names)
    print_summary(args, stats, per_country, places)
    return 0


if __name__ == "__main__":
    sys.exit(main())