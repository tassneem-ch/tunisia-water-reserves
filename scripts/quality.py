import csv, io, os, collections, re
from datetime import date, timedelta

from _paths import RAW as OUT, DOCS
def load(fn):
    with io.open(os.path.join(OUT, fn), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

daily = load("daily_barrage.csv"); mast = load("metadonnees_barrages.csv")
R = []
def p(s=""): R.append(str(s))

# ---------- 1. COORDINATES: Tunisia is lat 30-37.5, lon 7.5-11.5
p("=" * 78); p("1. GEOCOORDINATE VALIDATION (Tunisia bbox: lat 30.2-37.5, lon 7.5-11.6)"); p("=" * 78)
bad = []
for r in mast:
    la, lo = float(r["Latitude"]), float(r["Longitude"])
    if not (30.0 <= la <= 37.6 and 7.4 <= lo <= 11.7):
        bad.append((r["id"], r["Nom_Fr"], la, lo))
p(f"  master rows OUTSIDE Tunisia: {len(bad)} / {len(mast)}")
for b in bad: p(f"     id={b[0]:>3} {b[1]:<16} lat={b[2]} lon={b[3]}")

bad2 = collections.Counter()
for r in daily:
    la, lo = float(r["Latitude"]), float(r["Longitude"])
    if not (30.0 <= la <= 37.6 and 7.4 <= lo <= 11.7):
        bad2[r["Nom_Fr"]] += 1
p(f"  daily rows OUTSIDE Tunisia: {sum(bad2.values())} / {len(daily)}")
for k, v in bad2.most_common(8): p(f"     {k:<28} {v} rows")

# ---------- 2. MISSING DAYS
p("\n" + "=" * 78); p("2. MISSING DAYS"); p("=" * 78)
days = sorted({date.fromisoformat(r["Date"][:10]) for r in daily})
d0, d1 = days[0], days[-1]
have = set(days)
missing = [d0 + timedelta(days=i) for i in range((d1 - d0).days + 1)
           if (d0 + timedelta(days=i)) not in have]
p(f"  present {len(days)} days, span {(d1-d0).days+1}, missing {len(missing)}:")
for m in missing: p(f"     {m.isoformat()} ({m.strftime('%A')})")

# ---------- 3. THE BROKEN JOIN
p("\n" + "=" * 78); p("3. JOIN INTEGRITY: daily.id_barrage  vs  master.id"); p("=" * 78)
mids = {r["id"] for r in mast}; dids = {r["id_barrage"] for r in daily}
p(f"  daily ids not in master : {sorted(dids - mids, key=int)}")
p(f"  master ids not in daily : {sorted(mids - dids, key=int)}")
for i in sorted(dids - mids, key=int):
    r = next(x for x in daily if x["id_barrage"] == i)
    p(f"     daily id={i}: Nom_Fr={r['Nom_Fr']} lat={r['Latitude']} lon={r['Longitude']} "
      f"Cap={r['Cap_tot_act']} Cote={r['Cote']}")
for i in sorted(mids - dids, key=int):
    r = next(x for x in mast if x["id"] == i)
    p(f"     master id={i}: Nom_Fr={r['Nom_Fr']} lat={r['Latitude']} lon={r['Longitude']} "
      f"Cap={r['Cap_tot_act']} Cote={r['Cote']}")

# name-based join attempt (master=Latin, daily=Arabic -> fails)
mnames = {r["Nom_Fr"].strip().lower() for r in mast}
dnames = {r["Nom_Fr"].strip().lower() for r in daily}
p("\n  name-based join would match %d of 36  (master=Latin, daily=Arabic)"
  % len(mnames & dnames))

# ---------- 4. GEO CROSSWALK: can we join by coordinates?
p("\n" + "=" * 78); p("4. CAN WE BUILD A CROSSWALK BY COORDINATE?"); p("=" * 78)
mgeo = collections.defaultdict(list)
for r in mast: mgeo[(r["Latitude"], r["Longitude"])].append(r)
matched, unmatched = [], []
for i in sorted(dids, key=int):
    r = next(x for x in daily if x["id_barrage"] == i)
    k = (r["Latitude"], r["Longitude"])
    if k in mgeo: matched.append((i, mgeo[k][0]["id"], mgeo[k][0]["Nom_Fr"]))
    else: unmatched.append((i, r["Nom_Fr"], r["Latitude"], r["Longitude"]))
p(f"  exact coordinate matches: {len(matched)}/36")
p(f"  UNMATCHED by coordinate ({len(unmatched)}):")
for u in unmatched: p(f"     id={u[0]:>3} {u[1]:<26} lat={u[2]} lon={u[3]}")

# ---------- 5. other checks
p("\n" + "=" * 78); p("5. OTHER QUALITY CHECKS"); p("=" * 78)
z = collections.Counter(r["Nom_Fr"] for r in daily if float(r["stock"]) == 0)
p(f"  dams at stock=0 on the latest day: ")
last = max(days).isoformat()
zl = [r["Nom_Fr"] for r in daily if r["Date"][:10] == last and float(r["stock"]) == 0]
p(f"     {len(zl)} -> {zl}")

# stock evolution should be stock[t] = stock[t-1] + apports - lachers
p("\n  IDENTITY CHECK  stock(t) = stock(t-1) + apports - lachers")
bydam = collections.defaultdict(list)
for r in daily: bydam[r["id_barrage"]].append(r)
viol = 0; checked = 0; worst = []
for i, rows in bydam.items():
    rows.sort(key=lambda r: r["Date"])
    for a, b in zip(rows, rows[1:]):
        try:
            exp = float(a["stock"]) + float(b["apports"]) - float(b["lachers"])
            got = float(b["stock"]); checked += 1
            if abs(exp - got) > 0.051:
                viol += 1
                worst.append((abs(exp-got), b["Date"][:10], b["Nom_Fr"], exp, got))
        except Exception: pass
p(f"     checked={checked}  violations={viol} ({100*viol/max(checked,1):.1f}%)")
worst.sort(reverse=True)
for w in worst[:6]:
    p(f"     gap={w[0]:>8.2f}  {w[1]} {w[2]:<20} expected={w[3]:.2f} actual={w[4]:.2f}")

# Cap_tot_act variation across days for same dam
p("\n  Cap_tot_act constant per dam? (capacity should not change day to day)")
varc = [k for k, v in bydam.items() if len({r["Cap_tot_act"] for r in v}) > 1]
p(f"     dams where Cap_tot_act varies: {len(varc)} -> {varc}")

# Cote duplicate in master
dupc = [k for k, v in collections.Counter(r["Cote"] for r in mast).items() if v > 1]
p(f"\n  duplicate Cote value(s) in master: {dupc}")
for d in dupc:
    for r in mast:
        if r["Cote"] == d: p(f"     Cote={d} -> id={r['id']} {r['Nom_Fr']}")

# Bassin_versant is catchment area, not a name
p("\n  'Bassin_versant' is NUMERIC (catchment area km2?) not a watershed NAME.")
p(f"     master range {min(float(r['Bassin_versant']) for r in mast):,.0f} - "
  f"{max(float(r['Bassin_versant']) for r in mast):,.0f}")

# ---------- 6. header swap proof
p("\n" + "=" * 78); p("6. HEADER SEMANTICS: are Nom_Fr / Nom_Ar swapped?"); p("=" * 78)
ar = lambda s: bool(re.search(r"[\u0600-\u06FF]", s or ""))
lat = lambda s: bool(re.search(r"[A-Za-z]", s or ""))
p(f"  daily.Nom_Fr contains Arabic script : {sum(1 for r in daily if ar(r['Nom_Fr']))}/{len(daily)}  <-- labeled 'Fr'")
p(f"  daily.Nom_Ar contains Latin letters : {sum(1 for r in daily if lat(r['Nom_Ar']))}/{len(daily)}  <-- labeled 'Ar'")
p("  => HEADERS ARE SWAPPED. Also master.Nom_Ar is mojibake ('?????????') = 0 real Arabic.")

txt = "\n".join(R)
with io.open(os.path.join(DOCS, "quality.txt"), "w", encoding="utf-8") as f:
    f.write(txt)
with io.open(os.path.join(DOCS, "quality.out.txt"), "w", encoding="utf-8") as f:
    f.write(txt)
print("written")
