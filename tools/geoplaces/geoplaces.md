# Geoplaces documentation

#### Version history

*2026-12-13* Initial Version



## Purpose

efa2 has the ability to store location geocoordinates, like for sunrise/sunset or weather locations.

In efa versions earlier than 2.5.4, the user needed to look up the desired location's geocoordinates somewhere (e.g. Google Maps (tm)), transform them in the right form and enter them manually in efa.

As of efa 2.5.4, efa has a location list with locations of more than 1000 inhibitants from multiple countries of (western) Europe and some other countries which are supposed to have a strong rowing/canoeing community and are likely to be looked for locations.

This list is build by a script which uses data from *https://www.geonames.org/* 

The location list file is stored in efa/cfg/genoames_places.tsv (where TSV stands for "tab separated values") and is used by the java class `de.nmichael.efa.core.items.ItemTypeLongLat`.

## Building your own list / customizing the list

Usually, you would do this under a Linux machine with Python3 installed, as the scripts were developed under Linux. There are no plans to adopt the scripts to run under windows. 

There are two scripts which should be stored in the same directory:

### getplaces.sh

Downloads the neccesary data files from https://www.geonames.org/

Run this script first.



### generate_geoname_places.py

This script can be run without parameters (`python3 generate_geoname_places.py`) and applies the default for all filtering parameters and filename parameters. 

It assumes that all needed data files are located in the same directory as the script.


This script reads the data files and processes them to get a compact form for efa.

- only places from specific countries are read (see chapter "Default country list")
  Can be configured by parameter `--countries` as a comma separated list of iso codes.

- only places with a minimum population (default 1000) are used.
  can be configured by parameter `--min-popuplation`

- the output file is ../src/cfg/geonames_places.tsv.
  it can be configured by using the parameter `--output`


The locations are filtered by these parameters, and each location which may have a duplicate name in the result file is extended by the country and region name to make them unique (like there are multiple towns named "Sidney" in the US, in different states).

Also, the coordinates are trimmed down to 4 decimal places, as this provides an accuracy of like 11 meters which is fair enough for specifying weather or sunrise/sunset locations, and saves some space of the tsv file.

#### Default country list

This list is specified in the constant `DEFAULT_COUNTRIES`

| Iso-Code | Country name |
|---|---|
| AD | Andorra |
| AL | Albania |
| AT | Austria |
| AU | Australia |
| BA | Bosnia and Herzegovina |
| BE | Belgium |
| BG | Bulgaria |
| CA | Canada |
| CH | Switzerland |
| CY | Cyprus |
| CZ | Czech Republic |
| DE | Germany |
| DK | Denmark |
| EE | Estonia |
| ES | Spain |
| FI | Finland |
| FR | France |
| GB | United Kingdom |
| GR | Greece |
| HR | Croatia |
| HU | Hungary |
| IE | Ireland |
| IS | Iceland |
| IT | Italy |
| LI | Liechtenstein |
| LT | Lithuania |
| LU | Luxembourg |
| LV | Latvia |
| MC | Monaco |
| MD | Moldova |
| ME | Montenegro |
| MK | North Macedonia |
| MT | Malta |
| NL | Netherlands |
| NO | Norway |
| NZ | New Zealand |
| PL | Poland |
| PT | Portugal |
| RO | Romania |
| RS | Serbia |
| SE | Sweden |
| SI | Slovenia |
| SK | Slovakia |
| SM | San Marino |
| UA | Ukraine |
| US | United States |
| VA | Vatican City |
| XK | Kosovo |



 
