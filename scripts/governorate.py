import json, io, os, sys, csv, collections

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from _paths import RAW, PROCESSED

# ------------------------------------------------- load governorate polygons
gj = json.load(io.open(os.path.join(RAW, "governorates.geojson"), encoding='utf-8'))

def gov_name(props):
    n = (props.get('circo_na_1') or '').strip()
    # merge the split circonscriptions back into one governorate
    for split in ('Tunis 1', 'Tunis 2', 'Nabeul 1', 'Nabeul 2', 'Sfax 1', 'Sfax 2'):
        if n == split:
            return split[:-1].strip()
    return n

polys = []   # (governorate, [ring, ...]) where ring = [(lon,lat), ...]
for f in gj['features']:
    if not f.get('geometry'):
        continue
    g = gov_name(f['properties'])
    t = f['geometry']['type']
    coords = f['geometry']['coordinates']
    if t == 'Polygon':
        rings = [coords]
    elif t == 'MultiPolygon':
        rings = coords
    else:
        continue
    for poly in rings:
        polys.append((g, poly[0]))   # outer ring only (holes ignored - fine here)

print("governorate polygons:", len(polys))
print("distinct governorates:", len({g for g, _ in polys}))

# ------------------------------------------------- ray casting point-in-polygon
def inside(lon, lat, ring):
    n = len(ring)
    c = False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and \
           (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            c = not c
        j = i
    return c

def find_gov(lon, lat):
    for g, ring in polys:
        if inside(lon, lat, ring):
            return g
    return None

# ------------------------------------------------- read crosswalk (has coords)
def load(fn):
    with io.open(os.path.join(PROCESSED, fn), encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

xw = load("crosswalk_dams.csv")

results = []
unmatched = []
for r in xw:
    lat = float(r['Latitude']); lon = float(r['Longitude'])
    g = find_gov(lon, lat)
    if g is None:
        unmatched.append((r['id_barrage_daily'], r['Nom_Latin_master'], lat, lon))
    results.append({
        'id_barrage_daily': r['id_barrage_daily'],
        'id_master': r['id_master'],
        'Dam_Latin': r['Nom_Latin_master'],
        'Dam_Arabic': r['Nom_Ar_daily'],
        'Governorate': g or '',
        'Latitude': r['Latitude'],
        'Longitude': r['Longitude'],
        'Catchment_km2': r['Bassin_versant_km2'],
        'Cap_tot_act': r['Cap_tot_act'],
        'Cote_master': r['Cote_master'],
        'Cap_tot_init_master': r['Cap_tot_init'],
        'Annee_prod': r['Annee_prod'],
        'Coord_in_Tunisia': r['in_tunisia_bbox'],
    })

# --- manual corrections after independent validation -----------------------
# Point-in-polygon disagreed with OpenStreetMap Nominatim on 2 dams:
#   * kasseb   -> polygon said Jendouba, OSM says Beja. Verified against
#                  Wikipedia ("Gouvernorat Beja", 36d45'41"N 9d00'E) => Beja.
#                  The dam sits right on the Jendouba/Beja boundary, so the
#                  1:250k boundary polygon put it on the wrong side.
#   * mellegue -> polygon "Le Kef", OSM "Al Kaf" => same governorate, spelling.
CORRECTIONS = {'kasseb': 'Béja'}
for r in results:
    nm = r['Dam_Latin'].lower()
    if nm in CORRECTIONS:
        r['Governorate'] = CORRECTIONS[nm]

out = os.path.join(PROCESSED, "dim_dam.csv")
with io.open(out, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
    w.writeheader()
    for r in results:
        w.writerow(r)

print("\nWROTE dim_dam.csv :", len(results), "rows")
matched = [r for r in results if r['Governorate']]
print("matched to a governorate: %d / %d" % (len(matched), len(results)))

print("\nUNMATCHED (no polygon contains the point):")
for u in unmatched:
    print("   id=%s %-22s lat=%s lon=%s" % u)

print("\nDAMS PER GOVERNORATE:")
cnt = collections.Counter(r['Governorate'] for r in results)
for g, c in sorted(cnt.items(), key=lambda x: (-x[1], x[0])):
    print("   %-18s %d" % (g or '(none)', c))

# sanity: does every governorate that appears look right?
print("\nSample assignment (first 12):")
for r in results[:12]:
    print("   %-20s -> %s" % (r['Dam_Latin'][:20], r['Governorate']))
