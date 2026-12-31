efa @EFA_VERSION@ - Installation notes (Windows MSI package)
=============================================================

This file is available in German (README_DE.txt) and English (README_EN.txt).

1. Purpose and use cases
------------------------
The MSI package installs efa as a Windows application for each user. It is suitable for
single-user computers where efa is operated without administrator rights, and for
installations that are performed by script via msiexec.

2. Requirements
---------------
- Administrator rights are not required.
- Java Runtime (JRE) or Java Development Kit (JDK), version 17 or higher.
  Version 17 is the minimum version with which efa runs. For a new installation, a current
  Java version is recommended (e.g. 25), because the support period of Java 17 
  is expected to end 2027 and then will no longer receive security updates.
  
  Java distributions
  Recommendation: download the respective MSI package, because it ships 
  with an installer for Windows and is therefore the easiest to set up.

  Option 1: Microsoft Build of OpenJDK
  https://learn.microsoft.com/de-de/java/openjdk/download

  Option 2: Eclipse Adoptium Temurin
  https://adoptium.net/de/temurin/releases?version=25&os=windows&package=jre

3. Installation
---------------
Installation directory: %LOCALAPPDATA%\efa
- The installation is performed per user. No administrator rights are required.
- An existing efa installation using the msi package is updated/replaced automatically.
  Data and configuration are retained.
  Older installations are not updated. See chapter 5 and 6 for details.
- Because the directory is writable for the logged-in user, the integrated online update
  of efa2 can be run without elevated rights.
- Consequence: other Windows users on the same computer have no access to this installation.

Procedure:
- Start the installation by double-clicking the MSI file.
- No completion message is shown after the installation.
- Start efa from the Start Menu: "efa Base" or "efa Bootshaus".

4. Options of the installation package
--------------------------------------
REMOVE=DesktopShortcuts
  No desktop shortcuts are created. 
  Start Menu entries are still created regardless of this option.
  Call for disabling desktop shortcuts:
      msiexec /i efa2.msi REMOVE=DesktopShortcuts

5. Updating an existing efa version (2.5.4 or later)
----------------------------------------
- This installation package can update an existing efa version from 2.5.4 onwards.
- The new version is installed over the old one. Reverting to the old version is not
  possible afterwards.
- The data directory of the previous version is adopted automatically.
  Data and configuration are retained.

6. Updating an existing efa version (before 2.5.4)
--------------------------------------
- This installation package can NOT update an existing efa version before 2.5.4.
- The new version is installed side by side with the old one on the disk.
  Typical directories of the old version:
  - C:\Program Files\efa2 (system-wide installation)
  - %LOCALAPPDATA%\efa2 (per-user installation)
  There are also duplicate entries in the Start Menu, e.g. "efa Base" and "efa Bootshaus".
- At the first start of the new version you can point it to the data directory of the
  previous version. Data and configuration are then taken over.
  Both versions can then access the same data directory.
- Note: do not run the two program versions AT THE SAME TIME, because both write the same
  data and this can lead to inconsistent data.
- The old version cannot easily be uninstalled, because its uninstall program was not
  installed together with it. Instructions on how to remove the old version from the disk
  can be found in the efa forum: http://forum.nmichael.de

7. Typical pitfalls
-------------------
- Duplicate Start Menu entries and directories after switching to the new version are not
  an error; they result from the side-by-side installation.
- Running the old and the new version at the same time on the same data directory can
  lead to inconsistent data.
- Java 17 will soon no longer be supported. For new installations, choose a current Java version.

8. Links and documentation
--------------------------
- Homepage:                      http://efa.nmichael.de
- Support Forum:                 http://forum.nmichael.de
- DokuWiki:                      http://efa.nmichael.de/dokuwiki
- GitHub (Source and Downloads): https://github.com/nicmichael/efa/releases
- Changelog:                     Subdirectory "changelog":
                                 changelog_en.html (English) and changelog_de.html (German)
