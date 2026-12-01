# Tunisia Water Reserves Analytics

**Daily dam reserves across Tunisia, from official open data to a Power BI model** — a data analytics project that pulls reservoir levels for 36 dams from the Tunisian government's open-data portal, enriches them with per-dam weather, repairs a broken join between the two source tables, and documents every data-quality finding along the way.

---

## 📌 Overview

Tunisia's dams are a critical and volatile resource, but the official daily dataset ships in a rough state: swapped column headers, a primary key that doesn't match between tables, and a dam with coordinates in Ukraine. This project covers the full workflow:

1. **Acquisition (Python)** — pull two source tables through the CKAN `datastore_search` API, plus per-dam weather from Open-Meteo and governorate boundaries from official GeoJSON.
2. **Profiling & quality checks (Python)** — column-level profiles, join-integrity tests, calendar gap analysis, value-range and identity checks. 20 distinct findings, each with the detection method and the fix applied.
3. **Preparation** — a coordinate-based crosswalk repairs the broken ID join, a point-in-polygon join derives the governorate that the source doesn't carry, and Power Query steps shape everything into a star schema.
4. **Modelling & reporting (Power BI)** — fact and dimension tables, a marked date table, and measures covering fill rate, prior-year comparison, benchmark variance and time intelligence.

**Dataset:** 3,132 rows of daily dam readings (36 dams × 87 days, 2025-07-15 → 2025-10-12), 4,032 rows of per-dam daily weather, and a 48-row yearly stock table covering 2020–2025 for 8 dams.

---

## 📂 Repository Structure

```
Tunisia-Water-Reserves/
├── data/
│   ├── raw/                          # files exactly as pulled from sources
│   │   ├── daily_barrage.csv         #   3,132 × 23  dam × day fact
│   │   ├── metadonnees_barrages.csv  #      36 × 12  dam dimension
│   │   ├── weather_openmeteo.csv     #   4,032 × 12  dam × day weather
│   │   ├── grands_bizerte.xlsx       #   9 dams × 6 years yearly stock
│   │   └── governorates.geojson      #   24 governorate polygons
│   └── processed/                    # files derived by the pipeline
│       ├── crosswalk_dams.csv        #   36 × 14  ID repair table
│       ├── dim_dam.csv               #   36 × 13  prepared dimension
│       └── bizerte_stock_annuel.csv  #    48 × 6  cleaned yearly fact
├── scripts/                          # reproducible Python pipeline
│   ├── _paths.py                     #   shared folder locations
│   ├── pull.py                       #   fetch source tables via CKAN API
│   ├── profile.py                    #   column/grain profiling
│   ├── quality.py                    #   6 suites of data-quality checks
│   ├── crosswalk.py                  #   coordinate crosswalk + weather pull
│   ├── bizerte.py                    #   XLSX → cleaned CSV
│   ├── governorate.py                #   point-in-polygon governorate join
│   ├── validate_gov.py               #   OSM validation of that join
│   └── final_numbers.py              #   regenerates every cited figure
├── docs/
│   ├── data-preparation.md           # full data & quality report
│   ├── data-preparation.docx         #   same, as a document
│   ├── profile.txt                   #   column profile output
│   ├── quality.txt                   #   quality-check output
│   └── crosswalk.txt                 #   crosswalk build output
├── dashboard/
│   └── tunisia-dam-storage.pbix      # Power BI model + dashboards
├── report/
│   └── tunisia-water-reserves-report.pdf
└── presentation/
    └── tunisia-water-reserves-presentation.pdf
```

---

## ⚙️ Pipeline (`scripts/`)

Run from the `scripts/` directory. Every script resolves paths relative to its own location, so the repository can be cloned anywhere with no path editing.

| Script | What it does |
|------|--------------|
| **`pull.py`** | Pulls both source tables through the CKAN `datastore_search` API in 1,000-row pages |
| **`profile.py`** | Column-by-column profile: types, empties, distinct counts, numeric parseability, value ranges, YoY field coverage |
| **`quality.py`** | Six check suites — geocoordinate bounds, calendar gaps, join integrity, stock identity, header semantics |
| **`crosswalk.py`** | Builds the coordinate crosswalk that repairs the ID join; fetches Open-Meteo weather in batches of 6 |
| **`bizerte.py`** | Parses the Bizerte XLSX (inline ZIP/XML reader, no pandas dependency) into a clean yearly CSV |
| **`governorate.py`** | Point-in-polygon join against official boundaries → governorate per dam |
| **`validate_gov.py`** | Re-validates every assignment against OpenStreetMap Nominatim |
| **`final_numbers.py`** | Regenerates every statistic cited in the documentation |

---

## 🔎 Key data-quality findings

The full table — *problem found · how detected · step applied* — is in [`docs/data-preparation.md`](docs/data-preparation.md). The headline issues:

| Finding | Evidence |
|---|---|
| **Column headers are swapped** | `Nom_Fr` holds Arabic in 3,132/3,132 rows; `Nom_Ar` holds Latin in 3,132/3,132 rows |
| **Primary-key join is broken** | Daily IDs `{37,38}` absent from master, master IDs `{5,25}` absent from daily — an ID join would mis-pair **22 of 36** dams |
| **Coordinate join is exact** | `(Latitude, Longitude)` matches **36/36** — used instead of the ID |
| **Name join matches 0/36** | Master stores lowercase Latin, daily stores Arabic |
| **One dam is in Ukraine** | `sarrat` at lat 49.9167 / lon 26.5833, affecting all 87 of its rows |
| **3 missing dates** | 2025-08-16, 2025-09-15, 2025-09-16 in a 90-day span — left unfilled rather than fabricated |
| **Two columns transposed across tables** | `Cote` ↔ `Cap_tot_init` swap between the daily and master files; both moved out of the fact |
| **Stock identity violated in 12.9% of rows** | `stock(t) ≠ stock(t−1) + inflow − outflow` in 399/3,096 rows — reported stock kept as authoritative |
| **No administrative field exists** | Governorate derived by point-in-polygon, then validated against OSM (34/36 agree, 1 corrected) |

**Clean checks:** 0 negatives, 0 fill rates above 100%, 0 unparseable numerics, 0 empty cells, 0 duplicate keys.

---

## 🧮 Data model & measures

Star schema with a marked date table:

```
DimDate (112 rows) ──┐
                     ├── FactDamDaily (3,132 rows, weather merged in)
DimDam (36 rows) ────┤
                     └── FactDamYearly (48 rows, 2020–2025)
```

DAX measures include:

- **Total Stock** and **Fill Rate %** (`SUM(Stock) / SUM(Capacity)`)
- **Stock vs Last Year %** and **Stock vs Period Avg** — benchmark comparisons driven by source columns (`stock_annee_prec`, `moy_periode`) rather than DAX, since the daily window has no 2024 rows
- **7-Day Avg Stock**, **Previous Day Stock**, **Day-over-Day Change %** — time intelligence inside the available window
- **Days Below Threshold** — count of dams under a critical fill rate
- **Rain 7-Day mm** — for relating reserves to rainfall

Two capacity figures exist and disagree on 12 of 36 dams; the daily `Capacity_Mm3` is used because it is already in the fact table and is the only one consistent with `stock` (0 rows above 100% fill).

---

## 📈 Reports

| File | Contents |
|---|---|
| `report/tunisia-water-reserves-report.pdf` | Written analysis: findings, charts, recommendations |
| `presentation/tunisia-water-reserves-presentation.pdf` | Slide deck walkthrough |
| `dashboard/tunisia-dam-storage.pbix` | Power BI model and dashboards |

---

## 🗄️ Data sources

| Source | Used for | Licence |
|---|---|---|
| [data.gov.tn](https://data.gov.tn) — *Situation journalière des barrages*, Direction Générale des Barrages et des Grands Travaux Hydrauliques | Daily dam readings, dam metadata | Licence Nationale de Données Publiques Ouvertes |
| [Open-Meteo](https://open-meteo.com/) Historical Weather API (ERA5) | Per-dam daily weather | Free non-commercial / open data |
| data.gov.tn — governorate boundaries (`tncirconscriptions`) | Deriving governorate per dam | Open data |

All figures are public infrastructure measurements. No personal or confidential data is present in this repository.

> **Retrieval note:** the direct CSV download links on `catalog.agridata.tn` return HTTP 403. The same resources are served through the CKAN `datastore_search` API on `catalog.data.gov.tn` — use `pull.py`, not the download links.

---

## 🚀 Getting Started

```bash
git clone https://github.com/tassneem-ch/tunisia-water-reserves.git
cd tunisia-water-reserves/scripts

python pull.py            # fetch source tables (requires internet)
python profile.py         # → ../docs/profile.txt
python quality.py         # → ../docs/quality.txt
python crosswalk.py       # → crosswalk_dams.csv + weather (requires internet)
python bizerte.py         # → bizerte_stock_annuel.csv
python governorate.py     # → dim_dam.csv
python final_numbers.py   # prints every figure cited in the docs
```

Requires Python 3.8+ with `python-docx` only if regenerating the DOCX report. All other scripts use the standard library alone.

---

## 📄 License

MIT
