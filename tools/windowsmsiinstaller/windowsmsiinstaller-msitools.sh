#!/bin/bash
# windowsmsiinstaller-msitools.sh
#
# Version history:
#   1.4  2026-12-06  Added further comments in this script.
#   1.3  2026-12-02  Desktop shortcuts as own feature (left out with msiexec REMOVE=DesktopShortcuts).
#                    Same-version builds (e.g. 2.4.1#19 -> #20) replace each other.
#                    ARP entry shows install location, no "Change" button; package comments added.
#                    ZIP contains changelogs (DE/EN) and the images line.png, circle.png.
#   1.2  2026-12-02  Creates the installation ZIP efa<version>-msi.zip next to the MSI:
#                    MSI, COPYING.TXT, README_DE.txt, README_EN.txt.
#   1.1  2026-12-02  Build files kept in msiinstaller-data/ instead of a temporary directory.
#                    Java download entry opens a local help page instead of the online link.
#                    Start Menu entries for documentation and Java; ARP help and about links.
#   1.0  2026-12-02  First wixl variant (version not documented).
#
# Builds the efa Windows Installer package (MSI) on Linux with msitools (wixl).
# Creates a ZIP with the MSI, the license and the bilingual notes. The MSI is 64-bit only,
# as the needed Java distributions are 64-bit only. 
# Design and requirements: see windowsmsiinstaller-msitools.md
#
# Usage:
#   windowsmsiinstaller-msitools.sh <distribution-dir> <output-msi> <version>
#     distribution-dir  prepared distribution tree (makeDist.sh: $MAKEDIST)
#     output-msi        target file, e.g. $DIST/efa2.4.1.msi
#     version           efa version as passed to makeDist.sh, e.g. 2.4.1 or 2.4.1#19
#
# Environment (optional):
#   WIXL   path to the wixl binary (default: wixl)
#
# Required tools: wixl, zip, html2text
#
# Note: wixl reads the WiX 3 schema (namespace http://schemas.microsoft.com/wix/2006/wi).

set -euo pipefail

# Fixed product family GUID. Used for the same product. It must never change between releases.
# Why: the UpgradeCode is used by Windows Installer to identify the product family and to
# replace older versions instead of installing side by side. It must be a valid GUID.

# Recommendation when to change: only if the product is renamed or fundamentally changed 
# (for instance, a new version is created that is not compatible with the old one).
# Then a new UpgradeCode has to be generated and the old one is retired.
UPGRADE_CODE="0AD4CBBC-324F-4378-925B-D8F86218FAEA"

WIXL=${WIXL:-wixl}

# Check arguments and distribution directory.
if [ $# -ne 3 ]; then
  echo "usage: $0 <distribution-dir> <output-msi> <version>" >&2
  exit 2
fi
DISTDIR=$1
OUTMSI=$2
VERSION=$3

if [ ! -d "$DISTDIR" ]; then
  echo "ERROR: distribution directory not found: $DISTDIR" >&2
  exit 2
fi

# MSI ProductVersion must be numeric "major.minor.build".
# Why: efa versions carry beta markers such as "2.4.1#19", which Windows Installer rejects.
# The build number is limited to 5 digits, because Windows Installer uses a 16-bit integer for it.
# The major and minor numbers are limited to 3 digits, because Windows Installer uses a 16-bit integer for them as well.
# The MSI version is derived from the efa version by stripping any non-numeric suffix.
MSI_VERSION=$(printf '%s' "$VERSION" | sed -n -E 's/^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,5}).*$/\1.\2.\3/p')
if [ -z "$MSI_VERSION" ]; then
  echo "ERROR: cannot derive an MSI version from '$VERSION' (expected x.y.z)" >&2
  exit 2
fi

if ! command -v "$WIXL" >/dev/null 2>&1; then
  echo "ERROR: wixl '$WIXL' not found. See windowsmsiinstaller-msitools.md, section 4.2." >&2
  exit 2
fi

# The location is the same regardless of the directory the script
# is started from, so the kept files are always found at the same place.
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

# Why these checks: the ZIP needs these tools and files. Checking them before the MSI is built
# avoids a failure after the long build, and a partial package is never left behind.
for tool in zip html2text; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "ERROR: required tool '$tool' not found. Install the package '$tool'." >&2
    exit 2
  fi
done

# Why these paths:  COPYING.TXT (repository root) ist the license text of the
# project. They are located relative to this script, so the build does not depend on the current directory.
COPYING_SRC="$SCRIPT_DIR/../../root/COPYING.TXT"
README_DE_SRC="$SCRIPT_DIR/windowsmsiinstaller-readme-de.txt"
README_EN_SRC="$SCRIPT_DIR/windowsmsiinstaller-readme-en.txt"
# Why these files: the changelogs and images are part of the distribution's doc folder and are
# shipped unchanged, so the user gets the release documentation without unpacking the full distribution.
DOC_FILES=(changelog_de.html changelog_en.html line.png circle.png)
for src in "$COPYING_SRC" "$README_DE_SRC" "$README_EN_SRC"; do
  if [ ! -f "$src" ]; then
    echo "ERROR: file for the installation ZIP not found: $src" >&2
    exit 2
  fi
done
for docfile in "${DOC_FILES[@]}"; do
  if [ ! -f "$DISTDIR/doc/$docfile" ]; then
    echo "ERROR: file for the installation ZIP not found: $DISTDIR/doc/$docfile" >&2
    exit 2
  fi
done

# the generated wixl configuration stays at a known place, so every run, 
# including a failed one, can be reviewed afterwards.
TMPDIR="$SCRIPT_DIR/msiinstaller-data"
mkdir -p "$TMPDIR"

# Why rm -rf: files of an earlier run must not mix with the new configuration.
WORK="$TMPDIR/efa-msi-last"
rm -rf "$WORK"
mkdir -p "$WORK"
STAGE="$WORK/stage"

echo "Creating staging copy ..."
echo "------------------------------------------------------------------"
# CRLF conversion and file filtering must not modify the distribution,
# which is also used for the zip/tar archives. So we do the conversion in a staging copy.
cp -a "$DISTDIR" "$STAGE"

# Linux launchers are not part of the Windows package.
find "$STAGE" -type f \( -name '*.sh' -o -name '*.tmp' -o -name '*.bak' \) -delete

# We provide an html file for the java download in the Start Menu.
# The Start Menu entry opens it in the default browser,
# so the instructions are available without the installer fetching anything from the internet.
# The page is generated from a template, which contains the efa version.
JAVA_PAGE_SRC="$SCRIPT_DIR/windowsmsiinstaller-javadownload.html"
if [ ! -f "$JAVA_PAGE_SRC" ]; then
  echo "ERROR: Java help page not found: $JAVA_PAGE_SRC" >&2
  exit 2
fi
sed "s|@EFA_VERSION@|$VERSION|g" "$JAVA_PAGE_SRC" > "$STAGE/efa-Java-Download.html"

echo "Converting .bat files to CRLF ..."
echo "------------------------------------------------------------------"
# CRLF: cmd.exe parses CALL and GOTO labels reliably only with CRLF line endings.
# Strip first: running the script twice must not produce CRCRLF line endings.
find "$STAGE" -type f -name '*.bat' -exec sed -i 's/\r$//; s/$/\r/' {} +

# Escapes text for use inside XML attributes and elements.
xml_escape() {
  printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g' -e 's/"/\&quot;/g' -e "s/'/\&apos;/g"
}

echo "Generating directory and file tree ..."
echo "------------------------------------------------------------------"
TREE="$WORK/tree.part"
COMPREFS="$WORK/compref.part"
: > "$TREE"
: > "$COMPREFS"

DIR_COUNT=0
FILE_COUNT=0
FOUND_BTHS=0
FOUND_BASE=0
FOUND_DOC=0
FOUND_LOGO=0
# wixl needs nested Directory elements, not DirectoryRef fragments.
# cur holds the directory names that are currently open below INSTALLDIR.
cur=()

while IFS= read -r abs; do
  rel=${abs#"$STAGE"/}
  IFS=/ read -r -a parts <<< "$rel"
  ndirs=$(( ${#parts[@]} - 1 ))
  dirs=("${parts[@]:0:ndirs}")

  # Why common prefix: the file list is sorted, so files of one directory are contiguous.
  # Only the directories that differ from the previous file have to be closed or opened.
  # Why LC_ALL=C in the find/sort below: locale collation ignores punctuation, so names like
  # "help/x", "helpx.txt" and "help/y" could interleave and split one directory into two.
  # Byte order keeps every directory contiguous.
  common=0
  while [ "$common" -lt "${#cur[@]}" ] && [ "$common" -lt "$ndirs" ] \
        && [ "${cur[$common]}" = "${dirs[$common]}" ]; do
    common=$((common + 1))
  done
  for ((k = common; k < ${#cur[@]}; k++)); do
    printf '</Directory>\n' >> "$TREE"
  done
  cur=("${cur[@]:0:common}")
  for ((k = common; k < ndirs; k++)); do
    DIR_COUNT=$((DIR_COUNT + 1))
    printf '<Directory Id="d%d" Name="%s">\n' "$DIR_COUNT" "$(xml_escape "${dirs[$k]}")" >> "$TREE"
    cur+=("${dirs[$k]}")
  done

  # The two launchers get fixed File Ids, because the shortcuts reference them directly.
  FILE_COUNT=$((FILE_COUNT + 1))
  file_id="f$FILE_COUNT"
  case "$rel" in
    efaBths.bat) file_id="fBths"; FOUND_BTHS=1 ;;
    efaBase.bat) file_id="fBase"; FOUND_BASE=1 ;;
    # Why a fixed Id: the Start Menu documentation shortcut references this file directly.
    doc/index_de.html) file_id="fDocIndex"; FOUND_DOC=1 ;;
    # Why a flag only: the logo is referenced by relative path from the Java page, not by Id.
    doc/efa2.png) FOUND_LOGO=1 ;;
    # Why a fixed Id: the Start Menu Java entry references this page directly.
    efa-Java-Download.html) file_id="fJavaDownload" ;;
  esac

  # Why one component per file with Guid="*": every file gets its own key path and
  # Windows Installer generates the GUID. Per-file components give precise repair and uninstall.
  printf '<Component Id="c%d" Guid="*">\n<File Id="%s" Source="%s" KeyPath="yes" />\n</Component>\n' \
    "$FILE_COUNT" "$file_id" "$(xml_escape "$abs")" >> "$TREE"
  printf '<ComponentRef Id="c%d" />\n' "$FILE_COUNT" >> "$COMPREFS"
done < <(LC_ALL=C find "$STAGE" -type f | LC_ALL=C sort)

for ((k = 0; k < ${#cur[@]}; k++)); do
  printf '</Directory>\n' >> "$TREE"
done

# Why this check: the shortcuts would otherwise reference a missing file and fail at build time
# with a less obvious message.
if [ "$FOUND_BTHS" -ne 1 ] || [ "$FOUND_BASE" -ne 1 ]; then
  echo "ERROR: efaBths.bat or efaBase.bat missing in distribution" >&2
  exit 2
fi
# Why this check: the documentation shortcut would otherwise reference a missing file.
if [ "$FOUND_DOC" -ne 1 ]; then
  echo "ERROR: doc/index_de.html missing in distribution" >&2
  exit 2
fi
# Why this check: the Java page shows the logo, and a missing image would silently degrade it.
if [ "$FOUND_LOGO" -ne 1 ]; then
  echo "ERROR: doc/efa2.png missing in distribution" >&2
  exit 2
fi
echo "Files: $FILE_COUNT, directories: $DIR_COUNT"

echo "Writing wixl source ..."
echo "------------------------------------------------------------------"
PRODUCT="$WORK/Product.wxs"
# InstallScope perUser: efa is installed for the current user only, so no administrator
# rights are required and the files stay in the user's profile.
# no wizard: wixl cannot build WixUI_InstallDir. The default folder is used; another
# folder can only be set with msiexec INSTALLDIR=... (see the documentation).
cat > "$PRODUCT" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
  <Product Id="*" Name="efa2" Language="1031" Manufacturer="efa2Build"
           Version="${MSI_VERSION}" UpgradeCode="${UPGRADE_CODE}">

    <Package InstallerVersion="500" Compressed="yes" InstallScope="perUser"
             InstallPrivileges="limited" Description="efa2 Logbook installer"
             Comments="efa2 Logbook - Installation fuer den aktuellen Benutzer" />

    <!-- MajorUpgrade: replaces older efa versions instead of installing side by side. -->
    <!-- AllowSameVersionUpgrades: beta builds with the same numeric version (e.g. 2.4.1_#19
         and 2.4.1_#20) must replace each other instead of being rejected. -->
    <MajorUpgrade DowngradeErrorMessage="Eine neuere Version von efa2 ist bereits installiert."
                  AllowSameVersionUpgrades="yes" />

    <!-- EmbedCab: a single MSI file is easier to distribute and to validate. -->
    <Media Id="1" Cabinet="efa.cab" EmbedCab="yes" />

    <Icon Id="efa.ico" SourceFile="$(xml_escape "$STAGE/efa.ico")" />
    <Property Id="ARPPRODUCTICON" Value="efa.ico" />
    <!-- ARP properties: the Windows uninstall list links to the support forum and project page. -->
    <Property Id="ARPHELPLINK" Value="http://forum.nmichael.de" />
    <Property Id="ARPURLINFOABOUT" Value="http://efa.nmichael.de" />

    <!-- LocalAppDataFolder: user-writable, no administrator rights needed.
         This enables the integrated Online-Update of efa2 to update an existing version. -->
    <Directory Id="TARGETDIR" Name="SourceDir">
      <Directory Id="LocalAppDataFolder">
        <Directory Id="INSTALLDIR" Name="efa">
$(cat "$TREE")
        </Directory>
      </Directory>

      <Directory Id="ProgramMenuFolder">
        <Directory Id="AppMenuDir" Name="efa">

          <!-- RegistryValue key path: a per-user shortcut component needs a key path,
               and the HKCU value keeps it tied to the current user. -->
          <Component Id="cmpStartMenuShortcuts" Guid="*">
            <Shortcut Id="scStartBths" Name="efa Bootshaus" Description="efa Bootshaus"
                      Target="[#fBths]" WorkingDirectory="INSTALLDIR" Icon="efa.ico" />
            <Shortcut Id="scStartBase" Name="efa Base" Description="efa Base"
                      Target="[#fBase]" WorkingDirectory="INSTALLDIR" Icon="efa.ico" />
            <!-- Start Menu entry: the documentation is reachable without searching the install folder. -->
            <Shortcut Id="scStartDoc" Name="efa Dokumentation" Description="efa Dokumentation"
                      Target="[#fDocIndex]" />
            <!-- Start Menu entry for Java: the page explains which Java version efa needs. -->
            <Shortcut Id="scStartJava" Name="efa Java-Download" Description="efa Java-Download"
                      Target="[#fJavaDownload]" />
            <RegistryValue Root="HKCU" Key="Software\efa\Installer" Name="StartMenuShortcuts"
                           Type="integer" Value="1" KeyPath="yes" />
            <!-- RemoveFolder: the Start Menu folder "efa" is removed on uninstall if empty. -->
            <RemoveFolder Id="rfAppMenuDir" On="uninstall" />
          </Component>

        </Directory>
      </Directory>

      <Directory Id="DesktopFolder">
        <Component Id="cmpDesktopShortcuts" Guid="*">
          <Shortcut Id="scDesktopBths" Name="efaBths" Description="efa Bootshaus"
                    Target="[#fBths]" WorkingDirectory="INSTALLDIR" Icon="efa.ico" />
          <Shortcut Id="scDesktopBase" Name="efaBase" Description="efa Base"
                    Target="[#fBase]" WorkingDirectory="INSTALLDIR" Icon="efa.ico" />
          <RegistryValue Root="HKCU" Key="Software\efa\Installer" Name="DesktopShortcuts"
                         Type="integer" Value="1" KeyPath="yes" />
        </Component>
      </Directory>
    </Directory>

    <Feature Id="Main" Title="efa" Level="1">
$(cat "$COMPREFS")
      <ComponentRef Id="cmpStartMenuShortcuts" />
    </Feature>

    <!-- Separate feature DesktopShortcuts: the desktop shortcuts can be left out with
         msiexec ... REMOVE=DesktopShortcuts without touching the program files. -->
    <Feature Id="DesktopShortcuts" Title="Desktop-Verknuepfungen" Level="1"
             Description="Legt Verknuepfungen auf dem Desktop an.">
      <ComponentRef Id="cmpDesktopShortcuts" />
    </Feature>

  </Product>
</Wix>
EOF

echo "Building MSI with msitools (wixl) ..."
echo "------------------------------------------------------------------"
mkdir -p "$(dirname "$OUTMSI")"
# parameter -a x64: the package targets 64-bit Windows, matching the WiX 5 variant.
"$WIXL" -v -a x64 -o "$OUTMSI" "$PRODUCT"

# ==========================================================================
# CODE SIGNING (disabled, see windowsmsiinstaller-msitools.md, section 6). To enable later,
# remove the leading "# " from each line. The password is read from a file, because
# command line arguments are visible to other users via the process list.
# ==========================================================================
# SIGN_PFX=${SIGN_PFX:?set SIGN_PFX to the .pfx certificate path}
# SIGN_PASSFILE=${SIGN_PASSFILE:?set SIGN_PASSFILE to a file containing the password}
# SIGNED="$OUTMSI.signed"
# osslsigncode sign -pkcs12 "$SIGN_PFX" -readpass "$SIGN_PASSFILE" \
#   -n "efa" -i "<project URL>" \
#   -ts "<RFC 3161 timestamp server URL>" -h sha256 \
#   -in "$OUTMSI" -out "$SIGNED"
# mv "$SIGNED" "$OUTMSI"
# ==========================================================================

if [ ! -f "$OUTMSI" ]; then
  echo "ERROR: MSI was not created: $OUTMSI" >&2
  exit 1
fi

echo "MSI created: $OUTMSI (ProductVersion $MSI_VERSION)"
# the kept wixl configuration and staging copy are easy to find.
# and makes it easy to run the validation batch file next, which checks the MSI and the ZIP.
echo "Build files kept in: $WORK"
echo "Next step on Windows: validatemsi-msitools.bat (see windowsmsiinstaller-msitools.md, section 7)."

# ==========================================================================
# INSTALLATION PACKAGE (ZIP)
# Creating a ZIP: the MSI, the licenses, the bilingual notes and the Java instructions are
# delivered together, so no file is lost when the package is passed on.
# As the MSI provides no wizard or automatic installation of a JRE, 
# the user can read the notes before starting the installation and does not
# feel overwhelmed with an almost 'silent' installer that explains very little.
# ==========================================================================
ZIPDIR="$WORK/zip"
rm -rf "$ZIPDIR"
mkdir -p "$ZIPDIR"

# CRLF: Windows Notepad shows LF-only text files as one long line.
to_crlf() { sed -e 's/\r$//' -e 's/$/\r/'; }

# sanitized name: versions such as 2.4.1_#19 would otherwise put a '#' into the file name.
SAFE_VERSION=${VERSION//[^0-9A-Za-z._-]/_}
ZIPFILE="$(cd "$(dirname "$OUTMSI")" && pwd)/efa${SAFE_VERSION}-msi-windows-installer.zip"

# create copy: the archive gets exactly these files, and the source files stay untouched.
cp "$OUTMSI" "$ZIPDIR/$(basename "$OUTMSI")"
to_crlf < "$COPYING_SRC" > "$ZIPDIR/COPYING.TXT"
sed "s|@EFA_VERSION@|$VERSION|g" "$README_DE_SRC" | to_crlf > "$ZIPDIR/README_DE.txt"
sed "s|@EFA_VERSION@|$VERSION|g" "$README_EN_SRC" | to_crlf > "$ZIPDIR/README_EN.txt"

# changelog subdirectory: the changelogs and images are grouped under changelog/, so the top level
# of the archive stays limited to the MSI and the main documents.
# no CRLF conversion: HTML and PNG files are copied byte for byte, converting them would corrupt the PNG images.
mkdir -p "$ZIPDIR/changelog"
for docfile in "${DOC_FILES[@]}"; do
  cp "$DISTDIR/doc/$docfile" "$ZIPDIR/changelog/$docfile"
done

# rm -f: zip would otherwise add files to an old archive instead of replacing it.
rm -f "$ZIPFILE"
# explicit file list: the archive contains exactly the intended files.
# cd: zip stores the names as given, so the archive has no folder structure.
# -X: no extra file attributes, so the archive does not depend on the build host.
(cd "$ZIPDIR" && zip -q -X -r "$ZIPFILE" \
  "$(basename "$OUTMSI")" COPYING.TXT README_DE.txt README_EN.txt "changelog")

if [ ! -f "$ZIPFILE" ]; then
  echo "ERROR: ZIP was not created: $ZIPFILE" >&2
  exit 1
fi
echo "Installation package created: $ZIPFILE"


exit 0
