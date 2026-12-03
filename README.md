# Skitouren-Planer (Web-App)

Skitouren-Vorschläge für die ganze Schweiz (rund 1500 Touren aus der SAC-Skitourenkarte) nach Lawinenlage (SLF),
Schnee (SLF-Schneekarte), Bergwetter mit Kammwind, Schwierigkeit (SAC) und Anfahrt (Fahrzeit ab gewähltem Ort oder
GPS-Standort, wintergesperrte Pässe umfahren, Autoverlad berücksichtigt). Als App installierbar (PWA): im Browser öffnen
und „Zum Startbildschirm hinzufügen“ bzw. „App installieren“ wählen.

Pro Tour: Höhenprofil nach Hangneigung, steilste Stelle aus SAC-Grad und swisstopo-Hangneigungskarte, 3D-Geländeansicht
(Landeskarte Winter/Sommer, Luftbild, Hangneigung ab 30°, SAC-Skirouten, Wildruhezonen), Hinweis auf Wildruhezonen und
Wildschutzgebiete entlang der Route, Bewertung der nächsten Tage im Vergleich, Tageslicht mit spätester Startzeit,
Direktlink zu Skitourenguru, GPX-Download der Route und Link zum Teilen.
Die Suche findet jede Tour (Gipfel, Ausgangsort, Region) mit ihrer aktuellen Bewertung, auch ausserhalb der eigenen
Filter. Touren lassen sich als Favoriten markieren; die
letzten Eingaben (Standort, Tag, Niveau, Filter, Gewichtung) bleiben nur auf dem eigenen Gerät gespeichert.

Dieses Repo enthält nur die fertige Web-App und das Datenskript. Die GitHub Action aktualisiert die Daten
zweimal täglich nach den SLF-Bulletins und veröffentlicht die Seite über GitHub Pages.

Quellen: SAC-Skitourenkarte (swisstopo), SLF (Lawinenbulletin, Schneekarten, Messnetz), MeteoSchweiz (Open Data),
Open-Meteo, DAV-Bergwetter (GeoSphere Austria), swisstopo (Landeskarte, SWISSIMAGE, Hangneigung ab 30°, Höhenprofil),
BAFU/Kantone (Wildruhezonen, Wildschutzgebiete), Mapzen/AWS Terrain Tiles, MapLibre, OpenStreetMap/OSRM.
Schriften Archivo und Inter (SIL Open Font License) lokal. Skitourenguru ist verlinkt. Ersetzt keine eigene Beurteilung.
