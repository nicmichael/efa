#!/bin/bash
# windowsmsiinstaller.sh
# Builds the efa Windows Installer package (MSI) on Linux with the WiX Toolset v5 CLI.
#
# Usage:
#   windowsmsiinstaller.sh <distribution-dir> <output-msi> <version>
#     distribution-dir  prepared distribution tree (makeDist.sh: $MAKEDIST)
#     output-msi        target file, e.g. $DIST/efa2.4.1.msi
#     version           efa version as passed to makeDist.sh, e.g. 2.4.1 or 2.4.1#19
#
# Environment (optional):
#   WIX           path to the wix binary            (default: wix)
#   WIX_VERSION   WiX release used for the build     (default: 5.0.2, must match validatemsi.bat)
#
# Design and requirements: see windowsmsiinstaller.md

set -euo pipefail

# Fixed product family GUID. Why fixed: Windows Installer finds older versions with this
# value and performs an upgrade. It must never change between releases.
UPGRADE_CODE="0AD4CBBC-324F-4378-925B-D8F86218FAEA"

# WiX release and extension used for the build.
# Why pinned: the same WiX version on Linux and Windows keeps validation results comparable.
WIX=${WIX:-wix}
WIX_VERSION=${WIX_VERSION:-5.0.2}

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
# The beta number is therefore not part of the MSI version.
MSI_VERSION=$(printf '%s' "$VERSION" | sed -n -E 's/^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,5}).*$/\1.\2.\3/p')
if [ -z "$MSI_VERSION" ]; then
  echo "ERROR: cannot derive an MSI version from '$VERSION' (expected x.y.z)" >&2
  exit 2
fi

if ! command -v "$WIX" >/dev/null 2>&1; then
  echo "ERROR: WiX CLI '$WIX' not found. See windowsmsiinstaller.md, section 4.1." >&2
  exit 2
fi

WORK=$(mktemp -d "${TMPDIR:-/tmp}/efa-msi.XXXXXX")
# Why a trap: the work directory contains a copy of the distribution and must not
# remain on disk after a failed build either.
trap 'rm -rf "$WORK"' EXIT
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

echo "Creating license file (RTF) ..."
echo "------------------------------------------------------------------"
LICENSE_TXT="$STAGE/COPYING.TXT"
if [ ! -f "$LICENSE_TXT" ]; then
  echo "ERROR: COPYING.TXT missing in distribution" >&2
  exit 2
fi
# WixUI_InstallDir requires the license as RTF, so the plain text is converted here.
# Why escaping: backslash and braces have a special meaning in RTF and would corrupt the document.
# Note: COPYING.TXT must be ASCII; non-ASCII characters need RTF \'xx escapes.
LICENSE_RTF="$WORK/license.rtf"
{
  printf '{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0\\fswiss Arial;}}\\f0\\fs20\n'
  sed -e 's/\\/\\\\/g' -e 's/{/\\{/g' -e 's/}/\\}/g' -e 's/$/\\par/' "$LICENSE_TXT" | tr -d '\r'
  printf '}\n'
} > "$LICENSE_RTF"

# Escapes text for use inside XML attributes and elements.
xml_escape() {
  printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g' -e 's/"/\&quot;/g' -e "s/'/\&apos;/g"
}

echo "Generating file and directory list ..."
echo "------------------------------------------------------------------"
DIRFRAG="$WORK/directories.part"
COMPFRAG="$WORK/components.part"
: > "$DIRFRAG"
: > "$COMPFRAG"

declare -A DIR_ID
DIR_COUNT=0

# Registers a directory (path relative to the install root) once.
# Why flat DirectoryRef entries: each directory is declared against its parent by Id,
# so no nested directory tree has to be generated in bash.
ensure_dir() {
  local rel=$1
  if [ -z "$rel" ] || [ -n "${DIR_ID[$rel]:-}" ]; then
    return 0
  fi
  local parent name parent_id
  parent=$(dirname "$rel")
  name=$(basename "$rel")
  if [ "$parent" = "." ]; then
    parent=""
  fi
  ensure_dir "$parent"
  parent_id="INSTALLFOLDER"
  if [ -n "$parent" ]; then
    parent_id=${DIR_ID[$parent]}
  fi
  DIR_COUNT=$((DIR_COUNT + 1))
  DIR_ID[$rel]="d$DIR_COUNT"
  printf '      <DirectoryRef Id="%s">\n        <Directory Id="%s" Name="%s" />\n      </DirectoryRef>\n' \
    "$parent_id" "${DIR_ID[$rel]}" "$(xml_escape "$name")" >> "$DIRFRAG"
}

FILE_COUNT=0
FOUND_BTHS=0
FOUND_BASE=0
while IFS= read -r abs; do
  rel=${abs#"$STAGE"/}
  dir=$(dirname "$rel")
  if [ "$dir" = "." ]; then
    dir=""
  fi
  ensure_dir "$dir"
  dir_ref="INSTALLFOLDER"
  if [ -n "$dir" ]; then
    dir_ref=${DIR_ID[$dir]}
  fi

  # The two launchers get fixed File Ids, because the shortcuts reference them directly.
  FILE_COUNT=$((FILE_COUNT + 1))
  file_id="f$FILE_COUNT"
  case "$rel" in
    efaBths.bat) file_id="fBths"; FOUND_BTHS=1 ;;
    efaBase.bat) file_id="fBase"; FOUND_BASE=1 ;;
  esac

  # Why one component per file with Guid="*": every file gets its own key path and
  # Windows Installer generates the GUID at build time. Per-file components give
  # precise repair and uninstall behaviour.
  printf '      <Component Id="c%d" Guid="*" Directory="%s">\n        <File Id="%s" Source="%s" KeyPath="yes" />\n      </Component>\n' \
    "$FILE_COUNT" "$dir_ref" "$file_id" "$(xml_escape "$abs")" >> "$COMPFRAG"
done < <(find "$STAGE" -type f | sort)

# Why this check: the shortcuts would otherwise reference a missing file and fail at build time
# with a less obvious message.
if [ "$FOUND_BTHS" -ne 1 ] || [ "$FOUND_BASE" -ne 1 ]; then
  echo "ERROR: efaBths.bat or efaBase.bat missing in distribution" >&2
  exit 2
fi
echo "Files: $FILE_COUNT, directories: $DIR_COUNT"

echo "Writing WiX sources ..."
echo "------------------------------------------------------------------"
GENERATED="$WORK/Generated.wxs"
{
  echo '<?xml version="1.0" encoding="UTF-8"?>'
  echo '<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs">'
  echo '  <Fragment>'
  cat "$DIRFRAG"
  echo '    <ComponentGroup Id="AppFiles">'
  cat "$COMPFRAG"
  echo '    </ComponentGroup>'
  echo '  </Fragment>'
  echo '</Wix>'
} > "$GENERATED"

PRODUCT="$WORK/Product.wxs"
# Why the Package is perUser: efa is installed for the current user only, so no
# administrator rights are required and the files stay in the user's profile.
cat > "$PRODUCT" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs"
     xmlns:ui="http://wixtoolset.org/schemas/v4/wxs/ui">
  <Package Name="efa" Manufacturer="efa" Version="${MSI_VERSION}"
           UpgradeCode="${UPGRADE_CODE}" Scope="perUser">

    <!-- Why MajorUpgrade: replaces older efa versions instead of installing side by side. -->
    <MajorUpgrade DowngradeErrorMessage="!(loc.DowngradeError)" />

    <!-- Why EmbedCab: a single MSI file is easier to distribute and to validate. -->
    <MediaTemplate EmbedCab="yes" />

    <Icon Id="efa.ico" SourceFile="$(xml_escape "$STAGE/efa.ico")" />
    <Property Id="ARPPRODUCTICON" Value="efa.ico" />

    <!-- Default install location: user-writable, no administrator rights needed.
         The user may choose another folder in the install dialog (WixUI_InstallDir). -->
    <StandardDirectory Id="LocalAppDataFolder">
      <Directory Id="INSTALLFOLDER" Name="efa" />
    </StandardDirectory>

    <StandardDirectory Id="ProgramMenuFolder">
      <Directory Id="AppMenuDir" Name="efa" />
    </StandardDirectory>

    <StandardDirectory Id="DesktopFolder" />

    <!-- Why a separate component per shortcut location: each component needs a key path.
         A per-user registry value is used as key path, because shortcuts in a per-user
         package must not depend on the installing machine's state. -->
    <ComponentGroup Id="Shortcuts">
      <Component Id="cmpStartMenuShortcuts" Guid="*" Directory="AppMenuDir">
        <Shortcut Id="scStartBths" Name="efaBths" Description="efa Bootshaus"
                  Target="[#fBths]" WorkingDirectory="INSTALLFOLDER" Icon="efa.ico" />
        <Shortcut Id="scStartBase" Name="efaBase" Description="efa Base"
                  Target="[#fBase]" WorkingDirectory="INSTALLFOLDER" Icon="efa.ico" />
        <RegistryValue Root="HKCU" Key="Software\efa\Installer" Name="StartMenuShortcuts"
                       Type="integer" Value="1" KeyPath="yes" />
        <!-- Why RemoveFolder: the Start Menu folder "efa" is removed on uninstall if empty. -->
        <RemoveFolder Id="rfAppMenuDir" On="uninstall" />
      </Component>

      <Component Id="cmpDesktopShortcuts" Guid="*" Directory="DesktopFolder">
        <Shortcut Id="scDesktopBths" Name="efaBths" Description="efa Bootshaus"
                  Target="[#fBths]" WorkingDirectory="INSTALLFOLDER" Icon="efa.ico" />
        <Shortcut Id="scDesktopBase" Name="efaBase" Description="efa Base"
                  Target="[#fBase]" WorkingDirectory="INSTALLFOLDER" Icon="efa.ico" />
        <RegistryValue Root="HKCU" Key="Software\efa\Installer" Name="DesktopShortcuts"
                       Type="integer" Value="1" KeyPath="yes" />
      </Component>
    </ComponentGroup>

    <Feature Id="Main" Title="efa" Level="1">
      <ComponentGroupRef Id="AppFiles" />
      <ComponentGroupRef Id="Shortcuts" />
    </Feature>

    <!-- Wizard: WixUI_InstallDir (welcome, license, folder choice, progress, finish).
         Why this UI: it offers the folder choice the user asked for. -->
    <ui:WixUI Id="WixUI_InstallDir" InstallDirectory="INSTALLFOLDER" />
    <WixVariable Id="WixUILicenseRtf" Value="$LICENSE_RTF" />

    <!-- JDK detection. Why: efa starts through java/javaw, which must be installed by the user.
         A missing JDK is reported with a link but does not block the installation.
         Each search returns a non-empty value if the registry key or variable exists. -->
    <Property Id="JDK_JAVASOFT" Secure="yes">
      <!-- Oracle JDK 9 and newer -->
      <RegistrySearch Id="JdkSearchJavaSoftJdk" Root="HKLM" Key="SOFTWARE\JavaSoft\JDK"
                      Type="directory" Win64="yes" />
    </Property>
    <Property Id="JDK_JAVASOFT8" Secure="yes">
      <!-- Oracle JDK 8 -->
      <RegistrySearch Id="JdkSearchJavaSoft8" Root="HKLM" Key="SOFTWARE\JavaSoft\Java Development Kit"
                      Type="directory" Win64="yes" />
    </Property>
    <Property Id="JDK_ADOPTIUM" Secure="yes">
      <RegistrySearch Id="JdkSearchAdoptium" Root="HKLM" Key="SOFTWARE\Eclipse Adoptium"
                      Type="directory" Win64="yes" />
    </Property>
    <Property Id="JDK_MICROSOFT" Secure="yes">
      <RegistrySearch Id="JdkSearchMicrosoft" Root="HKLM" Key="SOFTWARE\Microsoft\JDK"
                      Type="directory" Win64="yes" />
    </Property>
    <!-- Why JAVA_HOME: a user who set it manually has a JDK, even if no installer
         registered it. Note: efa itself uses PATH, not JAVA_HOME (see documentation). -->
    <Property Id="JDK_JAVA_HOME" Secure="yes">
      <RegistrySearch Id="JdkSearchJavaHome" Root="HKCU" Key="Environment" Name="JAVA_HOME"
                      Type="raw" />
    </Property>

    <!-- Dialog shown after the welcome page. The link opens the Microsoft OpenJDK download page. -->
    <UI>
      <Dialog Id="JdkInfoDlg" Width="370" Height="270" Title="!(loc.JdkDlg_Title)">
        <Control Id="Description" Type="Text" X="20" Y="60" Width="330" Height="110"
                 Transparent="yes" Text="!(loc.JdkDlg_Text)" />
        <Control Id="JdkFound" Type="Text" X="20" Y="172" Width="330" Height="20"
                 Transparent="yes" Text="!(loc.JdkFound)">
          <Condition Action="hide">NOT (JDK_JAVASOFT OR JDK_JAVASOFT8 OR JDK_ADOPTIUM OR JDK_MICROSOFT OR JDK_JAVA_HOME)</Condition>
        </Control>
        <Control Id="JdkMissing" Type="Text" X="20" Y="172" Width="330" Height="20"
                 Transparent="yes" Text="!(loc.JdkMissing)">
          <Condition Action="hide">JDK_JAVASOFT OR JDK_JAVASOFT8 OR JDK_ADOPTIUM OR JDK_MICROSOFT OR JDK_JAVA_HOME</Condition>
        </Control>
        <Control Id="JdkLink" Type="Hyperlink" X="20" Y="200" Width="330" Height="20"
                 Text="!(loc.JdkLink)" />
        <Control Id="Back" Type="PushButton" X="180" Y="243" Width="56" Height="17" Text="!(loc.WixUIBack)">
          <Publish Event="NewDialog" Value="WelcomeDlg">1</Publish>
        </Control>
        <Control Id="Next" Type="PushButton" X="236" Y="243" Width="56" Height="17" Default="yes" Text="!(loc.WixUINext)">
          <Publish Event="NewDialog" Value="LicenseAgreementDlg">1</Publish>
        </Control>
        <Control Id="Cancel" Type="PushButton" X="304" Y="243" Width="56" Height="17" Cancel="yes" Text="!(loc.WixUICancel)">
          <Publish Event="SpawnDialog" Value="CancelDlg">1</Publish>
        </Control>
      </Dialog>

      <!-- Why Order="999": makes this navigation the last one evaluated, so it replaces the
           default WelcomeDlg -> LicenseAgreementDlg step. Verify on the first build. -->
      <Publish Dialog="WelcomeDlg" Control="Next" Event="NewDialog" Value="JdkInfoDlg" Order="999">1</Publish>
    </UI>

    <!-- CODE SIGNING: disabled, no certificate available yet.
         Why it is documented here: an unsigned MSI works, but Windows SmartScreen
         warns on download and first run. The signing step is bash code at the end
         of windowsmsiinstaller.sh (block marked "CODE SIGNING"). To enable it:
           1. Store the .pfx file outside the repository.
           2. Store the password in a file readable only by the build user.
           3. Remove the leading "# " of that block and set SIGN_PFX and SIGN_PASSFILE. -->

  </Package>
</Wix>
EOF

LOCFILE="$WORK/strings.de-DE.wxl"
cat > "$LOCFILE" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<WixLocalization Culture="de-DE" xmlns="http://wixtoolset.org/schemas/v4/wxl">
  <String Id="DowngradeError">Eine neuere Version von efa ist bereits installiert.</String>
  <String Id="JdkDlg_Title">Java-Laufzeit (JDK)</String>
  <String Id="JdkDlg_Text">efa wird über Java gestartet. Dafür wird ein Java Development Kit (JDK 8 oder neuer) benötigt, dessen java- bzw. javaw-Programm im PATH verfügbar ist. Ein JDK kann auf der folgenden Seite heruntergeladen und selbst installiert werden. Die Installation von efa ist auch ohne JDK möglich.</String>
  <String Id="JdkFound">Ein JDK wurde auf diesem Computer erkannt.</String>
  <String Id="JdkMissing">Es wurde kein JDK erkannt. Bitte vor dem Start von efa installieren.</String>
  <String Id="JdkLink"><![CDATA[<a href="https://learn.microsoft.com/de-de/java/openjdk/download">Microsoft OpenJDK herunterladen</a>]]></String>
</WixLocalization>
EOF

echo "Building MSI with WiX $WIX_VERSION ..."
echo "------------------------------------------------------------------"
# Why explicit extension add: WiX 4 and newer do not ship UI extensions in the CLI itself.
"$WIX" extension add --global "WixToolset.UI.wixext/${WIX_VERSION}"

mkdir -p "$(dirname "$OUTMSI")"
"$WIX" build -arch x64 -culture de-DE -loc "$LOCFILE" \
  -ext WixToolset.UI.wixext \
  -out "$OUTMSI" "$PRODUCT" "$GENERATED"

# ==========================================================================
# CODE SIGNING (disabled, see the note in Product.wxs). To enable later, remove
# the leading "# " from each line. The password is read from a file, because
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
echo "Next step on Windows: validatemsi.bat (see windowsmsiinstaller.md, section 4)."
exit 0
