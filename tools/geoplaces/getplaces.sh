#/bin/bash
# This file downloads the latest geonames data files needed for the getplaces.sh script.
# Run this script before getplaces.sh to ensure you have the latest data files.

wget https://download.geonames.org/export/dump/cities500.zip
wget https://download.geonames.org/export/dump/admin1CodesASCII.txt
wget https://download.geonames.org/export/dump/admin2Codes.txt
wget https://download.geonames.org/export/dump/alternateNamesV2.zip
