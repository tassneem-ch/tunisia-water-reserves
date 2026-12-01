import json, urllib.request, csv, os, io, time

from _paths import RAW as OUT
HDR = {"User-Agent": "Mozilla/5.0"}

def api(url, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HDR)
            return json.load(urllib.request.urlopen(req, timeout=90))
        except Exception as e:
            last = e
            time.sleep(3)
    raise last

def dump(rid, fname, limit=None):
    rows, fields, offset = [], None, 0
    while True:
        u = (f"https://catalog.data.gov.tn/api/3/action/datastore_search"
             f"?resource_id={rid}&limit=1000&offset={offset}")
        d = api(u)["result"]
        fields = [f["id"] for f in d["fields"]]
        recs = d["records"]
        rows.extend(recs)
        print(f"  fetched {len(rows)} / total {d.get('total')}")
        if not recs or (limit and len(rows) >= limit):
            break
        if len(rows) >= d.get("total", 0):
            break
        offset += 1000
        time.sleep(0.5)
    if limit:
        rows = rows[:limit]
    path = os.path.join(OUT, fname)
    with io.open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"WROTE {fname}: {len(rows)} rows x {len(fields)} cols")
    return fields, rows

print("== DAILY ==")
fd, rd = dump("34a59c57-c0b8-495e-b8a9-9bed28f19bed", "daily_barrage.csv")
print("== MASTER ==")
fm, rm = dump("185e884e-cba0-4193-a9b8-739474dd2e31", "metadonnees_barrages.csv")

# date range + quick profile of the daily table
dates = [r.get("Date") for r in rd if r.get("Date")]
print("\nDate min:", min(dates), " max:", max(dates), " distinct:", len(set(dates)))
print("distinct dams in daily:", len({r.get("id_barrage") for r in rd}))
print("distinct Nom_Fr in daily:", len({r.get("Nom_Fr") for r in rd}))
