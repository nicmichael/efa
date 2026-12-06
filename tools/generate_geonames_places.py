#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generates the base file for the place picker of efa's ItemTypeLongLat
from a GeoNames dump.

Data source: GeoNames (https://www.geonames.org/), licensed under
Creative Commons Attribution 4.0 (CC BY 4.0). The attribution is shown in
efa's place picker, so keep the license notice when redistributing the data.

Download (Linux):
    wget https://download.geonames.org/export/dump/cities15000.zip

Examples:
    # European, American, British cities with at least 15000 inhabitants
    # including other countries that are very active in rowing and canoeing sports.
    # The cities15000 dump contains no smaller places, so the default limit of 1000
    # has no effect with this file. The default country list keeps the output file
    # size small and efa's place picker responsive.
    python3 generate_geonames_places.py --input cities15000.zip

    # Only Germany, cities between 100,000 and 1,000,000 inhabitants
    python3 generate_geonames_places.py --input cities15000.zip \
        --countries DE --min-population 100000 --max-population 1000000

    # Duplicate names get region and county added, e.g. "Bamberg (Bamberg, Bayern)".
    # The two code files are optional and are read from the GeoNames download
    # (https://download.geonames.org/export/dump/admin1CodesASCII.txt and admin2Codes.txt).
    python3 generate_geonames_places.py --input cities15000.zip \
        --admin1 admin1CodesASCII.txt --admin2 admin2Codes.txt

    # Same, with local names (preferred name in the language of each country)
    python3 generate_geonames_places.py --input cities15000.zip \
        --admin1 admin1CodesASCII.txt --admin2 admin2Codes.txt \
        --alternates alternateNamesV2.zip

    # Custom output location
    python3 generate_geonames_places.py --input cities15000.txt --output ./places.tsv

Requirements: Python 3.4 or newer, standard library only.
"""

import argparse
import csv
import io
import os
import re
import sys
import zipfile
from collections import Counter, namedtuple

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
# It is still used for filtering and sorting.
OUTPUT_HEADER = ["name", "country", "latitude", "longitude"]

DEFAULT_OUTPUT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "cfg", "geonames_places.tsv"
)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Filter a GeoNames dump by country and population and write a tab separated base file for efa."
    )
    parser.add_argument(
        "--input", required=True,
        help="GeoNames file, either the .txt or the .zip archive (e.g. cities15000.zip)."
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
    args = parser.parse_args(argv)

    # Validate here, so that a typo fails early with a clear message instead of
    # silently producing an empty or wrong file.
    args.countries = parse_countries(args.countries, parser)
    if args.min_population < 0:
        parser.error("--min-population must not be negative")
    if args.max_population is not None and args.max_population < args.min_population:
        parser.error("--max-population must not be smaller than --min-population")
    if args.alternates and not (args.admin1 or args.admin2):
        parser.error("--alternates needs --admin1 and/or --admin2")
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
            with archive.open(members[0]) as raw:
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
    with io.open(path, "r", encoding="utf-8", newline="") as text:
        for row in csv.reader(text, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(row) > COL_CODE_GEONAME_ID:
                entries[row[0]] = (clean_name(row[1]), row[COL_CODE_GEONAME_ID].strip())
    return entries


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
    return names


def resolve_names(entries, alternate_names):
    # The country code is the first part of the key, e.g. "DE" in "DE.02". The local
    # name is used when one exists, otherwise the English name stays.
    resolved = {}
    for key, (name, geoname_id) in entries.items():
        language = COUNTRY_LANGUAGE.get(key.split(".")[0])
        local_name = alternate_names.get((geoname_id, language)) if language else None
        resolved[key] = local_name or name
    return resolved


def disambiguate(places, admin1_names, admin2_names):
    # Only names that occur more than once in the same country are ambiguous, so
    # all other places keep their plain name and the picker list stays short.
    name_counts = Counter((p.name, p.country) for p in places)
    regions = [admin1_names.get(p.admin1_key, "") if p.admin1_key else "" for p in places]
    # The region is tried first. The county is only added where name, country and
    # region still do not tell the places apart.
    region_counts = Counter((p.name, p.country, r) for p, r in zip(places, regions))
    result = []
    for place, region in zip(places, regions):
        if name_counts[(place.name, place.country)] < 2:
            result.append(place)
            continue
        qualifiers = []
        if region_counts[(place.name, place.country, region)] > 1 and place.admin2_key:
            county = admin2_names.get(place.admin2_key, "")
            if county:
                qualifiers.append(county)
        if region:
            qualifiers.append(region)
        if qualifiers:
            result.append(place._replace(name="%s (%s)" % (place.name, ", ".join(qualifiers))))
        else:
            result.append(place)
    return result


def select_places(rows, countries, min_population, max_population, stats):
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
        stats["selected:" + country] += 1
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
            # The population is only needed for selection and sorting, so it is not written.
            for place in places:
                out.write("\t".join([place.name, place.country,
                                     place.latitude, place.longitude]) + "\n")
        os.replace(tmp_path, path)
    except BaseException:
        # Remove the partial temporary file so that a failed run leaves no stray
        # .tmp file next to the target. The error is re-raised for the caller.
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    stats = Counter()
    # Code files are optional and are read before the large city dump, so a wrong
    # path fails early with a message that names the affected option.
    try:
        admin1_entries = load_code_names(args.admin1) if args.admin1 else {}
        admin2_entries = load_code_names(args.admin2) if args.admin2 else {}
    except (IOError, OSError, csv.Error) as e:
        sys.stderr.write("error: cannot read code file: %s\n" % e)
        return 1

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
            return 1
    admin1_names = resolve_names(admin1_entries, alternate_names)
    admin2_names = resolve_names(admin2_entries, alternate_names)

    try:
        rows = iter_rows(args.input)
        places = list(select_places(rows, args.countries, args.min_population,
                                    args.max_population, stats))
    except (IOError, OSError, ValueError, zipfile.BadZipfile, csv.Error) as e:
        sys.stderr.write("error: cannot read input: %s\n" % e)
        return 1

    places = disambiguate(places, admin1_names, admin2_names)

    # Sorting by population (largest first) and then by name makes the output
    # deterministic, so regenerated files can be compared with diff.
    places.sort(key=lambda p: (-p.population, p.name))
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

    sys.stderr.write("written: %s (%d places)\n" % (os.path.abspath(args.output), len(places)))
    for country in sorted(args.countries):
        sys.stderr.write("  %s: %d\n" % (country, stats["selected:" + country]))
    if stats["malformed"]:
        sys.stderr.write("skipped malformed rows: %d\n" % stats["malformed"])
    sys.stderr.write("Attribution: GeoNames (https://www.geonames.org/), CC BY 4.0\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())