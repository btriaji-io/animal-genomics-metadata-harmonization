"""Pilot (a)+(d): inspeksi QTL AnimalQTLdb lewat FAANGMine (InterMine API, lit:walsh-2026).
Pengganti unduhan animalgenome.org (maintenance; keputusan peneliti 2026-12-01).
(a) cakupan ID VT/LPT/CMO per QTL; (d) bentuk field breed (berstruktur atau teks bebas).
Pakai: python pilot_ad_faangmine.py [--offline]  (--offline = pakai TSV lokal, tanpa unduh).
"""
import csv, hashlib, io, json, re, sys, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path

SEED = 42  # tidak ada proses acak; dicatat untuk konsistensi
ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "experiment-data" / "raw" / "animalqtldb"
OUT = ROOT / "experiment-data" / "processed"
BASE = "https://faangmine.rnet.missouri.edu/faangmine/service"
SPECIES = {"Bos taurus": "BT", "Sus scrofa": "SS", "Gallus gallus": "GG", "Ovis aries": "OA",
           "Equus caballus": "EC", "Capra hircus": "CH"}
COLS = ["qtl_id", "trait", "trait_id", "breed", "vt", "lpt", "cmo", "organism"]
VIEW = ("QTL.primaryIdentifier QTL.trait QTL.traitId QTL.breed QTL.vertebrateTraitOntology.identifier "
        "QTL.livestockProductTraitOntology.identifier QTL.clinicalMeasurementOntology.identifier QTL.organism.name")
ID_RX = {"vt": re.compile(r"^VT:\d{7}$"), "lpt": re.compile(r"^LPT:\d{7}$"), "cmo": re.compile(r"^CMO:\d{7}$")}
EMPTY = {"", '""', "null", "NULL"}


def post(path, data):
    req = urllib.request.Request(f"{BASE}/{path}", data=urllib.parse.urlencode(data).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read().decode("utf-8")


def get(path):
    with urllib.request.urlopen(f"{BASE}/{path}", timeout=60) as r:
        return r.read().decode("utf-8")


def download():
    RAW.mkdir(parents=True, exist_ok=True)
    meta = {"release": get("version/release").strip().strip('"'), "api_version": get("version").strip()}
    q = ('<query model="genomic" view="DataSet.name DataSet.version DataSet.dataSource.name">'
         '<constraint path="DataSet.name" op="CONTAINS" value="QTL"/></query>')
    meta["datasets"] = [r for r in csv.reader(io.StringIO(post("query/results", {"query": q, "format": "tab"})), delimiter="\t") if r]
    for sp, code in SPECIES.items():
        q = (f'<query model="genomic" view="{VIEW}" sortOrder="QTL.primaryIdentifier asc">'
             '<join path="QTL.vertebrateTraitOntology" style="OUTER"/>'
             '<join path="QTL.livestockProductTraitOntology" style="OUTER"/>'
             '<join path="QTL.clinicalMeasurementOntology" style="OUTER"/>'
             f'<constraint path="QTL.organism.name" op="=" value="{sp}"/></query>')
        (RAW / f"faangmine_qtl_{code}.tsv").write_text("\t".join(COLS) + "\n" + post("query/results", {"query": q, "format": "tab"}),
                                                     encoding="utf-8")
    (RAW / "faangmine_meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")


def norm(v):
    return "" if v.strip() in EMPTY else v.strip()


def breed_shape(values):
    """Ciri teks bebas: daftar dipisah koma, varian huruf besar/kecil, token berulang lintas kombinasi."""
    uniq = Counter(v for v in values if v)
    multi = sum(n for v, n in uniq.items() if "," in v)
    tokens = Counter()
    for v, n in uniq.items():
        for t in v.split(","):
            if t.strip():
                tokens[t.strip()] += n
    lower = {t.lower() for t in tokens}
    return {"n_terisi": sum(uniq.values()), "n_unik_raw": len(uniq), "n_multi_nilai": multi,
            "n_token_unik": len(tokens), "n_token_unik_lowercase": len(lower),
            "varian_kapitalisasi": len(tokens) - len(lower),
            "ada_id_ontologi": any(re.search(r"\b(LBO|VBO):\d+", t) for t in tokens),
            "top10": uniq.most_common(10)}


def inspect():
    per = {}
    for sp, code in SPECIES.items():
        f = RAW / f"faangmine_qtl_{code}.tsv"
        rows = list(csv.DictReader(f.open(encoding="utf-8"), delimiter="\t"))
        n = len({r["qtl_id"] for r in rows})
        ids = {k: {norm(r["qtl_id"]) for r in rows if ID_RX[k].match(norm(r[k]))} for k in ID_RX}
        bad = {k: sum(1 for r in rows if norm(r[k]) and not ID_RX[k].match(norm(r[k]))) for k in ID_RX}
        any_vt_lpt = ids["vt"] | ids["lpt"]
        breed = {}
        for r in rows:
            breed.setdefault(r["qtl_id"], norm(r["breed"]))
        per[code] = {"organism": sp, "n_baris": len(rows), "n_qtl": n,
                     "qtl_dengan_id": {k: len(v) for k, v in ids.items()},
                     "pct_qtl_dengan_id": {k: round(100 * len(v) / n, 2) if n else None for k, v in ids.items()},
                     "qtl_vt_atau_lpt": len(any_vt_lpt),
                     "pct_qtl_vt_atau_lpt": round(100 * len(any_vt_lpt) / n, 2) if n else None,
                     "n_id_unik": {k: len({norm(r[k]) for r in rows if ID_RX[k].match(norm(r[k]))}) for k in ID_RX},
                     "nilai_id_tak_valid": bad,
                     "n_trait_unik": len({norm(r["trait"]) for r in rows if norm(r["trait"])}),
                     "breed": breed_shape(list(breed.values()))}
    return per


def gate_a(per):
    tot = sum(s["n_qtl"] for s in per.values())
    if not tot:
        return "TIDAK DAPAT DIEVALUASI: tidak ada baris QTL"
    if any(s["qtl_vt_atau_lpt"] for s in per.values()):
        return "LOLOS: ID VT/LPT ada per QTL -> Trait.scheme = VT/LPT (QTL tanpa ID tetap dicatat dengan label trait)"
    return "TURUN: tidak ada ID VT/LPT -> RQ3 menjadi 'trait AnimalQTLdb'"


def gate_d(per):
    b = [s["breed"] for s in per.values() if s["breed"]["n_terisi"]]
    if not b:
        return "TIDAK DAPAT DIEVALUASI: field breed kosong"
    if any(x["ada_id_ontologi"] for x in b):
        return "BERSTRUKTUR SEBAGIAN: ada ID LBO/VBO, perlu keputusan peneliti"
    return "TEKS BEBAS: tanpa ID ontologi, daftar koma dan varian kapitalisasi -> harmonisasi dengan cascade terkunci (dev dibekukan)"


def main():
    if "--offline" not in sys.argv:
        download()
    files = sorted(RAW.glob("faangmine_*"))
    per = inspect()
    meta = json.loads((RAW / "faangmine_meta.json").read_text(encoding="utf-8"))
    result = {"seed": SEED, "python": sys.version.split()[0], "sumber": BASE, "faangmine": meta,
              "input_files": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
              "per_species": per, "gerbang_a": gate_a(per), "gerbang_d": gate_d(per)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pilot_ad.json").write_text(json.dumps(result, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    md = ["# Pilot (a)+(d): AnimalQTLdb lewat FAANGMine", "", "## Metode",
          f"InterMine PathQuery ke `{BASE}` (rilis {meta['release']}), kelas QTL per organisme, join OUTER ke VT/LPT/CMO.",
          "Cakupan = QTL unik dengan ID valid (regex `^(VT|LPT|CMO):\\d{7}$`) / QTL unik. Breed: satu nilai per QTL.", "",
          "## Angka (per spesies)", "",
          "| Spesies | QTL | VT % | LPT % | CMO % | VT atau LPT % | trait unik | breed terisi | breed raw unik | token unik | multi-nilai |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for code, s in per.items():
        p, b = s["pct_qtl_dengan_id"], s["breed"]
        md.append(f"| {code} | {s['n_qtl']} | {p['vt']} | {p['lpt']} | {p['cmo']} | {s['pct_qtl_vt_atau_lpt']} | "
                  f"{s['n_trait_unik']} | {b['n_terisi']} | {b['n_unik_raw']} | {b['n_token_unik']} | {b['n_multi_nilai']} |")
    md += ["", "## Hasil gerbang", f"- (a) {result['gerbang_a']}", f"- (d) {result['gerbang_d']}", "", "## Batasan",
           "Salinan sekunder AnimalQTLdb di FAANGMine, bukan unduhan langsung animalgenome.org; versi rilis AnimalQTLdb "
           "mengikuti `faangmine_meta.json`. Snapshot API dapat berubah; TSV mentah disimpan dengan sha256."]
    (OUT / "pilot_ad.md").write_text("\n".join(md) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
