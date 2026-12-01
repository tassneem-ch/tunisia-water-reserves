import csv, io, os, sys, collections, json
from datetime import date, timedelta

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
from _paths import RAW, PROCESSED

def L(fn):
    with io.open(os.path.join(RAW, fn), encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def P(fn):
    with io.open(os.path.join(PROCESSED, fn), encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

daily = L("daily_barrage.csv")
mast  = L("metadonnees_barrages.csv")
wx    = L("weather_openmeteo.csv")
xw    = P("crosswalk_dams.csv")
biz   = P("bizerte_stock_annuel.csv")
dim   = P("dim_dam.csv")

def hdr(title):
    print("\n" + "=" * 74)
    print(title)
    print("=" * 74)

hdr("INVENTORY")
for nm, rows in [("daily_barrage.csv", daily), ("metadonnees_barrages.csv", mast),
                 ("crosswalk_dams.csv", xw), ("weather_openmeteo.csv", wx),
                 ("bizerte_stock_annuel.csv", biz), ("dim_dam.csv", dim)]:
    print("  %-28s %5d rows x %2d cols" % (nm, len(rows), len(rows[0])))

d0 = min(r["Date"] for r in daily)[:10]; d1 = max(r["Date"] for r in daily)[:10]
dd = sorted({r["Date"][:10] for r in daily})
span = (date.fromisoformat(d1) - date.fromisoformat(d0)).days + 1
print("\n  daily date range: %s -> %s   distinct days=%d  span=%d  missing=%d"
      % (d0, d1, len(dd), span, span - len(dd)))
print("  daily distinct dams: %d" % len({r["id_barrage"] for r in daily}))
print("  duplicate (Date,DamID) keys: %d"
      % sum(1 for k, v in collections.Counter(
          (r["Date"], r["id_barrage"]) for r in daily).items() if v > 1))

w0 = min(r["Date"] for r in wx); w1 = max(r["Date"] for r in wx)
print("\n  weather range: %s -> %s  days=%d  dams=%d"
      % (w0, w1, len({r["Date"] for r in wx}), len({r["id_barrage"] for r in wx})))
wk = {(r["id_barrage"], r["Date"][:10]) for r in wx}
dk = {(r["id_barrage"], r["Date"][:10]) for r in daily}
print("  fact keys with NO weather: %d   weather rows beyond fact: %d"
      % (len(dk - wk), len(wk - dk)))

# weather nulls / snow
nulls = collections.Counter()
for r in wx:
    for k, v in r.items():
        if v is None or str(v).strip() in ("", "None"):
            nulls[k] += 1
print("  weather nulls:", dict(nulls) or "none")
snow = [float(r["snowfall_sum"]) for r in wx if r["snowfall_sum"] not in ("", None)]
print("  snowfall_sum non-zero rows: %d / %d  (max=%s)"
      % (sum(1 for s in snow if s > 0), len(snow), max(snow) if snow else "-"))
same = sum(1 for r in wx
           if abs(float(r["rain_sum"]) - float(r["precipitation_sum"])) > 0.001)
print("  rain_sum != precipitation_sum rows: %d" % same)

hdr("BIZERTE YEARLY FACT")
print("  rows=%d  dams=%d  years=%s"
      % (len(biz), len({r["id_barrage"] for r in biz}),
         sorted({int(r["Annee"]) for r in biz})))
print("  null stock: %d / %d" % (
    sum(1 for r in biz if not r["Quantite_stockee_Mm3"]), len(biz)))
nullyear = collections.Counter(int(r["Annee"]) for r in biz
                               if not r["Quantite_stockee_Mm3"])
print("  null stock by year:", dict(nullyear))
print("  null capacity: %d / %d" % (
    sum(1 for r in biz if not r["Capacite_stockage_Mm3"]), len(biz)))
byyear = collections.Counter(int(r["Annee"]) for r in biz)
print("  rows by year:", dict(sorted(byyear.items())))
years_per_dam = collections.defaultdict(list)
for r in biz:
    if r["Quantite_stockee_Mm3"]:
        years_per_dam[r["id_barrage"]].append(int(r["Annee"]))
print("  dams with full 2020-2024: %d / %d"
      % (sum(1 for v in years_per_dam.values() if sorted(v) == [2020, 2021, 2022, 2023, 2024]),
         len(years_per_dam)))

hdr("DIMENSION dim_dam.csv")
print("  rows=%d cols=%d" % (len(dim), len(dim[0])))
c = collections.Counter(r["Governorate"] or "(none)" for r in dim)
print("  governorates: %d assigned, %d unassigned"
      % (len([k for k in c if k != "(none)"]), c.get("(none)", 0)))
for g, n in sorted(c.items(), key=lambda x: (-x[1], x[0])):
    print("     %-14s %d" % (g, n))
print("  total catchment km2: %.0f" % sum(float(r["Catchment_km2"]) for r in dim))
print("  bad coords flagged: %d" % sum(1 for r in dim if r["Coord_in_Tunisia"] == "N"))

hdr("KEY DECISION NUMBERS")
d2m = {r["id_barrage_daily"]: r["id_master"] for r in xw}
mid = {r["id"]: r for r in mast}
mismatch = sum(1 for a, b in d2m.items() if a != b)
print("  ID pairs disagreeing between source tables: %d / %d" % (mismatch, len(d2m)))
print("  coordinate join matches: %d / 36" % len(
    {(r["Latitude"], r["Longitude"]) for r in daily} &
    {(r["Latitude"], r["Longitude"]) for r in mast}))

over_d = over_m = 0
for r in daily:
    did = r["id_barrage"]
    if did not in d2m: continue
    s = float(r["stock"])
    cd, cm = float(r["Cap_tot_act"]), float(mid[d2m[did]]["Cap_tot_act"])
    if cd and s / cd > 1.0001: over_d += 1
    if cm and s / cm > 1.0001: over_m += 1
print("  fill rate >100%%: daily cap=%d rows, master cap=%d rows (of %d)"
      % (over_d, over_m, len(daily)))

# benchmark coverage on latest day
last = max(dd)
rows = [r for r in daily if r["Date"][:10] == last]
print("\n  benchmark coverage on %s (n=%d):" % (last, len(rows)))
for col, lbl in [("stock_annee_prec", "stock same date last yr"),
                 ("cumul_annee_prec", "cumul same period last yr"),
                 ("moy_mois", "monthly avg"), ("moy_periode", "period avg")]:
    nz = sum(1 for r in rows if float(r[col] or 0) != 0)
    print("     %-26s %2d / %d" % (lbl, nz, len(rows)))
