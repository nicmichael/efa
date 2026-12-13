efa @EFA_VERSION@ - Installationshinweise (Windows MSI-Paket)
=============================================================

Diese Datei gibt es auf Deutsch (README_DE.txt) und auf Englisch (README_EN.txt).

1. Zweck und Anwendungsfälle
----------------------------
Das MSI-Paket installiert efa als Windows-Anwendung pro Benutzer. Es eignet sich für
Einzelplatzrechner, auf denen efa ohne Administratorrechte betrieben wird, sowie für
Installationen, die per Skript über msiexec durchgeführt werden.

2. Voraussetzungen
------------------
- Keine Administratorrechte erforderlich.
- Java Runtime (JRE) oder Java Development Kit (JDK) ab Version 17.
  Version 17 ist die Mindestversion, mit der efa lauffähig ist. Für eine Neuinstallation
  wird eine aktuelle Java-Version empfohlen (z. B. 25), da der Support-Zeitraum von Java 17
  voraussichtlich in 2027 endet und dann keine Sicherheitsupdates mehr erhält.
  
  Java-Distributionen:
  Empfehlung: Jeweils das MSI-Paket herunterladen, da es einen Installer für Windows mitbringt
  und daher am einfachsten einzurichten ist

  Option 1: Microsoft Build of OpenJDK
  https://learn.microsoft.com/de-de/java/openjdk/download

  Option 2: Eclipse Adoptium Temurin
  https://adoptium.net/de/temurin/releases?version=25&os=windows&package=jre

3. Installation
---------------
Installationsverzeichnis: %LOCALAPPDATA%\efa
- Die Installation erfolgt pro Benutzer. Es werden keine Administratorrechte benötigt.
- Eine bestehende efa-Installation mit dem msi-Paket wird automatisch aktualisiert/ersetzt.
  Daten und Konfiguration bleiben erhalten.
  Ältere Installationen werden nicht aktualisiert. Siehe Kapitel 5 und 6.
- Da das Verzeichnis für den angemeldeten Benutzer beschreibbar ist, kann das integrierte
  Online-Update von efa2 ohne erhöhte Rechte ausgeführt werden.
- Folge: Andere Windows-Benutzer auf demselben Rechner haben keinen Zugriff auf diese Installation.

Ablauf:
- Starten Sie die Installation durch Doppelklick auf die MSI-Datei.
- Nach der Installation wird keine Abschlussmeldung angezeigt.
- Starten Sie efa über das Startmenü: "efa Base" oder "efa Bootshaus".

4. Optionen des Installationspakets
-----------------------------------
REMOVE=DesktopShortcuts
  Es werden keine Desktop-Verknüpfungen angelegt. 
  Die Startmenüeinträge werden unabhängig davon weiterhin angelegt.
  Aufruf zum Deaktivieren der Desktop-Verknüpfungen:
      msiexec /i efa2.msi REMOVE=DesktopShortcuts

5. Update bestehender efa-Version (ab 2.5.4)
-------------------------------------
- Dieses Installationspaket kann eine bestehende efa-Version ab 2.5.4 aktualisieren.
- Dabei wird die neue Version über die alte Version installiert. 
  Ein Zurücksetzen auf die alte Version ist danach nicht mehr möglich.
- Das Datenverzeichnis der bisherigen Version wird automatisch übernommen. 
  Daten und Konfiguration bleiben erhalten.

6. Updaten bestehender efa-Version (vor 2.5.4)
-------------------------------------
- Dieses Installationspaket kann eine bestehende efa-Version vor 2.5.4 NICHT aktualisieren.
- Die neue Version wird parallel zur alten auf der Festplatte installiert.
  Typische Verzeichnisse der alten Version:
  - C:\Program Files\efa2 (systemweite Installation)
  - %LOCALAPPDATA%\efa2 (benutzerbezogene Installation)
  Auch im Startmenü gibt es dann doppelte Einträge, z. B. "efa Base" und "efa Bootshaus".
- Beim ersten Start der neuen Version können Sie auf das Datenverzeichnis der bisherigen
  Version verweisen. Daten und Konfiguration werden dann übernommen.
  Beide Versionen können danach auf dasselbe Datenverzeichnis zugreifen.
- Hinweis: die beiden Programmversionen nicht ZEITGLEICH laufen lassen, da beide dieselben
  Daten schreiben und dies zu inkonsistenten Daten führen kann.
- Die alte Version lässt sich nicht ohne Weiteres deinstallieren, weil das Deinstallationsprogramm
  nicht mit installiert wurde. Hinweise zum Entfernen von der Festplatte finden Sie im
  efa-Forum: http://forum.nmichael.de

7. Typische Stolperfallen
-------------------------
- Doppelte Startmenüeinträge und Verzeichnisse nach dem Umstieg auf die neue Version
  sind kein Fehler, sondern Folge der parallelen Installation.
- Gleichzeitiger Betrieb von alter und neuer Version auf demselben Datenverzeichnis
  kann zu inkonsistenten Daten führen.
- Java 17 wird bald nicht mehr unterstützt. Bei Neuinstallationen eine aktuelle Java-Version wählen.

8. Links und Dokumentation
--------------------------
- Homepage:                      http://efa.nmichael.de
- Support Forum:                 http://forum.nmichael.de
- DokuWiki:                      http://efa.nmichael.de/dokuwiki
- GitHub (Source und Downloads): https://github.com/nicmichael/efa/releases
- Änderungen (Changelog):        Unterverzeichnis "changelog": 
								 changelog_de.html (Deutsch) und changelog_en.html (Englisch)
