efa @EFA_VERSION@ - Installation notes
========================================

This file is available in German (README_DE.txt) and English (README_EN.txt).

1. Requirement: Java
--------------------
efa requires a Java Runtime (JRE) or a Java Development Kit (JDK), version 17 or higher.

Please install one of the following free variants and download the MSI variant. 
The MSI variant provides the easiest installation.

Option 1: Microsoft Build of OpenJDK
https://learn.microsoft.com/de-de/java/openjdk/download

Option 2: Eclipse Adoptium Temurin
https://adoptium.net/de/temurin/releases?version=25&amp;os=windows&amp;package=jre


2. Installation
---------------
- Start the installation by double-clicking the MSI file.
- efa is always installed for the currently logged-in user, in the folder
    %LOCALAPPDATA%\efa
- Administrator rights are not required.
- Desktop shortcuts are created by default. If you do not want them, install with
  msiexec /i efa2.msi REMOVE=DesktopShortcuts
- No completion message is shown after the installation.
- To complete the installation, search the Start Menu for "efa" and start
  "efa Base" or "efa Bootshaus".
- Because the installation folder is writable for the logged-in user, the integrated
  online update of efa2 works without problems.

3. Existing efa version (before 2.5.4)
--------------------------------------
- This installation package can NOT update an existing efa version before 2.5.4.
- The new version is installed side by side with the old one on the disk.
  As a result there are duplicate directories, e.g. C:\Users\<username>\AppData\Local\efa2 and
  c:\program files\efa2.
  There are also duplicate entries in the Start Menu, e.g. "efa Base" and "efa Bootshaus".
- At the first start of the new efa version you can point it to the data directory of the
  previous version. Data and configuration are then taken over.
  More precisely: both versions share the same data directory.
- The old version cannot easily be uninstalled, because its uninstall program was not
  installed together with it. Instructions on how to remove the old version from the disk
  can be found in the efa forum: http://forum.nmichael.de

4. Links and documentation
--------------------------
- Homepage:                      http://efa.nmichael.de
- Support Forum:                 http://forum.nmichael.de
- DokuWiki:                      http://efa.nmichael.de/dokuwiki
- GitHub (Source und Downloads): https://github.com/nicmichael/efa/releases
- Changelog:                    subdirectory "changelog": changelog_en.html (English) and changelog_de.html (German)
