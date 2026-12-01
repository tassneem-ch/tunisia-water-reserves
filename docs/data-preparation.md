# Data Preparation & Quality Report

**Tunisia Daily Dam Reserves** — how the raw open-data extracts were pulled, profiled, cleaned, and shaped into a star-schema model ready for Power BI.

**Snapshot:** source data modified 2025-10-13 · latest observation 2025-10-12
**Status:** acquisition complete · profiling complete · quality checks complete · model inputs prepared

---

## 1. Data sources

### 1.1 Primary source — official Tunisian open data

| Field | Value |
|---|---|
| Dataset | **Situation journalière des barrages** (`barrages`) |
| Publisher | Direction Générale des Barrages et des Grands Travaux Hydrauliques (DGBGTH) |
| Portal | data.gov.tn — Tunisia National Open Data Portal |
| Licence | Licence Nationale de Données Publiques Ouvertes |
| Dataset created / modified | 2025-02-24 / 2025-10-13 |
| Unit of measure | millions de m³ (Mm³) unless stated otherwise |
| API used | `https://catalog.data.gov.tn/api/3/action/datastore_search?resource_id=…` |

Two tables are drawn from this dataset:

| Table | Resource ID | Grain |
|---|---|---|
| `daily_barrage.csv` | `34a59c57-c0b8-495e-b8a9-9bed28f19bed` | one row per **dam per day** (fact) |
| `metadonnees_barrages.csv` | `185e884e-cba0-4193-a9b8-739474dd2e31` | one row per **dam** (dimension) |

> **Retrieval note.** The direct CSV download links on `catalog.agridata.tn` return **HTTP 403** (a CKAN block page) to
> both `curl` and `Invoke-WebRequest`, with or without browser headers and session cookies. The same resources are
> served normally through the **CKAN `datastore_search` API on `catalog.data.gov.tn`**, which is how both files were
> obtained. Anyone re-pulling the data must use the API, not the download links.

### 1.2 Weather enrichment — Open-Meteo

| Field | Value |
|---|---|
| Dataset | Open-Meteo Historical Weather API (ERA5 reanalysis) |
| Endpoint | `https://archive-api.open-meteo.com/v1/archive` |
| Fields | precipitation, rainfall, snowfall, precipitation hours, temperature max/min/mean, shortwave radiation, wind speed max, gust max |
| Grain | one row per **dam per day**, at that dam's own coordinates |
| Coverage | 2025-07-01 → 2025-10-20 (112 days) × 36 dams = 4,032 rows, **zero nulls** |

Requests are batched **6 coordinates per call**; a single 36-coordinate request returns HTTP 400.

> **Rejected field:** `et0_reference_evapotranspiration` (reference evapotranspiration) is **not available** on the
> archive endpoint — it returns HTTP 400 `Cannot initialize ForecastVariableDaily from invalid String value`. Shortwave
> radiation and precipitation hours were used instead.

### 1.3 Second fact table — Bizerte yearly dam stock

| Field | Value |
|---|---|
| Dataset | *Grands Barrages et Barrages Collinaires — Gouvernorat de Bizerte* |
| File | `data/raw/grands_bizerte.xlsx` (XLSX, 9 dams × 6 years) |
| Grain | one row per **dam per year** |
| Columns | Année · Nom du barrage · Délégation · Capacité de stockage (Mm³) · Quantité stockée (Mm³) |

This supplies **multi-year trend depth** the 87-day daily table cannot. 8 of the 9 dams match the 36-dam set after
Arabic name normalisation (`دويميس` is a collinear dam and is excluded).

### 1.4 Governorate boundaries

`gouvernorats`-equivalent GeoJSON from `catalog.data.gov.tn` (`tncirconscriptions.geojson`): 27 features covering
Tunisia's **24 governorates** (Tunis, Nabeul and Sfax each appear as two circonscriptions and are merged back).
Used for a point-in-polygon join to give every dam a governorate — the source tables contain **no** administrative
field at all.

### 1.5 Data sensitivity

All figures are public infrastructure measurements published under an open-data licence. **No personal, confidential
or person-identifying data** is present in any file. ✔

---

## 2. Data inventory

| # | File | Rows × Cols | Grain | Role in model |
|---|---|---|---|---|
| 1 | `data/raw/daily_barrage.csv` | **3,132 × 23** | dam × day (36 dams × 87 days) | **FactDamDaily** |
| 2 | `data/raw/metadonnees_barrages.csv` | **36 × 12** | dam | source for DimDam |
| 3 | `data/processed/crosswalk_dams.csv` | **36 × 14** | dam | the ID repair table (§3.4) |
| 4 | `data/raw/weather_openmeteo.csv` | **4,032 × 12** | dam × day | merged into FactDamDaily |
| 5 | `data/processed/bizerte_stock_annuel.csv` | **48 × 6** | dam × year | **FactDamYearly** |
| 6 | `data/processed/dim_dam.csv` | **36 × 13** | dam | **DimDam** (ready to load) |
| 7 | `data/raw/governorates.geojson` | 27 features / 24 gov. | governorate polygon | used to build DimDam |

**FactDamDaily coverage**

- Date range **2025-07-15 → 2025-10-12**; 87 distinct days across a 90-day span → **3 missing dates**
- 36 distinct dams, every dam present on every one of the 87 days
- **0 duplicate `(Date, DamID)` keys**
- Weather merge: **0 fact keys without weather**; 900 weather rows fall outside the fact window (kept, harmless)

**FactDamYearly coverage**

- Years 2020–2025, 8 dams, 48 rows
- **Stock is null for all of 2025** (8 rows) and for 2 rows in 2020 → usable trend is **2020–2024**
- 6 of 8 dams have a complete 5-year series; `tine` and `harka` start in 2021
- Capacity present on all 48 rows

---

## 3. Data quality findings

Every row below was found by a script in `scripts/` and is reproducible by re-running it.

### 3.1 Summary table — *Problem found | How detected | Step applied*

| # | Problem found | How detected | Step applied |
|---|---|---|---|
| 1 | **Headers are swapped.** `Nom_Fr` holds Arabic in **3,132/3,132** rows; `Nom_Ar` holds Latin in **3,132/3,132** rows | Regex scan for Arabic block `U+0600–U+06FF` vs Latin letters in each column (`quality.py`) | Renamed in Power Query to what the column *actually contains*: `Nom_Fr`→`DamNameAr`, `Nom_Ar`→`DamNameLatin` |
| 2 | **`Nom_Ar` in the master table is mojibake** — values are literally `?????????`; **0/36** rows contain real Arabic | Same script scan on the master table | Dropped `master.Nom_Ar`; the Arabic name is taken from the daily table instead |
| 3 | **Primary-key join is broken.** Daily IDs `{37, 38}` do not exist in master; master IDs `{5, 25}` do not exist in daily | Set difference of the two ID columns (`profile.py`) | ID join abandoned; replaced by coordinate crosswalk (§3.4) |
| 4 | **ID join would silently mis-pair metadata for 22 of 36 dams** (e.g. daily `6` = JOUMINE, master `6` = bouheurtma) | Coordinate crosswalk compared against ID pairing (`crosswalk.py`) | Join on `(Latitude, Longitude)` instead — matches **36/36** |
| 5 | **Name join matches 0/36** — master names are lowercase Latin (`mellegue`), daily names are Arabic (`سدّ الملاّق`) | Set intersection on normalised names | Name join not used |
| 6 | **3 missing dates** in a 90-day span: 2025-08-16, 2025-09-15, 2025-09-16 | Calendar gap analysis (`quality.py`) | **Not filled** — filling would fabricate data. DimDate spans the full window so the gaps stay visible |
| 7 | **1 dam outside Tunisia.** `sarrat` at lat **49.9167**, lon **26.5833** (Ukraine), affecting all **87** of its rows | Bounding-box check (lat 30–37.6, lon 7.4–11.7) | Flagged `Coord_in_Tunisia = N`; excluded from the governorate join and from any map visual |
| 8 | **Stock identity violated:** `stock(t) ≠ stock(t−1) + apports − lachers` in **399 / 3,096** rows (**12.9%**); worst gap **4.99 Mm³** (2025-10-04, سدّ الملاّق) | Per-dam rolling recomputation (`quality.py`) | Reported `stock` treated as **authoritative**; never recomputed. Documented so it is not silently "fixed" |
| 9 | **`Cote` and `Cap_tot_init` are transposed between the two source tables.** `daily.Cote ≈ master.Cap_tot_init` for **33/36**; `daily.Cap_tot_init ≈ master.Cote` for **34/36**; same-semantic match is **0/36** | Pairwise value comparison across the crosswalk (`final_numbers.py`) | **Both fields removed from the fact table.** They are dam attributes; taken from DimDam (master), where the semantics are correct |
| 10 | **Capacity disagrees between tables for 12 of 36 dams** (−24.9% … +29.5% vs master) | Crosswalk comparison at 1% tolerance | Use the **daily** `Cap_tot_act` (§5.3). It is already in the fact table and is consistent with `stock` |
| 11 | **`Cap_tot_act` changes mid-series for 2 dams** — `lakhmess` (7.22→5.65) and `bezirk` (5.01→4.94), both exactly on **2025-09-01** | Per-dam distinct-value check (`quality.py`) | Kept as-is; fill rate stays sane (9.2–29.6% and 30.8–46.9%, never >100%). Flagged so the KPI does not show a spurious jump |
| 12 | **`Bassin_versant` is not a watershed name** — it is a numeric catchment area, 36–10,300 km², 36 distinct values | Value inspection (`profile.py`) | Renamed `Catchment_km2`; used for bubble sizing, **not** as a grouping name |
| 13 | **`fonctionnel` has zero variance** — value `1` for all 3,132 rows | Distinct count = 1 | Dropped from analysis (no information) |
| 14 | **`Cote` is not unique in master** — value `136` shared by `melah` and `tine` | Frequency count | `Cote` never used as a key |
| 15 | **Date arrives as an ISO datetime string** (`2025-10-12T00:00:00`) | Sample inspection | Converted to `type date` in Power Query |
| 16 | **`_id` is a row counter**, 3,132 distinct values, no business meaning | Distinct-count check | Dropped |
| 17 | **Bizerte yearly table has no 2025 stock** (8/8 null) and 2020 is partial (2/8 null) | Null count by year (`bizerte.py`) | Usable trend limited to **2020–2024**; 2025 rows retained but blank |
| 18 | **Bizerte capacities differ from master by −14.5% … +5.9%** on 6 of 8 dams | Cross-source capacity comparison | Bizerte capacity used **only** inside its own table; fill rate everywhere else uses daily `Cap_tot_act` |
| 19 | **No administrative field exists** in either source table | Column inventory | Governorate derived by point-in-polygon against official boundaries (§3.5) |
| 20 | **Weather carries redundant/constant fields** — `snowfall_sum` is 0 in **4,032/4,032** rows; `rain_sum` equals `precipitation_sum` in **4,032/4,032** rows | Value comparison (`final_numbers.py`) | `snowfall_sum` and `rain_sum` dropped; `precipitation_sum` kept as `Rain_mm` |

### 3.2 What is *not* wrong (checked and clean)

Stated explicitly so these checks are not repeated unnecessarily:

- **0** negative values in `stock`, `apports`, `lachers`, `Cap_tot_act`, `Cap_tot_init`
- **0** fill rates above 100% (max observed 98.3%)
- **0** unparseable numerics — all 19 numeric columns convert cleanly
- **0** empty cells in either source table
- **0** duplicate `(Date, DamID)` keys; **0** duplicate dam names
- Every one of the 36 dams has a row for every one of the 87 days
- Weather join: **0** missing keys, **0** nulls

### 3.3 The header swap — worked example

```
Source column   What the header says   What the column actually holds   Rows
-------------   --------------------   ------------------------------   -----
Nom_Fr          French                 Arabic  (سدّ الملاّق)            3132/3132
Nom_Ar          Arabic                 Latin   (Barrage MELLEGUE)       3132/3132
```

Likewise `Cote` / `Cap_tot_init` are swapped *between* the two files:

| | `daily.Cote` | `master.Cote` | `daily.Cap_tot_init` | `master.Cap_tot_init` |
|---|---|---|---|---|
| observed range | 4.0 – 814.0 (Mm³-like) | 18.04 – 849.0 (metres-like) | 18.04 – 849.0 (metres-like) | 0 – 814.0 (Mm³-like) |
| matches which | master.Cap_tot_init | — | master.Cote | — |

### 3.4 The ID repair — why the crosswalk exists

```
daily.id_barrage  1  6  7  8 ... 24  37 38
                   │  │  │  │     │   │  │
master.id          6  7  8  9 ... 25   5  1        ← 22 of 36 pairs point at a DIFFERENT dam
                   └── coordinate join matches 36/36 ──┘
```

`data/processed/crosswalk_dams.csv` is the repair table: `id_barrage_daily` ↔ `id_master`, both names, coordinates,
capacities, `Annee_prod`, and an `in_tunisia_bbox` flag. **Join through it — never on the raw ID.**

### 3.5 Governorate assignment

The source has no governorate column, so each dam was located by point-in-polygon against official boundaries and
then **independently validated against OpenStreetMap Nominatim**:

| Result | Count |
|---|---|
| Polygon agrees with OSM | **34 / 36** |
| Spelling variant only (`mellegue`: polygon "Le Kef" = OSM "Al Kaf") | 1 → counts as agree |
| Genuine disagreement → **corrected** | 1 → `kasseb` |
| No valid coordinate (`sarrat`) | 1 → left blank |

`kasseb` fell on the Jendouba/Béja boundary and the polygon put it in Jendouba; OSM and Wikipedia both place
**Barrage Kasseb in the Béja governorate**, so it was corrected to Béja. The correction lives in `governorate.py`
so re-running the pipeline reproduces the same result.

**Governorates represented (11 of 24):** Bizerte 7 · Jendouba 6 · Nabeul 5 · Béja 3 · Kairouan 3 · Kassérine 3 ·
Siliana 3 · Zaghouan 2 · Ben Arous 1 · Le Kef 1 · Manubah 1 · *(unassigned: sarrat, bad coordinate)*
Total catchment area: **40,549 km²**.

---

## 4. Power Query preparation

Load order matters: build `DimDate` and `DimDam` first, then the two facts.

### 4.1 `FactDamDaily`

```powerquery
let
    // 1. Source - pulled from the CKAN datastore API (see §1.1)
    Source = Csv.Document(
        File.Contents("data\raw\daily_barrage.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),   // 65001 = UTF-8

    // 2. Promote first row to headers
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),

    // 3. Drop the technical row counter
    RemovedColumns = Table.RemoveColumns(PromotedHeaders, {"_id"}),

    // 4. FIX (finding #1): headers are swapped - rename to what they really hold
    //    FIX (finding #12): Bassin_versant is a catchment AREA, not a name
    RenamedColumns = Table.RenameColumns(RemovedColumns, {
        {"Nom_Fr",   "DamNameAr"},
        {"Nom_Ar",   "DamNameLatin"},
        {"Bassin_versant", "Catchment_km2"}
    }),

    // 5. FIX (finding #9): Cote and Cap_tot_init are transposed vs the master
    //    table, and both are dam attributes -> they live in DimDam, not here.
    //    Latitude/Longitude are also dam attributes; fonctionnel is constant (#13).
    RemovedColumns2 = Table.RemoveColumns(RenamedColumns, {
        "Cote", "Cap_tot_init", "Latitude", "Longitude", "fonctionnel"}),

    // 6. FIX (finding #15): Date arrives as an ISO datetime string
    ChangedType = Table.TransformColumnTypes(RemovedColumns2, {
        {"Date", type date}, {"id_barrage", Int64.Type},
        {"apports", type number}, {"lachers", type number}, {"stock", type number},
        {"cumul_mensuel_apports", type number}, {"cumul_annuel_apports", type number},
        {"cumul_mensuel_lachers", type number}, {"cumul_annuel_lachers", type number},
        {"moy_mois", type number}, {"cumul_annee_prec", type number},
        {"moy_periode", type number}, {"stock_annee_prec", type number},
        {"Cap_tot_act", type number}, {"Catchment_km2", type number}}),

    // 7. Rename to model-friendly names (these become the measure base columns)
    RenamedColumns2 = Table.RenameColumns(ChangedType, {
        {"id_barrage",          "DamID"},
        {"stock",               "Stock_Mm3"},
        {"apports",             "Inflow_Mm3"},
        {"lachers",             "Outflow_Mm3"},
        {"cumul_mensuel_apports",  "CumulMonthInflow_Mm3"},
        {"cumul_annuel_apports",   "CumulYearInflow_Mm3"},
        {"cumul_mensuel_lachers",  "CumulMonthOutflow_Mm3"},
        {"cumul_annuel_lachers",   "CumulYearOutflow_Mm3"},
        {"moy_mois",            "AvgMonth_Mm3"},
        {"moy_periode",         "AvgPeriod_Mm3"},
        {"cumul_annee_prec",    "CumulSamePeriodLastYear_Mm3"},
        {"stock_annee_prec",    "StockSameDateLastYear_Mm3"},
        {"Cap_tot_act",         "Capacity_Mm3"}}),

    // 8. FIX (finding #20): weather - drop the two redundant/constant fields
    WeatherRaw = Csv.Document(
        File.Contents("data\raw\weather_openmeteo.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    WeatherHdr = Table.PromoteHeaders(WeatherRaw, [PromoteAllScalars = true]),
    WeatherType = Table.TransformColumnTypes(WeatherHdr, {
        {"id_barrage", Int64.Type}, {"Date", type date},
        {"precipitation_sum", type number}, {"precip_hours", type number},
        {"temp_max", type number}, {"temp_min", type number},
        {"temp_mean", type number}, {"shortwave_rad", type number},
        {"wind_max", type number}, {"gust_max", type number}}),
    WeatherDrop = Table.RemoveColumns(WeatherType, {"rain_sum", "snowfall_sum"}),
    WeatherRen = Table.RenameColumns(WeatherDrop, {
        {"id_barrage", "DamID"}, {"precipitation_sum", "Rain_mm"},
        {"precip_hours", "RainHours"}, {"temp_max", "TempMax_C"},
        {"temp_min", "TempMin_C"}, {"temp_mean", "TempMean_C"},
        {"shortwave_rad", "Solar_MJ_m2"}, {"wind_max", "WindMax_kmh"},
        {"gust_max", "GustMax_kmh"}}),

    // 9. Weather sits at exactly the same grain (DamID x Date), so this merge
    //    cannot fan out. Verified: 0 fact keys without weather.
    Merged = Table.NestedJoin(RenamedColumns2, {"DamID", "Date"},
                              WeatherRen,     {"DamID", "Date"},
                              "W", JoinKind.LeftOuter),
    Expanded = Table.ExpandTableColumn(Merged, "W",
        {"Rain_mm","RainHours","TempMax_C","TempMin_C","TempMean_C",
         "Solar_MJ_m2","WindMax_kmh","GustMax_kmh"})
in
    Expanded
```

**Applied Steps:** Source → PromotedHeaders → RemovedColumns → RenamedColumns → RemovedColumns2 → ChangedType →
RenamedColumns2 → WeatherRaw → WeatherHdr → WeatherType → WeatherDrop → WeatherRen → Merged → Expanded

*Result: 3,132 rows × 25 columns.* (23 source columns − 6 dropped + 8 weather columns)

### 4.2 `DimDam`

`data/processed/dim_dam.csv` is already prepared (crosswalk + governorate join + validation). Load it directly:

```powerquery
let
    Source = Csv.Document(
        File.Contents("data\processed\dim_dam.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"id_barrage_daily", Int64.Type}, {"id_master", Int64.Type},
        {"Latitude", type number}, {"Longitude", type number},
        {"Catchment_km2", type number}, {"Cap_tot_act", type number},
        {"Cote_master", type number}, {"Cap_tot_init_master", type number},
        {"Annee_prod", Int64.Type}}),
    Renamed = Table.RenameColumns(ChangedType, {
        {"id_barrage_daily",     "DamID"},
        {"id_master",            "SourceMasterID"},
        {"Dam_Latin",            "DamName"},
        {"Dam_Arabic",           "DamNameAr"},
        {"Cote_master",          "Cote_m"},
        {"Cap_tot_init_master",  "CapacityInit_Mm3"},
        {"Annee_prod",           "YearCommissioned"}}),
    // Drop the crosswalk working columns not needed downstream
    Cleaned = Table.RemoveColumns(Renamed, {"SourceMasterID", "Coord_in_Tunisia"})
in
    Cleaned
```

**Applied Steps:** Source → PromotedHeaders → ChangedType → Renamed → Cleaned · *Result: 36 rows × 11 columns.*

### 4.3 `DimDate`

```powerquery
let
    Start = #date(2025, 7, 1),                       // matches weather window
    Finish = #date(2025, 10, 20),
    N = Duration.Days(Finish - Start) + 1,           // 112 days
    DateList = List.Transform({0..N-1}, each Start + Duration.From(_)),
    Source = Table.FromList(DateList, Splitter.SplitByNothing(), {"Date"}),
    Typed = Table.TransformColumnTypes(Source, {{"Date", type date}}),
    AddYear = Table.AddColumn(Typed, "Year", each Date.Year([Date]), Int64.Type),
    AddMonthNo = Table.AddColumn(AddYear, "MonthNo", each Date.Month([Date]), Int64.Type),
    AddMonth = Table.AddColumn(AddMonthNo, "MonthName", each Date.MonthName([Date]), type text),
    AddQuarter = Table.AddColumn(AddMonth, "Quarter",
        each "Q" & Text.From(Date.QuarterOfYear([Date])), type text),
    AddWeek = Table.AddColumn(AddQuarter, "WeekStart",
        each Date.StartOfWeek([Date], Day.Monday), type date),
    AddDOW = Table.AddColumn(AddWeek, "DayOfWeek", each Date.DayOfWeekName([Date]), type text),
    AddWeekend = Table.AddColumn(AddDOW, "IsWeekend",
        each List.Contains({"Saturday","Sunday"}, Date.DayOfWeekName([Date])), type logical),
    AddYearMonth = Table.AddColumn(AddWeekend, "YearMonth",
        each Date.Year([Date]) * 100 + Date.Month([Date]), Int64.Type)
in
    AddYearMonth
```

**Applied Steps:** Start → N → DateList → Source → Typed → AddYear → AddMonthNo → AddMonth → AddQuarter →
AddWeek → AddDOW → AddWeekend → AddYearMonth · *Result: 112 rows × 9 columns.*

> ⚠️ **Mark this table as a date table** (*Table tools → Mark as date table*), with `Date` as the date column.
> Every time-intelligence measure depends on it.

### 4.4 `FactDamYearly`

```powerquery
let
    Source = Csv.Document(
        File.Contents("data\processed\bizerte_stock_annuel.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"Annee", Int64.Type}, {"id_barrage", Int64.Type},
        {"Capacite_stockage_Mm3", type number},
        {"Quantite_stockee_Mm3", type number}}),
    Renamed = Table.RenameColumns(ChangedType, {
        {"Annee", "Year"}, {"id_barrage", "DamID"},
        {"Dam_Latin", "DamName"}, {"Dam_Ar_daily", "DamNameAr"},
        {"Capacite_stockage_Mm3", "Capacity_Mm3"},
        {"Quantite_stockee_Mm3", "Stock_Mm3"}}),
    // 2025 stock is entirely absent in the source (finding #17) - keep the rows
    // so the year axis is complete, but they will read as blank, not zero.
    KeepRows = Table.SelectRows(Renamed, each [Year] >= 2020 and [Year] <= 2025)
in
    KeepRows
```

**Applied Steps:** Source → PromotedHeaders → ChangedType → Renamed → KeepRows · *Result: 48 rows × 6 columns.*

---

## 5. Data model

### 5.1 Star schema

```
                    ┌─────────────┐
                    │   DimDate   │  112 rows  ← MARK AS DATE TABLE
                    │  (Date PK)  │
                    └──────┬──────┘
                           │ 1
                           │
                           │ *
   ┌──────────┐      ┌─────┴──────────┐      ┌──────────────┐
   │  DimDam  │1────*│  FactDamDaily  │*────1│  DimWeather  │(merged in,
   │ (DamID)  │      │  3,132 rows    │      │   (in-fact)  │ see §4.1)
   └────┬─────┘      └────────────────┘      └──────────────┘
        │ 1
        │
        │ *
   ┌────┴───────────┐
   │ FactDamYearly  │  48 rows  (relates to DimDam only)
   └────────────────┘
```

**Relationships to create**

| From | To | Cardinality | Active |
|---|---|---|---|
| `FactDamDaily.DamID` | `DimDam.DamID` | * → 1 | ✔ |
| `FactDamDaily.Date` | `DimDate.Date` | * → 1 | ✔ |
| `FactDamYearly.DamID` | `DimDam.DamID` | * → 1 | ✔ |
| `FactDamYearly.Year` | `DimDate.Year` | * → 1 | ✘ (inactive — see §5.4) |

> **Do not** relate `FactDamYearly` to `DimDate` on a single active path — a year column joining to a date table
> spanning only 112 days of 2025 will silently drop 2020–2024. Use the inactive relationship + `USERELATIONSHIP`
> when a measure needs it, or plot `Year` directly on the axis.

### 5.2 Column guidance

| Table | Keep | Do not use as a key / grouping |
|---|---|---|
| `FactDamDaily` | `DamID`, `Date`, `Stock_Mm3`, `Inflow_Mm3`, `Outflow_Mm3`, the four `Cumul*` columns, `AvgMonth_Mm3`, `AvgPeriod_Mm3`, `StockSameDateLastYear_Mm3`, `CumulSamePeriodLastYear_Mm3`, `Capacity_Mm3`, all weather columns | `DamNameAr` / `DamNameLatin` (duplicate of DimDam) — filter through DimDam instead |
| `DimDam` | `DamID`, `DamName`, `DamNameAr`, `Governorate`, `Latitude`, `Longitude`, `Catchment_km2`, `Cote_m`, `CapacityInit_Mm3`, `YearCommissioned` | `Cote_m` is **not** unique (value 136 shared by two dams) |
| `FactDamYearly` | `Year`, `DamID`, `Capacity_Mm3`, `Stock_Mm3` | — |

### 5.3 Which capacity to use — important

Two capacity figures exist and they disagree on 12 of 36 dams.

| Source | Rows where `stock / capacity > 100%` | Max observed fill |
|---|---|---|
| **daily `Cap_tot_act`** (in the fact) | **0** of 3,132 | 98.3% |
| master `Cap_tot_act` (via crosswalk) | 0 of 3,132 | 92.0% |

**Use the daily `Capacity_Mm3` already in the fact table.** It needs no join, it agrees with `stock`, and it gives the
more discriminating spread (98.3% vs 92.0% max). Note it is constant per dam *except* `lakhmess` and `bezirk`, which
step on 2025-09-01 (finding #11).

Because capacity sits in the fact at one row per dam per date, aggregate fill rate is simply:

```dax
Fill Rate % = DIVIDE( SUM(FactDamDaily[Stock_Mm3]), SUM(FactDamDaily[Capacity_Mm3]) )
```

### 5.4 Benchmark & time-intelligence guidance

This is the part the 87-day window most affects, so read carefully.

**The prior-period comparison comes from the source columns, not from DAX.**

| Need | Use | Coverage on latest day |
|---|---|---|
| Same date last year | `StockSameDateLastYear_Mm3` (source `stock_annee_prec`) | **34 / 36** dams |
| Same period last year (cumulative) | `CumulSamePeriodLastYear_Mm3` (source `cumul_annee_prec`) | **34 / 36** dams |
| Multi-period average | `AvgPeriod_Mm3` (source `moy_periode`) | **36 / 36** dams |
| Monthly average | `AvgMonth_Mm3` (source `moy_mois`) | **36 / 36** dams |

These are **per-row values already aligned to the same date**, so they need no date-table trickery:

```dax
Stock vs Last Year = [Total Stock] - SUM(FactDamDaily[StockSameDateLastYear_Mm3])

Stock vs Last Year % =
    DIVIDE( [Total Stock] - SUM(FactDamDaily[StockSameDateLastYear_Mm3]),
            SUM(FactDamDaily[StockSameDateLastYear_Mm3]) )

Stock vs Period Avg = [Total Stock] - SUM(FactDamDaily[AvgPeriod_Mm3])
```

**Genuine DAX time intelligence** works inside the 87-day window but **cannot** do `SAMEPERIODLASTYEAR` — there are no
2024 rows in `DimDate`. Use window-relative functions instead:

```dax
7-Day Avg Stock =
AVERAGEX(
    DATESINPERIOD( DimDate[Date], MAX(DimDate[Date]), -7, DAY ),
    [Total Stock] )

Previous Day Stock =
CALCULATE( [Total Stock], DATEADD( DimDate[Date], -1, DAY ) )

Week over Week % = DIVIDE( [Total Stock] - [Previous Week Stock], [Previous Week Stock] )
Month to Date = TOTALMTD( [Total Stock], DimDate[Date] )
```

`TOTALYTD`/`TOTALMTD` are safe (DimDate starts 2025-07-01, inside the year). `PARALLELPERIOD`/`DATEADD` back one
year will return blank — that is expected, not a bug; use the source columns above instead.

**For `FactDamYearly`,** genuine multi-year comparison *is* available (2020–2024):

```dax
Yearly Stock YoY % =
VAR Cur = SUM(FactDamYearly[Stock_Mm3])
VAR Prev = CALCULATE( SUM(FactDamYearly[Stock_Mm3]),
                      DATEADD( 'DimDate'[Date], -1, YEAR ) )   // needs USERELATIONSHIP
RETURN DIVIDE( Cur - Prev, Prev )
```

…or, more simply for a chart, put `Year` straight on the axis and compare bars — no time intelligence needed.

### 5.5 Suggested measure starter set

| # | Measure | Purpose |
|---|---|---|
| 1 | `Total Stock` = `SUM(Stock_Mm3)` | base |
| 2 | `Fill Rate %` = `SUM(Stock)/SUM(Capacity)` | base / KPI |
| 3 | `Stock vs Last Year %` | comparison vs prior period |
| 4 | `Stock vs Period Avg` | comparison vs benchmark |
| 5 | `7-Day Avg Stock` | time intelligence |
| 6 | `Days Below Threshold` = `COUNTROWS(FILTER(..., [Fill Rate %] < 0.4))` | actionability |
| 7 | `Total Inflow` / `Total Outflow` | base |
| 8 | `Rain 7-Day mm` | weather correlation |

---

## 6. Analysis questions — data readiness

| # | Question | Ready? | Notes |
|---|---|---|---|
| **Q1** | Which governorates/basins cross the critical threshold first? | ✅ | `Governorate` exists on DimDam (11 governorates). Threshold = a `Fill Rate %` cutoff. `Catchment_km2` gives a basin-size view but is **numeric**, so bucket it (small/medium/large) rather than group on the raw number. |
| **Q2** | This year's reserve vs same date last year and multi-year average? | ✅ | `StockSameDateLastYear_Mm3` (34/36) and `AvgPeriod_Mm3` (36/36) are in the fact. No 2024 rows needed. |
| **Q3** | Which dams supply drinking water and how far below threshold? | ⚠️ | **There is no "drinking water" or usage-purpose field anywhere in the source.** See §6.1. |

### 6.1 Q3 needs rewording

Neither source table carries a dam purpose, sector-of-use, or drinking-water designation. `fonctionnel` is a constant
`1` and `Bassin_versant` is a catchment area, so neither can substitute.

**Two viable rewordings** (both fully supported by the data):

1. *Which dams are closest to empty, and how far below the critical threshold are they?*
   → `Fill Rate %` ascending + `Days Below Threshold`. Straightforward, high impact.
2. *Which dams' reserves are falling fastest, and does low rainfall explain it?*
   → `Stock vs Last Year %` + 7-day rain from the weather columns. Uses the second dataset meaningfully.

The original drinking-water framing would need a **third source**; none was found in the catalogue.

---

## 7. Known limitations

| # | Item | Impact | Handling |
|---|---|---|---|
| 1 | **Q3 has no supporting field** (§6.1) | One analysis question must be reworded or a new source found | Reworded per §6.1 |
| 2 | **87-day window** — no 2024 rows, so DAX YoY is impossible | Use source benchmark columns (§5.4); `FactDamYearly` covers 2020–2024 for 8 dams | Known, mitigated |
| 3 | **3 missing dates** (§3.1 #6) | Line charts will show a gap; do not interpolate | Known, documented |
| 4 | **`sarrat` has an invalid coordinate** (§3.1 #7) | Blank governorate; exclude from map. 87 rows affected | Flagged in `dim_dam.csv` |
| 5 | **Bizerte table has no 2025 stock** (§3.1 #17) | 2025 bars will be blank, not zero | Known |
| 6 | **Governorate derived, not supplied** (§3.5) | Defensible (34/36 OSM-validated) but should be stated as derived | Documented here |
| 7 | **`lakhmess`/`bezirk` capacity steps on 2025-09-01** | Possible spurious KPI jump | Flagged (§3.1 #11) |

---

## 8. Appendix — file manifest

### 8.1 Data

| File | Rows × Cols | Notes |
|---|---|---|
| `data/raw/daily_barrage.csv` | 3,132 × 23 | source fact, unmodified |
| `data/raw/metadonnees_barrages.csv` | 36 × 12 | source dimension, unmodified |
| `data/raw/weather_openmeteo.csv` | 4,032 × 12 | Open-Meteo enrichment |
| `data/raw/grands_bizerte.xlsx` | 9 dams × 6 years | source, parsed by `bizerte.py` |
| `data/raw/governorates.geojson` | 27 features | governorate boundaries |
| `data/processed/crosswalk_dams.csv` | 36 × 14 | **ID repair table** |
| `data/processed/dim_dam.csv` | 36 × 13 | **prepared dimension, ready to load** |
| `data/processed/bizerte_stock_annuel.csv` | 48 × 6 | cleaned yearly fact |

### 8.2 Evidence

| File | Contents |
|---|---|
| `docs/profile.txt` | full column profile, grain, YoY field coverage |
| `docs/quality.txt` | all 6 check suites: coordinates, missing days, join integrity, identity, headers |
| `docs/crosswalk.txt` | ID mismatch list, capacity variation, weather summary |
| `docs/data-preparation.md` | this document |

### 8.3 Scripts (all reproducible)

Run from `scripts/`. Every script resolves paths relative to its own location, so the repository can be cloned
anywhere.

| Script | Purpose |
|---|---|
| `pull.py` | pulls both source tables via CKAN `datastore_search` |
| `profile.py` | writes `docs/profile.txt` |
| `quality.py` | writes `docs/quality.txt` |
| `crosswalk.py` | builds `crosswalk_dams.csv` + fetches weather |
| `bizerte.py` | parses the XLSX → `bizerte_stock_annuel.csv` |
| `governorate.py` | point-in-polygon → `dim_dam.csv` (includes the validated corrections) |
| `validate_gov.py` | re-validates the governorate join against OSM Nominatim |
| `final_numbers.py` | regenerates every figure cited in this document |
| `_paths.py` | shared folder locations |

> Note: Python's console is `cp1252` on Windows; scripts that print Arabic write to file and use an explicit
> UTF-8 stdout wrapper.
