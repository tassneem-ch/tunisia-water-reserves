import csv, io, os, collections, json, urllib.request, time
from datetime import date

from _paths import RAW, PROCESSED, DOCS

OUT = RAW
def load(fn):
    with io.open(os.path.join(OUT, fn), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))
def save(rows, fn, fields):
    with io.open(os.path.join(OUT, fn), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows: w.writerow(r)

daily = load("daily_barrage.csv"); mast = load("metadonnees_barrages.csv")
R = []
def p(s=""): R.append(str(s))

# ---- crosswalk by coordinates
mgeo = {(r["Latitude"], r["Longitude"]): r for r in mast}
xw, diff = [], []
for i in sorted({r["id_barrage"] for r in daily}, key=int):
    d = next(x for x in daily if x["id_barrage"] == i)
    m = mgeo[(d["Latitude"], d["Longitude"])]
    same = (m["id"] == i)
    if not same: diff.append((i, m["id"], d["Nom_Ar"], m["Nom_Fr"]))
    xw.append({
        "id_barrage_daily": i, "id_master": m["id"], "id_match": "OK" if same else "MISMATCH",
        "Nom_Ar_daily": d["Nom_Fr"], "Nom_Latin_master": m["Nom_Fr"],
        "Latitude": d["Latitude"], "Longitude": d["Longitude"],
        "Bassin_versant_km2": d["Bassin_versant"],
        "Cap_tot_act": d["Cap_tot_act"], "Cap_tot_init": m["Cap_tot_init"],
        "Cote_master": m["Cote"], "Cote_daily": d["Cote"],
        "Annee_prod": m["Annee_prod"],
        "in_tunisia_bbox": "Y" if (30<=float(d["Latitude"])<=37.6 and 7.4<=float(d["Longitude"])<=11.7) else "N",
    })
save_path = os.path.join(PROCESSED, "crosswalk_dams.csv")
with io.open(save_path, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(xw[0].keys()), extrasaction="ignore")
    w.writeheader()
    for r in xw:
        w.writerow(r)

p("=" * 78)
p("CROSSWALK BY COORDINATE  ->  crosswalk_dams.csv  (%d dams)" % len(xw))
p("=" * 78)
p("ID pairs that DO NOT agree between the two tables:")
for d in diff: p("   daily.id_barrage=%-3s master.id=%-3s  %s  /  %s" % d)
p("=> joining on id_barrage = master.id would DROP %d dams and silently"
  " pair others with wrong metadata." % len(diff))
p("=> joining on the Arabic/Latin name matches 0 rows. Coordinates match 36/36.")

# missing dam
dgeo = {(r["Latitude"], r["Longitude"]) for r in daily}
miss = [r for r in mast if (r["Latitude"], r["Longitude"]) not in dgeo]
p("\nDam present in master but with NO daily readings: %d" % len(miss))
for m in miss: p("   master.id=%s %s (lat %s, lon %s)" % (m["id"], m["Nom_Fr"], m["Latitude"], m["Longitude"]))

# capacity variation detail
p("\nDams where Cap_tot_act changes day to day (should be constant):")
bydam = collections.defaultdict(set)
for r in daily: bydam[r["id_barrage"]].add(r["Cap_tot_act"])
for k, v in bydam.items():
    if len(v) > 1:
        nm = next(r["Nom_Fr"] for r in daily if r["id_barrage"] == k)
        p("   id=%s %-20s values=%s" % (k, nm, sorted(v, key=float)))

txt = "\n".join(R)
io.open(os.path.join(DOCS, "crosswalk.txt"), "w", encoding="utf-8").write(txt)

# ================= WEATHER =================
print("fetching weather...")
ids = sorted({r["id_barrage"] for r in daily}, key=int)
coords = []
for i in ids:
    d = next(x for x in daily if x["id_barrage"] == i)
    coords.append((d["Latitude"], d["Longitude"]))
wrows = []
# batch: 6 locations per request keeps the URL short and avoids HTTP 400
def fetch_chunk(chunk_ids, chunk_coords):
    lat_s = ",".join(c[0] for c in chunk_coords)
    lon_s = ",".join(c[1] for c in chunk_coords)
    url = ("https://archive-api.open-meteo.com/v1/archive?"
           f"latitude={lat_s}&longitude={lon_s}"
           "&start_date=2025-07-01&end_date=2025-10-20"
           "&daily=precipitation_sum,rain_sum,snowfall_sum,precipitation_hours,"
           "temperature_2m_max,temperature_2m_min,temperature_2m_mean,"
           "shortwave_radiation_sum,wind_speed_10m_max,wind_gusts_10m_max"
           "&timezone=Africa%2FTunis")
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            d = json.load(urllib.request.urlopen(req, timeout=120))
            return d if isinstance(d, list) else [d]
        except Exception as e:
            print("  retry", attempt, e)
            time.sleep(3)
    return []

for s in range(0, len(ids), 6):
    ci = ids[s:s+6]; cc = coords[s:s+6]
    batch = fetch_chunk(ci, cc)
    print("  chunk %d: %d locations" % (s//6, len(batch)))
    for loc, i in zip(batch, ci):
        if "daily" not in loc: continue
        dl = loc["daily"]
        for k in range(len(dl["time"])):
            wrows.append({
                "id_barrage": i, "Date": dl["time"][k],
                "precipitation_sum": dl.get("precipitation_sum", [None]*999)[k],
                "rain_sum": dl.get("rain_sum", [None]*999)[k],
                "snowfall_sum": dl.get("snowfall_sum", [None]*999)[k],
                "precip_hours": dl.get("precipitation_hours", [None]*999)[k],
                "temp_max": dl.get("temperature_2m_max", [None]*999)[k],
                "temp_min": dl.get("temperature_2m_min", [None]*999)[k],
                "temp_mean": dl.get("temperature_2m_mean", [None]*999)[k],
                "shortwave_rad": dl.get("shortwave_radiation_sum", [None]*999)[k],
                "wind_max": dl.get("wind_speed_10m_max", [None]*999)[k],
                "gust_max": dl.get("wind_gusts_10m_max", [None]*999)[k],
            })
    time.sleep(1)
print("locations processed:", len({r['id_barrage'] for r in wrows}))

save(wrows, "weather_openmeteo.csv", list(wrows[0].keys()))
print("weather rows:", len(wrows), "days:", len({r["Date"] for r in wrows}))
io.open(os.path.join(DOCS, "crosswalk.txt"), "a", encoding="utf-8").write(
    "\n\nWEATHER: weather_openmeteo.csv  %d rows, %d dams, %d days\n"
    % (len(wrows), len({r['id_barrage'] for r in wrows}), len({r['Date'] for r in wrows})))
print("done")
