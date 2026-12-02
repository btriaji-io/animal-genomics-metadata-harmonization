"""Pilot (a): inspeksi file AnimalQTLdb untuk ID ontologi VT/LPT/CMO.
Tanpa argumen. Membaca experiment-data/raw/animalqtldb/*.gff[.gz]|*.txt[.gz].
Bila tidak ada file data, gerbang = TIDAK DAPAT DIEVALUASI (tidak menebak isi).
"""
import gzip, json, re, sys, hashlib
from collections import defaultdict, Counter
from pathlib import Path

SEED = 42  # tidak ada proses acak; dicatat untuk konsistensi
ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "experiment-data" / "raw" / "animalqtldb"
OUT = ROOT / "experiment-data" / "processed"
PAT = {k: re.compile(rf"\b{k}:\d{{7}}\b") for k in ("VT", "LPT", "CMO")}
NAME_KEYS = ("vto_name", "lpt_name", "cmo_name", "trait_id", "trait", "vt_name")
BREED_KEYS = ("breed",)
SPECIES = {"BT": "sapi", "SS": "babi", "GG": "ayam", "OA": "domba", "EC": "kuda", "CH": "kambing"}

def opener(p):
    return gzip.open(p, "rt", encoding="utf-8", errors="replace") if p.suffix == ".gz" else open(p, encoding="utf-8", errors="replace")

def species_of(name):
    n = name.lower()
    for code, key in (("BT", "bt|btau|cattle|bos"), ("SS", "ss|sscrofa|pig|sus"), ("GG", "gg|ggal|chicken|gallus"),
                      ("OA", "oa|oari|sheep|ovis"), ("EC", "ec|ecab|horse|equus"), ("CH", "ch|chir|goat|capra")):
        if re.search(rf"(^|[_\-.]|^)({key})([_\-.0-9]|$)", n):
            return code
    return "UNK"

def parse_attrs(col9):
    d = {}
    for part in col9.strip().split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            d[k.strip()] = v.strip()
    return d

def inspect(files):
    res = {}
    for f in files:
        sp = species_of(f.name)
        r = res.setdefault(sp, {"files": [], "n_qtl": 0, "attr_keys": Counter(), "id_hits": Counter(),
                                "name_key_present": Counter(), "traits": set(), "samples": [], "breed": Counter()})
        r["files"].append(f.name)
        with opener(f) as fh:
            for line in fh:
                if not line.strip() or line.startswith("#"):
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 9:
                    continue
                at = parse_attrs(cols[8])
                r["n_qtl"] += 1
                r["attr_keys"].update(at.keys())
                for k in at:
                    if k.lower() in NAME_KEYS:
                        r["name_key_present"][k] += 1
                for ont, rx in PAT.items():
                    if rx.search(line):
                        r["id_hits"][ont] += 1
                t = at.get("Name") or at.get("trait") or at.get("QTL_Name")
                if t:
                    r["traits"].add(t)
                for k, v in at.items():
                    if k.lower() in BREED_KEYS:
                        r["breed"][v] += 1
                if len(r["samples"]) < 5:
                    r["samples"].append(line.rstrip("\n")[:600])
    out = {}
    for sp, r in res.items():
        n = r["n_qtl"]
        out[sp] = {"files": r["files"], "n_qtl": n,
                   "attr_keys": dict(sorted(r["attr_keys"].items())),
                   "id_counts": {o: r["id_hits"].get(o, 0) for o in PAT},
                   "id_pct": {o: round(100 * r["id_hits"].get(o, 0) / n, 3) if n else None for o in PAT},
                   "ontology_name_keys": dict(r["name_key_present"]),
                   "n_unique_trait": len(r["traits"]),
                   "samples": r["samples"],
                   "breed": {"n_unique": len(r["breed"]), "examples": list(r["breed"])[:10]}}
    return out

def gate(out):
    if not out:
        return "TIDAK DAPAT DIEVALUASI: tidak ada file data AnimalQTLdb (situs animalgenome.org maintenance; unduh manual)"
    any_vt_lpt = any(s["id_counts"]["VT"] or s["id_counts"]["LPT"] for s in out.values())
    any_name = any(s["ontology_name_keys"] and not (s["id_counts"]["VT"] or s["id_counts"]["LPT"]) for s in out.values())
    if any_vt_lpt:
        return "LOLOS: ID VT/LPT ada -> Trait.scheme = VT/LPT"
    if any(k.lower() in ("vto_name", "lpt_name", "cmo_name", "vt_name") for s in out.values() for k in s["ontology_name_keys"]):
        return "ANTARA: hanya nama ontologi, perlu keputusan peneliti"
    return "TURUN: tidak ada ID VT/LPT -> RQ3 menjadi 'trait AnimalQTLdb'"

def main():
    files = sorted(p for p in RAW.glob("*") if re.search(r"\.(gff|gff3|txt)(\.gz)?$", p.name, re.I)) if RAW.exists() else []
    out = inspect(files)
    result = {"seed": SEED, "python": sys.version.split()[0], "input_files":
              {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
              "per_species": out, "gerbang": gate(out)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pilot_a.json").write_text(json.dumps(result, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    md = ["# Pilot (a): inspeksi AnimalQTLdb", "", "## Metode",
          "Parse kolom 9 GFF; regex VT:[0-9]{7}, LPT:[0-9]{7}, CMO:[0-9]{7} pada seluruh baris; cek kunci nama ontologi.",
          "", "## Angka"]
    if not out:
        md.append("Tidak ada file data. Unduhan gagal (lihat `experiment-data/config/versions_pilot_a.yaml`).")
    for sp, s in out.items():
        md.append(f"- {sp}: QTL={s['n_qtl']}, ID={s['id_counts']}, pct={s['id_pct']}, trait unik={s['n_unique_trait']}, kunci={list(s['attr_keys'])}")
    md += ["", f"## Hasil gerbang", result["gerbang"], "", "## Batasan",
           "Hanya apa yang ada di file lokal; tidak ada tebakan. Ekspor GFF dari antarmuka dinamis mungkin berbeda dari ekspor lengkap."]
    (OUT / "pilot_a.md").write_text("\n".join(md) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
