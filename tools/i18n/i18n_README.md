# I18N Scripts for efa

## Overview

i18n is an abbrevation for "internationalisation", a means to translate texts in a program frontend to diffrend languages without changing the program code.

As of DEC 2026, efa supports German, English, French. These language files are always kept up-to-date by the development team.

There are also other older language files for Dutch, Dansk, Greek, Italian language, but they are outdated and present a state of efa 2.2.2 which is from 2015.

To provide internationalisation support, each text in the java code needs a representation in the corresponding language file (like efa_de.properties, efa_en.properties), and a translation.

During the development process, it is rather likely that the developer uses some new texts and forgets about updating the \*.properties files.

To avoid these problems, multiple scripts are provided:

| Script                                       | Purpose                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| i18n_make_keys.sh<br/><br/>i18n_make_keys.py | Check an existing efa_xx.properties file against the java source.<br/>Add missing keys (possible new entries) and point out keys which should be removed (because no longer found in the source by the heuristic)                                                                                                                                                                                                                                                                                                                                                                                                                               |
| i18n_isotxt2props.py                         | Suppose you have an existing efa_xx.properties file which has unescaped umlauts or other special characters which are not pure ASCII.<br/>This scripts converts the file in pure ASCII by escaping all non-ASCII characters to \u00xx codes.<br/><br/>This is neccesary as the properties files for Java need to be pure ASCII and don't work well with UNICODE or other characters.                                                                                                                                                                                                                                                            |
| i18n_props_remove_german.py                  | Suppose you want to provide a translation for a new language.<br/>Then you would use the efa_de.properties files on this script.<br/>It removes all German translations from the file so that the user can translate each key into the new language.<br/>This script adresses translations by people who are native german speakers, as the German keys are sufficient to translate to the next language.                                                                                                                                                                                                                                       |
| i18n_props_replace_german_by_english.py      | Suppose you want to provide a translation for a new language, but are not a native German speaker. Then the original key (in German language) may not be sufficient to provide a new translation.<br/><br/>The intent of this script is that you have three files:<br/>efa_de.properties<br/>efa_en.properties (with an translation for each key of efa_de.properties)<br/>efa_xx.properties (which contains german keys, some already translated elements, but most of the values are still german translations)<br/><br/>The script uses the efa_xx.properties file, and replaces all still existing German translations by the English ones. |
| i18n_props2csv.py                            | Converts a java .properties file into two text files:<br/>- an UTF-8 CSV-like file <br/>- and an ISO-8859-1 text file<br/>This may be useful for translating languages like Greek which are very hard to read as .properties files, as any character is replaced by the \u00xx escapes.                                                                                                                                                                                                                                                                                                                                                         |
| i18n_sort_properties.py                      | Maintaining the .properties files manually may result in badly sorted properties files. These are technically correct, but hard to use for further manual maintenance tasks.<br/><br/>The script sorts the entries of a Java .properties file into a deterministic order.<br/>Leading comment lines are kept, every key is written once in the chosen order, and the original text of each entry is preserved, so a diff against the generator output shows only real changes.                                                                                                                                                                  |
| i18n_find_status.py                          | Reports for any \*.java file if it contains a line "@i18n complete".<br/>The result is printed, sorted by path.<br/><br/>The "@i18n complete" tags need to be put into the java files manually.                                                                                                                                                                                                                                                                                                                                                                                                                                                 |



##i18n_make_keys.sh

### Starting the script:

`python i18n_make_keys.py [-i] [-d] efa_de.properties`

- -i does not escape ISO-8859-1-characters.

- -d enables Debug-logging to console.

### How the script works

* Check all java sources of efa2 for International.getString(...) and International.getMessage(...) calls. Multiline calls are supported as well as Texts in Constants. Texts in comments are ignored. <br/><br/>Build a key for each text in these International.getxxx(...) calls and compare it to an existing property file (e.g. efa_de.properties). <br/><br/>However, the detection of the accurate translatable strings in the International.getXXX() calls is still an heuristic and therefore may not be 100% correct.

* The script creates three output files:

  - <name>.update.properties<br/>Current file with new entries, but without translations. The file is sorted by key.

  - <name>.added.properties <br/>Contains all new entries in a single file. The file is sorted by key.

  - <name>.removed.properties<br/>Contains all keys of the input efa_xx.properties file which have no counterpart in the source code any more.<br/>

* Separating the content into three files allows the update file to be used directly as a replacement, while still enabling manual review of any removals.

* The idea is that the developer uses the efa_xx.update.properties file in an editor and manually adds translations for all newly added keys.  The efa_xx.added.properties file can be used for reference, so that the new keys can be found easily. <br/><br/>Also, the developer can use the efa_xx.removed.properties file and check each key  the if it may actually be deleted from the efa_xx.update.properties file.<br/>

* The efa_xx.update.properties file should become the new efa_xx.properties file after checking the files manually.


