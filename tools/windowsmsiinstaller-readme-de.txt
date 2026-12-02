efa @EFA_VERSION@ - Installationshinweise
==========================================

Diese Datei gibt es auf Deutsch (README_DE.txt) und auf Englisch (README_EN.txt).

1. Voraussetzung: Java
----------------------
efa benötigt eine Java Runtime (JRE) oder ein Java Development Kit (JDK), in der
Version 17 oder höher.

Bitte installieren Sie eine der folgenden kostenlosen Varianten,
und laden Sie jeweils die MSI-Variante herunter. Sie bietet die einfachste Installation.

Option 1: Microsoft Build of OpenJDK
https://learn.microsoft.com/de-de/java/openjdk/download

Option 2: Eclipse Adoptium Temurin
https://adoptium.net/de/temurin/releases?version=25&amp;os=windows&amp;package=jre

2. Installation
---------------
- Starten Sie die Installation durch Doppelklick auf die MSI-Datei.
- efa wird immer nur für den aktuell angemeldeten Benutzer installiert. 
  Die Installation erfolgt in den Ordner %LOCALAPPDATA%\efa
- Administratorrechte sind nicht nötig.
- Desktop-Verknüpfungen werden standardmäßig angelegt. Wenn Sie keine möchten, installieren Sie mit
  msiexec /i efa2.msi REMOVE=DesktopShortcuts
- Nach der Installation wird keine Abschlussmeldung angezeigt.
- So schließen Sie die Installation ab: 
  Suchen Sie im Startmenü nach "efa" und starten Sie
  "efa Base" oder "efa Bootshaus".
- Da das Installationsverzeichnis für den angemeldeten Benutzer beschreibbar ist, 
  funktioniert das integrierte Online-Update von efa2 ohne Probleme.

3. Bestehende efa-Version (vor 2.5.4)
-------------------------------------
- Dieses Installationspaket kann eine bestehende efa-Version vor 2.5.4 NICHT aktualisieren.
- Die neue Version wird parallel zur alten auf der Festplatte installiert.
  Es gibt dann somit doppelte Verzeichnisse, z.B. C:\Users\<Benutzername>\AppData\Local\efa2 und
  c:\program files\efa2. 
  Es gibt auch doppelte Einträge im Startmenü, z.B. "efa Base" und "efa Bootshaus".
- Beim ersten Start der neuen efa-Version können Sie auf das Datenverzeichnis der bisherigen
  Version verweisen. Daten und Konfiguration der bisherigen Installation werden dann übernommen.
  Genauer gesagt: die beiden Versionen teilen sich das Datenverzeichnis.
- Die alte Version lässt sich nicht so ohne Weiteres deinstallieren, weil das Deinstallationsprogramm 
  nicht mit installiert wurde. Hinweise, wie die alte Version von der Festplatte entfernt werden kann,
  finden Sie im efa-Forum: http://forum.nmichael.de

4. Links und Dokumentation
--------------------------
- Homepage:                      http://efa.nmichael.de
- Support Forum:                 http://forum.nmichael.de
- DokuWiki:                      http://efa.nmichael.de/dokuwiki
- GitHub (Source und Downloads): https://github.com/nicmichael/efa/releases
- Änderungen (Changelog):       Unterverzeichnis "changelog": changelog_de.html (Deutsch) und changelog_en.html (Englisch)
