#!/bin/bash
# windowsmsiinstaller-msitools.sh
# Builds the efa Windows Installer package (MSI) on Linux with msitools (wixl).
# Variant of windowsmsiinstaller.sh (WiX 5). Both are kept for later comparison.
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
# Note: wixl reads the WiX 3 schema (namespace http://schemas.microsoft.com/wix/2006/wi).

set -euo pipefail

# Fixed product family GUID. Why: identical to the WiX 5 variant, so both packages describe
# the same product. It must never change between releases.
UPGRADE_CODE="0AD4CBBC-324F-4378-925B-D8F86218FAEA"

# Why a shortcut file: wixl has no wizard, so the JDK download link is offered as a
# Start Menu entry instead of a wizard page.
JDK_URL="https://learn.microsoft.com/de-de/java/openjdk/download"

WIXL=${WIXL:-wixl}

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
MSI_VERSION=$(printf '%s' "$VERSION" | sed -n -E 's/^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,5}).*$/\1.\2.\3/p')
if [ -z "$MSI_VERSION" ]; then
  echo "ERROR: cannot derive an MSI version from '$VERSION' (expected x.y.z)" >&2
  exit 2
fi

if ! command -v "$WIXL" >/dev/null 2>&1; then
  echo "ERROR: wixl '$WIXL' not found. See windowsmsiinstaller-msitools.md, section 4.2." >&2
  exit 2
fi

# Why relative to the script: the location is the same regardless of the directory the script
# is started from, so the kept files are always found at the same place.
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

# Why a fixed directory below the script directory: the generated wixl configuration stays at a
# known place, so every run, including a failed one, can be reviewed afterwards.
TMPDIR="$SCRIPT_DIR/msiinstaller-data"
mkdir -p "$TMPDIR"

# Why rm -rf: files of an earlier run must not mix with the new configuration.
WORK="$TMPDIR/efa-msi-last"
rm -rf "$WORK"
mkdir -p "$WORK"
STAGE="$WORK/stage"

echo "Creating staging copy ..."
echo "------------------------------------------------------------------"
# Why a copy: CRLF conversion and file filtering must not modify the distribution,
# which is also used for the zip/tar archives.
cp -a "$DISTDIR" "$STAGE"

# Linux launchers are not part of the Windows package.
find "$STAGE" -type f \( -name '*.sh' -o -name '*.tmp' -o -name '*.bak' \) -delete

echo "Converting .bat files to CRLF ..."
echo "------------------------------------------------------------------"
# Why CRLF: cmd.exe parses CALL and GOTO labels reliably only with CRLF line endings.
# Why strip first: running the script twice must not produce CRCRLF line endings.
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
# Why a stack: wixl needs nested Directory elements, not DirectoryRef fragments.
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
echo "Files: $FILE_COUNT, directories: $DIR_COUNT"

# The JDK link is a .url file, because wixl does not support the WiX UI wizard page.
# Why CRLF inside: Windows shortcut files are read more reliably with CRLF line endings.
URL_FILE="$WORK/efa-JDK-Download.url"
printf '[InternetShortcut]\r\nURL=%s\r\n' "$JDK_URL" > "$URL_FILE"

echo "Writing wixl source ..."
echo "------------------------------------------------------------------"
PRODUCT="$WORK/Product.wxs"
# Why InstallScope perUser: efa is installed for the current user only, so no administrator
# rights are required and the files stay in the user's profile.
# Why no wizard: wixl cannot build WixUI_InstallDir. The default folder is used; another
# folder can only be set with msiexec INSTALLDIR=... (see the documentation).
cat > "$PRODUCT" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
  <Product Id="*" Name="efa" Language="1031" Manufacturer="efa"
           Version="${MSI_VERSION}" UpgradeCode="${UPGRADE_CODE}">

    <Package InstallerVersion="500" Compressed="yes" InstallScope="perUser"
             InstallPrivileges="limited" Description="efa installer" />

    <!-- Why MajorUpgrade: replaces older efa versions instead of installing side by side. -->
    <MajorUpgrade DowngradeErrorMessage="Eine neuere Version von efa ist bereits installiert." />

    <!-- Why EmbedCab: a single MSI file is easier to distribute and to validate. -->
    <Media Id="1" Cabinet="efa.cab" EmbedCab="yes" />

    <Icon Id="efa.ico" SourceFile="$(xml_escape "$STAGE/efa.ico")" />
    <Property Id="ARPPRODUCTICON" Value="efa.ico" />

    <!-- Why LocalAppDataFolder: user-writable, no administrator rights needed. -->
    <Directory Id="TARGETDIR" Name="SourceDir">
      <Directory Id="LocalAppDataFolder">
        <Directory Id="INSTALLDIR" Name="efa">
$(cat "$TREE")
        </Directory>
      </Directory>

      <Directory Id="ProgramMenuFolder">
        <Directory Id="AppMenuDir" Name="efa">

          <!-- Why a RegistryValue key path: a per-user shortcut component needs a key path,
               and the HKCU value keeps it tied to the current user. -->
          <Component Id="cmpStartMenuShortcuts" Guid="*">
            <Shortcut Id="scStartBths" Name="efaBths" Description="efa Bootshaus"
                      Target="[#fBths]" WorkingDirectory="INSTALLDIR" Icon="efa.ico" />
            <Shortcut Id="scStartBase" Name="efaBase" Description="efa Base"
                      Target="[#fBase]" WorkingDirectory="INSTALLDIR" Icon="efa.ico" />
            <RegistryValue Root="HKCU" Key="Software\efa\Installer" Name="StartMenuShortcuts"
                           Type="integer" Value="1" KeyPath="yes" />
            <!-- Why RemoveFolder: the Start Menu folder "efa" is removed on uninstall if empty. -->
            <RemoveFolder Id="rfAppMenuDir" On="uninstall" />
          </Component>

          <!-- Why a separate component: the JDK link is removed with the program on uninstall. -->
          <Component Id="cmpJdkLink" Guid="*">
            <File Id="fJdkLink" Name="efa-JDK-Download.url" Source="$URL_FILE" KeyPath="yes" />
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
      <ComponentRef Id="cmpJdkLink" />
      <ComponentRef Id="cmpDesktopShortcuts" />
    </Feature>

  </Product>
</Wix>
EOF

echo "Building MSI with msitools (wixl) ..."
echo "------------------------------------------------------------------"
mkdir -p "$(dirname "$OUTMSI")"
# Why -a x64: the package targets 64-bit Windows, matching the WiX 5 variant.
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
# Why this line: the kept wixl configuration and staging copy are easy to find.
echo "Build files kept in: $WORK"
echo "Next step on Windows: validatemsi-msitools.bat (see windowsmsiinstaller-msitools.md, section 7)."
exit 0
