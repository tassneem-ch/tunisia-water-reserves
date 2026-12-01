import csv, io, os, sys, json, urllib.request, time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
from _paths import PROCESSED

RAW = PROCESSED   # crosswalk_dams.csv / dim_dam.csv live in data/processed

rows = list(csv.DictReader(io.open(os.path.join(RAW, "dim_dam.csv"),
                                   encoding='utf-8-sig', newline='')))

# --- manual corrections after independent validation -----------------------
# Point-in-polygon disagreed with OSM Nominatim on 2 dams:
#   * kasseb   -> polygon said Jendouba, OSM says Beja. Verified against
#                  Wikipedia ("Gouvernorat Beja", 36d45'41"N 9d00'E) => Beja.
#                  The dam sits right on the Jendouba/Beja boundary, so the
#                  1:250k boundary polygon put it on the wrong side.
#   * mellegue -> polygon "Le Kef", OSM "Al Kaf" => same governorate, spelling.
CORRECTIONS = {'kasseb': 'Béja'}
for r in rows:
    nm = r['Dam_Latin'].lower()
    if nm in CORRECTIONS:
        old, new = r['Governorate'], CORRECTIONS[nm]
        if old != new:
            print("CORRECT %s: %s -> %s  (validated vs OSM + Wikipedia)" %
                  (r['Dam_Latin'], old, new))
            r['Governorate'] = new

with io.open(os.path.join(RAW, "dim_dam.csv"), 'w',
             encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        w.writerow(r)

H = {'User-Agent': 'daviz-student-project/1.0 (educational; contact: student)'}

# normalise OSM state names to our governorate spelling
ALIAS = {
    'bizerte': 'Bizerte', 'béja': 'Béja', 'beja': 'Béja',
    'jendouba': 'Jendouba', 'el kef': 'Le Kef', 'le kef': 'Le Kef', 'kef': 'Le Kef',
    'al kef': 'Le Kef', 'el kef governorate': 'Le Kef',
    'siliana': 'Siliana', 'kairouan': 'Kairouan', 'kasserine': 'Kassérine',
    'kassérine': 'Kassérine', 'sidi bou zid': 'Sidi Bou Zid', 'zaghouan': 'Zaghouan',
    'nabeul': 'Nabeul', 'ben arous': 'Ben Arous', 'manouba': 'Manubah',
    'manubah': 'Manubah', 'ariana': 'Ariana', 'tunis': 'Tunis', 'sousse': 'Sousse',
    'monastir': 'Monastir', 'mahdia': 'Mahdia', 'sfax': 'Sfax', 'gabes': 'Gabès',
    'médenine': 'Médenine', 'medenine': 'Médenine', 'tataouine': 'Tataouine',
    'gafsa': 'Gafsa', 'tozeur': 'Tozeur', 'kébili': 'Kebili', 'kebili': 'Kebili',
}

def norm(s):
    """Match OSM's sometimes-truncated 'X Governo...' strings to our spelling."""
    s = (s or '').strip().lower()
    if s in ALIAS:
        return ALIAS[s]
    # prefix match (handles 'Zaghouan Governo', 'Kairouan Governorate', ...)
    for k, v in ALIAS.items():
        if s.startswith(k):
            return v
    return s

agree = disagree = norom = 0
report = []
for r in rows:
    if r['Coord_in_Tunisia'] == 'N':
        report.append((r['Dam_Latin'], r['Governorate'], '(bad coord - skipped)', 'SKIP'))
        continue
    u = ('https://nominatim.openstreetmap.org/reverse?lat=%s&lon=%s'
         '&format=json&zoom=10&accept-language=en' % (r['Latitude'], r['Longitude']))
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=30))
        a = d.get('address', {})
        osm = a.get('state') or a.get('county') or ''
        on = norm(osm)
        mine = r['Governorate']
        if not on:
            norom += 1
            verdict = 'NO-OSM'
        elif on == norm(mine):
            agree += 1
            verdict = 'AGREE'
        else:
            disagree += 1
            verdict = 'DIFF'
        report.append((r['Dam_Latin'], mine, osm, verdict))
    except Exception as e:
        norom += 1
        report.append((r['Dam_Latin'], r['Governorate'], 'ERR:%s' % e, 'ERR'))
    time.sleep(1.2)

print('%-16s %-12s %-16s %s' % ('dam', 'polygon', 'osm', 'verdict'))
for a, b, c, v in report:
    flag = '' if v in ('AGREE', 'SKIP') else '   <-- CHECK'
    print('%-16s %-12s %-16s %s%s' % (a[:16], b, str(c)[:16], v, flag))

print()
print('AGREE: %d   DIFF: %d   other: %d   (of %d)' %
      (agree, disagree, norom, len(rows)))
