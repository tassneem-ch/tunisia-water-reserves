import zipfile, re, io, os, sys, csv, unicodedata, difflib

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from _paths import RAW, PROCESSED

SRC = os.path.join(RAW, "grands_bizerte.xlsx")
OUT = os.path.join(PROCESSED, "bizerte_stock_annuel.csv")

# ---------------------------------------------------------------- read xlsx
def read_rows(path):
    z = zipfile.ZipFile(path)
    ss = []
    if 'xl/sharedStrings.xml' in z.namelist():
        raw = z.read('xl/sharedStrings.xml').decode('utf8', errors='replace')
        for si in re.findall(r'<si>(.*?)</si>', raw, re.S):
            ss.append(''.join(re.findall(r'<t[^>]*>(.*?)</t>', si, re.S)))
    out = []
    for s in sorted(n for n in z.namelist() if re.match(r'xl/worksheets/sheet\d+\.xml$', n)):
        raw = z.read(s).decode('utf8', errors='replace')
        for r in re.findall(r'<row[^>]*>(.*?)</row>', raw, re.S):
            vals = []
            for attrs, inner in re.findall(r'<c\b([^>]*)>(.*?)</c>', r, re.S):
                tm = re.search(r't="([^"]+)"', attrs)
                t = tm.group(1) if tm else 'n'
                vm = re.search(r'<v>(.*?)</v>', inner, re.S)
                if t == 's' and vm:
                    vals.append(ss[int(vm.group(1))])
                elif t == 'inlineStr':
                    vals.append(''.join(re.findall(r'<t[^>]*>(.*?)</t>', inner, re.S)))
                elif vm:
                    vals.append(vm.group(1))
                else:
                    vals.append('')
            out.append(vals)
    return out

rows = read_rows(SRC)
header = rows[0]
print("HEADER:", header)

# ------------------------------------------------- our 36-dam reference set
def load(fn):
    with io.open(os.path.join(RAW, fn), encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

daily = load("daily_barrage.csv")
master = load("metadonnees_barrages.csv")

def norm_ar(s):
    s = unicodedata.normalize('NFKC', s or '').replace('\u0640', '')   # tatweel
    s = re.sub(r'[\u064B-\u065F\u0670]', '', s)                       # diacritics
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'^(سد|سدّ)\s+', '', s)
    s = re.sub(r'^ال', '', s)
    return s.strip()

# reference: normalized arabic -> (daily id, latin name)
ref = {}
for r in daily:
    ref[norm_ar(r['Nom_Fr'])] = (r['id_barrage'], r['Nom_Ar'].strip())
print("reference dams:", len(ref))

# ------------------------------------------------------- parse fact rows
PLACEHOLDERS = {'', '-', '--', '***', 'NA', 'N/A', 'null', '?'}

def num(v):
    if v is None:
        return None
    v = str(v).strip().replace(',', '.')
    if v.upper() in {p.upper() for p in PLACEHOLDERS}:
        return None
    try:
        return float(v)
    except ValueError:
        return None

parsed, skipped = [], []
for r in rows[1:]:
    if not r or not str(r[0]).strip():
        continue
    # positional columns: 0=Année 1=Nom 2=Délégation 3=Capacité 4=Quantité
    cells = [str(c).strip() for c in r]
    if len(cells) < 4:
        skipped.append(("short", r)); continue
    year, damname = cells[0], cells[1]
    if damname.lower() in ('total', 'total ', 'totals'):
        skipped.append(("total-row", r)); continue
    if not re.match(r'^(19|20)\d{2}$', year):
        skipped.append(("non-year", r)); continue
    cap = num(cells[3])
    stock = num(cells[4]) if len(cells) > 4 else None
    if cap is None and stock is None:
        skipped.append(("no-values", r)); continue
    if stock is None:
        skipped.append(("no-stock-cell", r))
    parsed.append({
        "Annee": int(year),
        "Nom_Ar_bizerte": damname,
        "key": norm_ar(damname),
        "Capacite_stockage_Mm3": cap,
        "Quantite_stockee_Mm3": stock,
    })

print("parsed data rows:", len(parsed), " skipped:", len(skipped))
from collections import Counter
print("skipped reasons:", Counter(s[0] for s in skipped))

# ------------------------------------------------------- name matching
keys = sorted({p['key'] for p in parsed})
print("\nNAME MATCHING (bizerte -> our 36 dams):")
match_map = {}
for k in keys:
    if k in ref:
        match_map[k] = ref[k]
        print("  EXACT   %-12s -> id=%s %s" % (k, ref[k][0], ref[k][1]))
    else:
        close = difflib.get_close_matches(k, list(ref.keys()), n=1, cutoff=0.6)
        if close:
            match_map[k] = ref[close[0]]
            print("  FUZZY   %-12s -> id=%s %s   (via %s)" % (k, ref[close[0]][0], ref[close[0]][1], close[0]))
        else:
            match_map[k] = None
            print("  NONE    %-12s -> excluded (not one of our 36 grands barrages)" % k)

# ------------------------------------------------------- write clean csv
final = []
for p in parsed:
    m = match_map.get(p['key'])
    if not m:
        continue
    final.append({
        "Annee": p['Annee'],
        "id_barrage": m[0],
        "Dam_Latin": m[1],
        "Dam_Ar_daily": p['Nom_Ar_bizerte'],
        "Capacite_stockage_Mm3": p['Capacite_stockage_Mm3'],
        "Quantite_stockee_Mm3": p['Quantite_stockee_Mm3'],
    })

with io.open(OUT, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(final[0].keys()))
    w.writeheader()
    for r in final:
        w.writerow(r)

print("\nWROTE %s : %d rows" % (OUT, len(final)))
dams = sorted({r['id_barrage'] for r in final})
years = sorted({r['Annee'] for r in final})
print("  distinct dams: %d -> %s" % (len(dams), dams))
print("  years: %s" % years)
print("  null stock cells: %d / %d" % (
    sum(1 for r in final if r['Quantite_stockee_Mm3'] is None), len(final)))
print("  null capacity cells: %d / %d" % (
    sum(1 for r in final if r['Capacite_stockage_Mm3'] is None), len(final)))

# coverage matrix
print("\nCOVERAGE (dam x year), value = stock Mm3 or '--':")
by = {}
for r in final:
    by.setdefault(r['id_barrage'], {})[r['Annee']] = r['Quantite_stockee_Mm3']
names = {r['id_barrage']: r['Dam_Latin'] for r in final}
print("  %-6s %-22s %s" % ("id", "dam", " ".join(str(y) for y in years)))
for d in dams:
    cells = []
    for y in years:
        v = by.get(d, {}).get(y)
        cells.append("%7s" % ("%.1f" % v if v is not None else "--"))
    print("  %-6s %-22s %s" % (d, names[d][:22], " ".join(cells)))
