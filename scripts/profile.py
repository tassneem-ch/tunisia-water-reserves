import csv, io, collections, json, os, sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from _paths import RAW as OUT, DOCS

def load(fn):
    with io.open(os.path.join(OUT, fn), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

daily = load("daily_barrage.csv")
mast = load("metadonnees_barrages.csv")

R = []
def p(s=""):
    R.append(str(s))

p("=" * 78)
p("TABLE 1 - daily_barrage.csv  (GRAIN: one row per dam per day)")
p("=" * 78)
p(f"rows={len(daily)}  cols={len(daily[0])}")
p("columns: " + ", ".join(daily[0].keys()))

dates = sorted({r["Date"] for r in daily if r["Date"]})
p(f"\nDate range: {dates[0][:10]} -> {dates[-1][:10]}   distinct days={len(dates)}")
# gaps?
from datetime import date
d0 = date.fromisoformat(dates[0][:10]); d1 = date.fromisoformat(dates[-1][:10])
span = (d1 - d0).days + 1
p(f"calendar span = {span} days, present = {len(dates)}, MISSING DAYS = {span-len(dates)}")

# per-dam row counts
cnt = collections.Counter(r.get("id_barrage") for r in daily)
p(f"\ndistinct id_barrage={len(cnt)}  distinct Nom_Fr={len({r['Nom_Fr'] for r in daily})}")
p(f"rows per dam: min={min(cnt.values())} max={max(cnt.values())}")
short = {k: v for k, v in cnt.items() if v != len(dates)}
p(f"dams NOT having a row every day: {len(short)}")
for k, v in sorted(short.items(), key=lambda x: x[1])[:12]:
    nm = next((r["Nom_Fr"] for r in daily if r.get("id_barrage") == k), "?")
    p(f"   id={k:>4} {nm:<22} rows={v}  (missing {len(dates)-v})")

# duplicate key check
key = collections.Counter((r["Date"], r["id_barrage"]) for r in daily)
dups = {k: v for k, v in key.items() if v > 1}
p(f"\nDUPLICATE (Date,id_barrage) keys: {len(dups)}")
for k, v in list(dups.items())[:10]:
    p(f"   {k} x{v}")

# ---- column profiling
NUM = ["apports","lachers","stock","cumul_mensuel_apports","cumul_annuel_apports",
       "cumul_mensuel_lachers","cumul_annuel_lachers","moy_mois","cumul_annee_prec",
       "moy_periode","stock_annee_prec","Cap_tot_act","Cote","Cap_tot_init",
       "Latitude","Longitude","Bassin_versant","fonctionnel","id_barrage"]

p("\n" + "-" * 78)
p("COLUMN PROFILE (daily)")
p("-" * 78)
p(f"{'column':<26}{'empty':>7}{'distinct':>10}   sample values")
for c in daily[0].keys():
    vals = [r[c] for r in daily]
    empty = sum(1 for v in vals if v is None or str(v).strip() == "")
    uniq = len(set(vals))
    samp = list(dict.fromkeys([v for v in vals if str(v).strip() != ""]))[:3]
    p(f"{c:<26}{empty:>7}{uniq:>10}   {samp}")

# numeric parse problems
p("\n" + "-" * 78)
p("NUMERIC PARSE CHECK (Power Query will need to handle these)")
p("-" * 78)
import re
for c in NUM:
    vals = [r[c] for r in daily if r.get(c) not in (None, "")]
    bad = []
    for v in vals:
        s = str(v).strip()
        if s in ("", "NA", "N/A", "null", "-", "--"): 
            bad.append(s); continue
        try:
            float(s)
        except ValueError:
            bad.append(s)
    if bad:
        p(f"  {c:<26} {len(bad):>5} unparseable -> {list(dict.fromkeys(bad))[:6]}")
    else:
        p(f"  {c:<26} OK (all parseable as number)")

# negative / zero / >capacity
p("\n" + "-" * 78)
p("VALUE ANOMALIES")
p("-" * 78)
for c in ["stock","apports","lachers","stock_annee_prec","Cap_tot_act","Cap_tot_init"]:
    vals = []
    for r in daily:
        try: vals.append(float(r[c]))
        except Exception: pass
    if not vals: continue
    neg = [v for v in vals if v < 0]
    p(f"  {c:<18} min={min(vals):>12,.2f}  max={max(vals):>12,.2f}  negatives={len(neg)}")

# stock vs capacity -> fill rate >100% ?
over = 0; checked = 0; ex = []
for r in daily:
    try:
        s = float(r["stock"]); cap = float(r["Cap_tot_act"])
    except Exception:
        continue
    checked += 1
    if cap and s / cap > 1.0001:
        over += 1
        if len(ex) < 5: ex.append((r["Date"][:10], r["Nom_Fr"], s, cap, round(100*s/cap,1)))
p(f"\n  fill rate stock/Cap_tot_act > 100% : {over} of {checked} rows")
for e in ex: p(f"     {e}")

# stock_annee_prec vs stock
p("\n" + "-" * 78)
p("YoY FIELDS PRESENT (these are our benchmark columns)")
p("-" * 78)
for c in ["stock_annee_prec","cumul_annee_prec","moy_mois","moy_periode"]:
    nonempty = sum(1 for r in daily if str(r.get(c,"")).strip() not in ("","0","0.0"))
    p(f"  {c:<22} non-empty/non-zero: {nonempty}/{len(daily)}")

# ---- master table
p("\n" + "=" * 78)
p("TABLE 2 - metadonnees_barrages.csv  (GRAIN: one row per dam = DIMENSION)")
p("=" * 78)
p(f"rows={len(mast)}  cols={len(mast[0])}")
p("columns: " + ", ".join(mast[0].keys()))
p("\n" + "-" * 78); p("COLUMN PROFILE (master)"); p("-" * 78)
for c in mast[0].keys():
    vals = [r[c] for r in mast]
    empty = sum(1 for v in vals if str(v).strip() == "")
    p(f"  {c:<20} empty={empty:>3}  distinct={len(set(vals)):>3}  sample={list(dict.fromkeys(vals))[:4]}")

# join check
md = {r["id"] for r in mast}
dd = {r["id_barrage"] for r in daily}
p(f"\nJOIN CHECK  master.id ({len(md)}) vs daily.id_barrage ({len(dd)})")
p(f"  in daily but NOT in master: {sorted(dd - md)}")
p(f"  in master but NOT in daily: {sorted(md - dd)}")

# name consistency between tables
mn = {r["Nom_Fr"].strip().lower(): r["id"] for r in mast}
dn = {r["Nom_Fr"].strip().lower(): r["id_barrage"] for r in daily}
p(f"\n  name-key mismatches (same name, different id): "
  f"{ {k:(mn[k],dn[k]) for k in set(mn)&set(dn) if mn[k]!=dn[k]} }")
p(f"  names only in daily: {sorted(set(dn)-set(mn))}")
p(f"  names only in master: {sorted(set(mn)-set(dn))}")

# duplicate names in master?
dupn = [k for k,v in collections.Counter(r["Nom_Fr"].strip().lower() for r in mast).items() if v>1]
p(f"  duplicate Nom_Fr in master: {dupn}")

# Bassin_versant oddity: in master it looked like a NUMBER (10300) not a name
p("\n  Bassin_versant in master looks numeric (id?) -> sample: "
  + str([r["Bassin_versant"] for r in mast][:8]))
p("  Bassin_versant in daily -> sample: "
  + str(list(dict.fromkeys(r["Bassin_versant"] for r in daily))[:8]))

# Arabic mojibake check
p("\n  Nom_Ar master sample: " + str([r["Nom_Ar"] for r in mast][:4]))
ar_ok = sum(1 for r in mast if re.search(r"[\u0600-\u06FF]", r["Nom_Ar"] or ""))
p(f"  Nom_Ar rows containing real Arabic script: {ar_ok}/{len(mast)}")
ar_ok_d = sum(1 for r in daily if re.search(r"[\u0600-\u06FF]", r.get("Nom_Ar","") or ""))
p(f"  Nom_Ar rows containing real Arabic script (daily): {ar_ok_d}/{len(daily)}")

# date format in daily
p("\n  Date format samples: " + str(list(dict.fromkeys(r["Date"] for r in daily))[:3]))

txt = "\n".join(R)
with io.open(os.path.join(DOCS, "profile.txt"), "w", encoding="utf-8") as f:
    f.write(txt)
print(txt)
