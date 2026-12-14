# Skitouren-Planer (Web-App)

Skitouren-Vorschläge für die ganze Schweiz (rund 2690 Touren aus der SAC-Skitourenkarte) nach Lawinenlage (SLF),
Schnee (SLF-Schneekarte), Bergwetter mit Kammwind, Schwierigkeit (SAC) und Anfahrt (Fahrzeit ab gewähltem Ort oder
GPS-Standort, wintergesperrte Pässe umfahren, Autoverlad berücksichtigt). Als App installierbar (PWA): im Browser öffnen
und „Zum Startbildschirm hinzufügen“ bzw. „App installieren“ wählen.

Wochenvorschau: heute und die nächsten 6 Tage. Ab dem 4. Tag als Vorschau markiert (≈ Punkte), mit der Chance auf
Tourenwetter (trocken und Kammwind unter 40 km/h, aus den Unsicherheitsangaben der MeteoSchweiz-Lokalprognose) und der
Bandbreite der Bewertung. Lawinen-Ausblick für Tage nach dem Bulletin: Neuschnee und Wind bis dahin werden mit der
Faustregel „kritische Neuschneemenge“ (Sturm 10–20 cm, mässiger Wind 20–30 cm, wenig Wind 30–50 cm in 3 Tagen),
Regen auf Schnee und der Tendenz im Bulletin vorsichtig eingerechnet; ändert sich die Lage deutlich, steht ! bei der
Wertung. Eine Schätzung, kein Bulletin. Erwarteter Neuschnee zählt beim Schnee zur Hälfte.
Interaktive Übersichtskarte (Warnregionen nach Gefahrenstufe, alle passenden Touren, Top 10 mit Rang; zuschaltbar
Skirouten, Hang ab 30° und Wildruhezonen; die gewählte Tour als Linie). Hinweis „Pulver wahrscheinlich“ bei mindestens
15 cm Neuschnee, wenig Wind und Nullgradgrenze unter dem Gipfel.

Pro Tour: Höhenprofil nach Hangneigung, steilste Stelle aus SAC-Grad und swisstopo-Hangneigungskarte (höchstens +5°,
bei mindestens 50 m am Stück voll; Strassen zählen nicht), 3D-Geländeansicht
(Landeskarte Winter/Sommer, Luftbild, Hangneigung ab 30°, SAC-Skirouten, Wildruhezonen), Hinweis auf Wildruhezonen und
Wildschutzgebiete entlang der Route, Lawinen-Rosette (Expositionen und Höhen der Lawinenprobleme gegenüber der Tour),
Bewertung der nächsten Tage im Vergleich, Tageslicht mit spätester Startzeit, ÖV-Anreise (nächster Halt, SBB-Fahrplan,
erste Verbindung am Morgen), Abfahrtsvarianten aus den SAC-Daten, Bahn-Varianten, Direktlink zu Skitourenguru, Websuche nach
aktuellen Berichten (gipfelbuch.ch, hikr.org), GPX-Download der Route
und Link zum Teilen.
Die Suche findet jede Tour (Gipfel, Ausgangsort, Region) mit ihrer aktuellen Bewertung, auch ausserhalb der eigenen
Filter. Touren lassen sich als Favoriten markieren und im Tourenbuch als gemacht eintragen (Datum, Notiz, Export als
CSV). Tourenbuch und letzte Eingaben (Standort, Tag, Niveau, Filter, Gewichtung) bleiben nur auf dem eigenen Gerät gespeichert.
„Sichern“ (unter Favoriten oder Gemacht) teilt einen Link mit Favoriten und Tourenbuch, z. B. in die Notizen-App; die Daten
stehen nur im `#`-Teil des Links und gehen an keinen Server. Link öffnen oder unter „Wiederherstellen“ einfügen holt sie zurück.

Dieses Repo enthält nur die fertige Web-App und das Datenskript. Die GitHub Action holt die Daten sechsmal täglich
(nach den SLF-Bulletins und den Wetter-Updates, ausgelöst von aussen; GitHub-Zeitpläne als Reserve) und veröffentlicht
sie mit der Seite über GitHub Pages. Fällt eine Quelle aus, bleibt ihr letzter Stand erhalten. Die App selbst lädt
Bulletin, Wetter und Schneekarte zusätzlich live und frischt sie auf, sobald man sie wieder öffnet.

Quellen: SAC-Skitourenkarte (swisstopo), SAC-Tourenportal (öffentliche Gipfelseiten), SLF (Lawinenbulletin, Schneekarten, Messnetz), MeteoSchweiz (Open Data),
Open-Meteo, DAV-Bergwetter (GeoSphere Austria), swisstopo (Landeskarte, SWISSIMAGE, Hangneigung ab 30°, Höhenprofil),
BAFU/Kantone (Wildruhezonen, Wildschutzgebiete), BAV (ÖV-Haltestellen), transport.opendata.ch, Mapzen/AWS Terrain Tiles, MapLibre, OpenStreetMap/OSRM.
Schriften Archivo und Inter (SIL Open Font License) lokal. Skitourenguru ist verlinkt. Ersetzt keine eigene Beurteilung.
