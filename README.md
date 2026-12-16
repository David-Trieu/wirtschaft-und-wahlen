# Wirtschaft und Wahlen

**Hängen Börsenkurse, Arbeitslosigkeit und Inflation mit den Umfragewerten der Parteien zusammen?**

Eine Python-Datenpipeline lädt Bundestagsumfragen, DAX, MSCI World und Konjunkturdaten aus offenen Quellen, baut daraus ein Sternschema in DuckDB und wertet es aus: Korrelationen, zeitversetzte Effekte, Umfragen nach Marktlage und ein kleines Vorhersagemodell. Das Ergebnis ist ein interaktives Dashboard, das sich jede Woche selbst aktualisiert.

**[Zum Live-Dashboard](https://david-trieu.github.io/wirtschaft-und-wahlen/)**

![Dashboard](assets/dashboard.png)

## Hintergrund

Das Projekt ist im Sommersemester 2025 als Einzelarbeit im Fach Data Warehouse an der OTH Regensburg entstanden (Note 1,0). Damals mit Power BI, DAX-Measures und Daten bis Mai 2025. Diese Version baut die Idee neu und offen nach:

| | Studienprojekt | Diese Version |
|---|---|---|
| Werkzeuge | Exasol, SQL, Power BI | Python, DuckDB, pandas, scikit-learn, Chart.js |
| Daten | einmaliger Import | wöchentliches Update über GitHub Actions |
| Konjunktur | Börsenindizes | zusätzlich Arbeitslosenquote und Inflation (Eurostat) |
| Analyse | Korrelation der Niveaus, Marktlage | zusätzlich Veränderungen, Zeitversatz und Vorhersagemodell |
| Zugang | lokale .pbix-Datei | öffentliches Dashboard im Browser |

## Architektur

```mermaid
flowchart LR
    A[dawum.de API<br>Umfragen] --> E
    B[Yahoo Finance<br>DAX, MSCI World] --> E
    C[Eurostat API<br>Arbeitslosigkeit, Inflation] --> E
    E[fetch.py<br>Extract] --> T[build.py<br>Transform + Load]
    T --> D[(DuckDB<br>Sternschema)]
    D --> N[analyze.py<br>SQL + Analyse + Modell]
    N --> J[data.json]
    J --> W[Dashboard<br>GitHub Pages]
```

**Sternschema** (`data/dwh.duckdb`)

- Faktentabellen: `fact_umfrage` (ein Umfragewert je Partei), `fact_index` (Tagesschlusskurse), `fact_konjunktur` (Monatswerte)
- Dimensionen: `dim_datum`, `dim_partei`, `dim_parlament`, `dim_institut`

Die Monatsaggregation in `analyze.py` ist reines SQL mit `PIVOT` direkt auf dem Sternschema.

## Ergebnisse (Stand Dezember 2026)

- **Niveau:** Über die Jahre laufen AfD-Umfragen und DAX stark gemeinsam nach oben (r ≈ 0,88), BSW und FDP stark gegenläufig. Das sind aber vor allem gemeinsame Langzeittrends.
- **Veränderung:** Vergleicht man die monatlichen Veränderungen, verschwinden die Zusammenhänge fast vollständig. Kurzfristig bewegen sich Börse und Umfragen weitgehend unabhängig.
- **Marktlage:** In Monaten mit fallendem DAX gewinnt die Union im Schnitt leicht, SPD und FDP verlieren.
- **Vorhersage:** Ein Ridge-Modell mit Wirtschaftsdaten schlägt die naive Annahme „nichts ändert sich“ nur bei einer von sieben Parteien. Wirtschaftsdaten allein erklären Wahlumfragen also kaum. Auch das ist ein Ergebnis.

Korrelation bedeutet keinen ursächlichen Zusammenhang.

![Vorhersagemodell](assets/modell.png)

## Selbst ausführen

```bash
pip install -r requirements.txt
python pipeline/fetch.py     # Rohdaten laden
python pipeline/build.py     # Sternschema in DuckDB bauen
python pipeline/analyze.py   # Analyse, schreibt docs/data.json
python -m http.server -d docs 8000   # Dashboard unter http://localhost:8000
```

Die Datenbank lässt sich danach direkt abfragen, zum Beispiel mit `duckdb data/dwh.duckdb`.

## Datenquellen

- Umfragen: [dawum.de](https://dawum.de), Lizenz ODC-ODbL
- Börsenkurse: DAX (`^GDAXI`) und MSCI World (`^990100-USD-STRD`) über Yahoo Finance
- Arbeitslosenquote (`une_rt_m`) und Inflation nach HVPI (`prc_hicp_manr`) für Deutschland: [Eurostat](https://ec.europa.eu/eurostat)

## Autor

David Trieu, [david-trieu.github.io](https://david-trieu.github.io)
