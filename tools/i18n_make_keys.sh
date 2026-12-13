#!/bin/sh

LANG=de_DE.UTF-8
export LANG
# Perl version, kept for reference until the Python port has been verified:
# `dirname $0`/make_i18n_keys.pl $*
# Python port; invoked explicitly with python3 so the script needs no executable bit:
python3 `dirname $0`/i18n_make_keys.py $*

