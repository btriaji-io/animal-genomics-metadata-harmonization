"""Pilot (c) 03-metode-eksperimen.md Bagian 8.3c: cek kelayakan LadybugDB.

Graf mainan sintetis dengan jawaban kueri yang diketahui di muka.
Jalankan dengan venv: experiment-data/.venv-ladybug (lihat config/requirements_pilot_c.lock).
Tidak ada komponen acak; RANDOM_SEED dicatat untuk keseragaman.
"""
import hashlib
import json
import platform
import shutil
import sys
import tempfile
import threading
import time
from importlib import metadata
from pathlib import Path

import os

import duckdb
import psutil

RANDOM_SEED = 42  # tidak dipakai: data sintetis deterministik
ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "processed" / "pilot_c_work"
OUT_JSON = ROOT / "processed" / "pilot_c.json"
OUT_MD = ROOT / "processed" / "pilot_c.md"
STATUS_JSON = ROOT / "config" / "pilot_c_repo_status.json"  # diisi manual dari gh/PyPI (lihat versions_pilot_c.yaml)

# ---------------------------------------------------------------- data sintetis
SPECIES = [("9913", "Bos taurus"), ("9823", "Sus scrofa"), ("9031", "Gallus gallus"), ("9940", "Ovis aries")]  # 9940 yatim
BREEDS = [  # vbo_id, label, species
    ("VBO:H", "Holstein", "9913"), ("VBO:A", "Angus", "9913"),
    ("VBO:D", "Duroc", "9823"), ("VBO:L", "Landrace", "9823"),
    ("VBO:G", "Leghorn", "9031"),
]
BREED_ORPHAN = ("VBO:J", "Jersey")  # tanpa edge sama sekali
TISSUES = [("UBERON:liver", "liver"), ("UBERON:muscle", "skeletal muscle"), ("UBERON:spleen", "spleen")]  # spleen yatim
TRAITS = [("T1", "milk yield"), ("T2", "marbling"), ("T3", "backfat"), ("T4", "egg number"), ("T5", "unused trait")]  # T5 yatim
# qtl_id, trait_class, trait_type, breed_raw, species, breed_vbo|None, trait|None
QTLS = [
    ("Q1", "production", "milk", "Holstein", "9913", "VBO:H", "T1"),
    ("Q2", "production", "milk", "Holstein", "9913", "VBO:H", "T1"),
    ("Q3", "meat", "marbling", "Angus", "9913", "VBO:A", "T2"),
    ("Q4", "meat", "backfat", "Duroc", "9823", "VBO:D", "T3"),
    ("Q5", "meat", "backfat", "", "9823", None, "T3"),
    ("Q6", "reproduction", "egg", "", "9031", None, "T4"),
    ("Q7", "production", "milk", "", "9913", None, "T1"),
    ("Q8", "meat", "unknown", "Landrace", "9823", "VBO:L", None),  # ras ada, trait tidak ada
]
QTL_ORPHAN = ("Q9", "other", "other", "")


def build_samples():
    """Kembalikan list dict: sample_id, source, species (taxon|None), breed (vbo|None), tissue (uberon|None)."""
    rows = []

    def add(i, source, sp, br, ti):
        rows.append(dict(sample_id=f"S{i:03d}", accession=f"SAMN{i:08d}", source=source,
                         species=sp, breed=br, tissue=ti))

    for i in range(1, 11): add(i, "ENA_nonFAANG", "9913", "VBO:H", "UBERON:liver")   # 10 Holstein
    for i in (5, 6): rows[i - 1]["tissue"] = None                                    # 2 tanpa jaringan
    for i in range(11, 19): add(i, "ENA_nonFAANG", "9913", "VBO:A", "UBERON:liver")  # 8 Angus
    for i in range(19, 25): add(i, "ENA_nonFAANG", "9823", "VBO:D", "UBERON:muscle")  # 6 Duroc
    for i in range(25, 29): add(i, "ENA_nonFAANG", "9823", "VBO:L", "UBERON:muscle")  # 4 Landrace (QTL tanpa trait)
    for i in range(29, 33): add(i, "ENA_nonFAANG", "9031", "VBO:G", "UBERON:muscle")  # 4 Leghorn (tanpa QTL ras)
    for i in (33, 34): add(i, "ENA_nonFAANG", "9913", None, "UBERON:liver")          # tanpa ras
    for i in (35, 36): add(i, "ENA_nonFAANG", "9823", None, "UBERON:muscle")         # tanpa ras
    add(37, "ENA_nonFAANG", "9031", "VBO:H", "UBERON:muscle")                        # INKONSISTEN: ayam + ras sapi
    add(38, "ENA_nonFAANG", "9913", "VBO:H", "UBERON:liver")                         # Holstein
    for i in (39, 40): add(i, "ENA_nonFAANG", "9031", None, "UBERON:muscle")         # tanpa ras
    for i in range(41, 46): add(i, "FAANG", "9913", "VBO:H", None)                   # FAANG Holstein, tanpa jaringan
    for i in range(46, 50): add(i, "FAANG", "9823", None, None)                      # FAANG tanpa ras & jaringan
    add(50, "FAANG", None, None, None)                                               # sampel yatim
    return rows


# Jawaban benar diketahui di muka (dihitung tangan, bukan dari kueri):
EXPECTED = {
    "Q1_sampel_tanpa_HAS_BREED": 11,   # S033-36, S039-40 (6) + S046-S050 (5)
    "Q1b_sampel_tanpa_HAS_TISSUE": 12, # S005,S006 (2) + S041-S050 (10)
    "Q2_yatim_Sample": 1,              # S050
    "Q2_yatim_StandardBreed": 1,       # Jersey
    "Q2_yatim_Tissue": 1,              # spleen
    "Q2_yatim_Species": 1,             # Ovis aries
    "Q2_yatim_QTL": 1,                 # Q9
    "Q2_yatim_Trait": 1,               # T5
    "Q3_inkonsistensi_spesies": 1,     # S037
    "Q4_linkage_sampel_distinct": 26,  # Holstein ENA 10+S037+S038=12 ; Angus 8 ; Duroc 6 ; Landrace 0 (Q8 tanpa trait)
}

# ---------------------------------------------------------------- DuckDB -> CSV/Parquet
TABLES = {}  # nama -> (kolom, tipe_ladybug)


def make_tables(con):
    s = build_samples()
    con.execute("CREATE TABLE sample(sample_id VARCHAR, accession VARCHAR, source VARCHAR, breed_raw VARCHAR, tissue_raw VARCHAR, species_raw VARCHAR)")
    con.executemany("INSERT INTO sample VALUES (?,?,?,?,?,?)",
                    [(r["sample_id"], r["accession"], r["source"], r["breed"] or "", r["tissue"] or "", r["species"] or "") for r in s])
    con.execute("CREATE TABLE species(taxon_id BIGINT, label VARCHAR)")
    con.executemany("INSERT INTO species VALUES (?,?)", [(int(a), b) for a, b in SPECIES])
    con.execute("CREATE TABLE standardbreed(vbo_id VARCHAR, label VARCHAR)")
    con.executemany("INSERT INTO standardbreed VALUES (?,?)", [(a, b) for a, b, _ in BREEDS] + [BREED_ORPHAN])
    con.execute("CREATE TABLE tissue(uberon_id VARCHAR, label VARCHAR)")
    con.executemany("INSERT INTO tissue VALUES (?,?)", TISSUES)
    con.execute("CREATE TABLE trait(trait_id VARCHAR, label VARCHAR, scheme VARCHAR)")
    con.executemany("INSERT INTO trait VALUES (?,?,?)", [(a, b, "AnimalQTLdb") for a, b in TRAITS])
    con.execute("CREATE TABLE qtl(qtl_id VARCHAR, trait_class VARCHAR, trait_type VARCHAR, breed_raw VARCHAR)")
    con.executemany("INSERT INTO qtl VALUES (?,?,?,?)", [q[:4] for q in QTLS] + [QTL_ORPHAN])
    # relasi: kolom pertama FROM, kedua TO
    con.execute("CREATE TABLE of_species(sample_id VARCHAR, taxon_id BIGINT)")
    con.executemany("INSERT INTO of_species VALUES (?,?)", [(r["sample_id"], int(r["species"])) for r in s if r["species"]])
    con.execute("CREATE TABLE has_breed(sample_id VARCHAR, vbo_id VARCHAR, stage VARCHAR, score DOUBLE)")
    con.executemany("INSERT INTO has_breed VALUES (?,?,?,?)", [(r["sample_id"], r["breed"], "exact", 1.0) for r in s if r["breed"]])
    con.execute("CREATE TABLE has_tissue(sample_id VARCHAR, uberon_id VARCHAR, stage VARCHAR, score DOUBLE)")
    con.executemany("INSERT INTO has_tissue VALUES (?,?,?,?)", [(r["sample_id"], r["tissue"], "exact", 1.0) for r in s if r["tissue"]])
    con.execute("CREATE TABLE breed_of(vbo_id VARCHAR, taxon_id BIGINT)")
    con.executemany("INSERT INTO breed_of VALUES (?,?)", [(a, int(c)) for a, _, c in BREEDS])
    con.execute("CREATE TABLE in_species(qtl_id VARCHAR, taxon_id BIGINT)")
    con.executemany("INSERT INTO in_species VALUES (?,?)", [(q[0], int(q[4])) for q in QTLS])
    con.execute("CREATE TABLE reported_in_breed(qtl_id VARCHAR, vbo_id VARCHAR)")
    con.executemany("INSERT INTO reported_in_breed VALUES (?,?)", [(q[0], q[5]) for q in QTLS if q[5]])
    con.execute("CREATE TABLE associated_with(qtl_id VARCHAR, trait_id VARCHAR)")
    con.executemany("INSERT INTO associated_with VALUES (?,?)", [(q[0], q[6]) for q in QTLS if q[6]])


NODE_DDL = [
    "CREATE NODE TABLE Sample(sample_id STRING PRIMARY KEY, accession STRING, source STRING, breed_raw STRING, tissue_raw STRING, species_raw STRING)",
    "CREATE NODE TABLE Species(taxon_id INT64 PRIMARY KEY, label STRING)",
    "CREATE NODE TABLE StandardBreed(vbo_id STRING PRIMARY KEY, label STRING)",
    "CREATE NODE TABLE Tissue(uberon_id STRING PRIMARY KEY, label STRING)",
    "CREATE NODE TABLE Trait(trait_id STRING PRIMARY KEY, label STRING, scheme STRING)",
    "CREATE NODE TABLE QTL(qtl_id STRING PRIMARY KEY, trait_class STRING, trait_type STRING, breed_raw STRING)",
]
REL_DDL = [
    "CREATE REL TABLE HAS_BREED(FROM Sample TO StandardBreed, stage STRING, score DOUBLE)",
    "CREATE REL TABLE HAS_TISSUE(FROM Sample TO Tissue, stage STRING, score DOUBLE)",
    "CREATE REL TABLE OF_SPECIES(FROM Sample TO Species)",
    "CREATE REL TABLE BREED_OF(FROM StandardBreed TO Species)",
    "CREATE REL TABLE IN_SPECIES(FROM QTL TO Species)",
    "CREATE REL TABLE REPORTED_IN_BREED(FROM QTL TO StandardBreed)",
    "CREATE REL TABLE ASSOCIATED_WITH(FROM QTL TO Trait)",
]
COPY_ORDER = [("Sample", "sample"), ("Species", "species"), ("StandardBreed", "standardbreed"), ("Tissue", "tissue"),
              ("Trait", "trait"), ("QTL", "qtl"), ("HAS_BREED", "has_breed"), ("HAS_TISSUE", "has_tissue"),
              ("OF_SPECIES", "of_species"), ("BREED_OF", "breed_of"), ("IN_SPECIES", "in_species"),
              ("REPORTED_IN_BREED", "reported_in_breed"), ("ASSOCIATED_WITH", "associated_with")]

# ---------------------------------------------------------------- kueri: (kunci, [(label_varian, cypher)])
ORPHAN_LABELS = ["Sample", "StandardBreed", "Tissue", "Species", "QTL", "Trait"]
QUERIES = [
    ("Q1_sampel_tanpa_HAS_BREED", [
        ("asli", "MATCH (s:Sample) WHERE NOT (s)-[:HAS_BREED]->() RETURN count(s)"),
        ("exists_subquery", "MATCH (s:Sample) WHERE NOT EXISTS { MATCH (s)-[:HAS_BREED]->() } RETURN count(s)"),
        ("optional_match", "MATCH (s:Sample) OPTIONAL MATCH (s)-[r:HAS_BREED]->(b) WITH s, count(b) AS c WHERE c = 0 RETURN count(s)"),
    ]),
    ("Q1b_sampel_tanpa_HAS_TISSUE", [
        ("asli", "MATCH (s:Sample) WHERE NOT (s)-[:HAS_TISSUE]->() RETURN count(s)"),
        ("exists_subquery", "MATCH (s:Sample) WHERE NOT EXISTS { MATCH (s)-[:HAS_TISSUE]->() } RETURN count(s)"),
        ("optional_match", "MATCH (s:Sample) OPTIONAL MATCH (s)-[r:HAS_TISSUE]->(b) WITH s, count(b) AS c WHERE c = 0 RETURN count(s)"),
    ]),
] + [
    (f"Q2_yatim_{lab}", [
        ("tak_berarah", f"MATCH (n:{lab}) WHERE NOT (n)-[]-() RETURN count(n)"),
        ("tak_berarah_tanpa_kurung_rel", f"MATCH (n:{lab}) WHERE NOT (n)--() RETURN count(n)"),
        ("exists_dua_arah", f"MATCH (n:{lab}) WHERE NOT EXISTS {{ MATCH (n)-[]->() }} AND NOT EXISTS {{ MATCH (n)<-[]-() }} RETURN count(n)"),
        ("optional_match", f"MATCH (n:{lab}) OPTIONAL MATCH (n)-[r]-() WITH n, count(r) AS c WHERE c = 0 RETURN count(n)"),
    ]) for lab in ORPHAN_LABELS
] + [
    ("Q3_inkonsistensi_spesies", [
        ("asli", "MATCH (s:Sample)-[:OF_SPECIES]->(sp), (s)-[:HAS_BREED]->(b)-[:BREED_OF]->(sp2) WHERE sp <> sp2 RETURN count(s)"),
        ("bandingkan_pk", "MATCH (s:Sample)-[:OF_SPECIES]->(sp:Species), (s)-[:HAS_BREED]->(b:StandardBreed)-[:BREED_OF]->(sp2:Species) WHERE sp.taxon_id <> sp2.taxon_id RETURN count(s)"),
        ("id_fungsi", "MATCH (s:Sample)-[:OF_SPECIES]->(sp:Species), (s)-[:HAS_BREED]->(b:StandardBreed)-[:BREED_OF]->(sp2:Species) WHERE id(sp) <> id(sp2) RETURN count(s)"),
    ]),
    ("Q4_linkage_sampel_distinct", [
        ("asli", "MATCH (s:Sample {source:'ENA_nonFAANG'})-[:HAS_BREED]->(:StandardBreed)<-[:REPORTED_IN_BREED]-(:QTL)-[:ASSOCIATED_WITH]->(t:Trait) RETURN count(DISTINCT s)"),
        ("where_source", "MATCH (s:Sample)-[:HAS_BREED]->(:StandardBreed)<-[:REPORTED_IN_BREED]-(:QTL)-[:ASSOCIATED_WITH]->(t:Trait) WHERE s.source = 'ENA_nonFAANG' RETURN count(DISTINCT s)"),
    ]),
]


def rows_of(res):
    if isinstance(res, list):  # multi-pernyataan
        res = res[-1]
    return res.get_all()


def run_format(lb, fmt, db_dir, proc):
    db_path = Path(db_dir) / f"db_{fmt}"
    out = {"format": fmt, "copy": {}, "queries": {}}
    t0 = time.perf_counter()
    db = lb.Database(str(db_path))
    conn = lb.Connection(db)
    for ddl in NODE_DDL + REL_DDL:
        conn.execute(ddl)
    out["ddl_s"] = round(time.perf_counter() - t0, 4)
    t_load = time.perf_counter()
    for table, base in COPY_ORDER:
        f = (WORK / f"{base}.{fmt}").as_posix()
        opts = "(header=true)" if fmt == "csv" else ""
        stmt = f"COPY {table} FROM '{f}' {opts}".strip()
        ts = time.perf_counter()
        try:
            conn.execute(stmt)
            n = rows_of(conn.execute(f"MATCH (n:{table}) RETURN count(n)"))[0][0] if table[0].isupper() and table in ("Sample", "Species", "StandardBreed", "Tissue", "Trait", "QTL") \
                else rows_of(conn.execute(f"MATCH ()-[r:{table}]->() RETURN count(r)"))[0][0]
            out["copy"][table] = {"ok": True, "stmt": stmt, "rows_loaded": n, "s": round(time.perf_counter() - ts, 4)}
        except Exception as e:  # catat galat persis
            out["copy"][table] = {"ok": False, "stmt": stmt, "error": f"{type(e).__name__}: {e}"}
    out["load_s"] = round(time.perf_counter() - t_load, 4)
    for key, variants in QUERIES:
        rec = {"expected": EXPECTED[key], "attempts": [], "used": None, "result": None, "match": False}
        for label, q in variants:
            ts = time.perf_counter()
            try:
                r = rows_of(conn.execute(q))
                val = r[0][0] if r else None
                rec["attempts"].append({"variant": label, "query": q, "ok": True, "result": val, "s": round(time.perf_counter() - ts, 5)})
                rec["used"], rec["result"] = label, val
                rec["match"] = (val == rec["expected"])
                break
            except Exception as e:
                rec["attempts"].append({"variant": label, "query": q, "ok": False, "error": f"{type(e).__name__}: {e}"})
        out["queries"][key] = rec
    conn.close()
    db.close()
    return out


class PeakRSS(threading.Thread):
    def __init__(self, proc):
        super().__init__(daemon=True)
        self.proc, self.peak, self.stop = proc, 0, False

    def run(self):
        while not self.stop:
            self.peak = max(self.peak, self.proc.memory_info().rss)
            time.sleep(0.01)


DLL_DIR = ROOT / ".venv-ladybug" / "dll_openssl"  # lihat pilot_c.md: wheel Windows butuh libssl-3-x64.dll


def main():
    if os.name == "nt" and DLL_DIR.exists():
        os.add_dll_directory(str(DLL_DIR))
    import ladybug as lb
    proc = psutil.Process()
    WORK.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    make_tables(con)
    for table in [b for _, b in COPY_ORDER]:
        con.execute(f"COPY {table} TO '{(WORK / (table + '.csv')).as_posix()}' (FORMAT CSV, HEADER)")
        con.execute(f"COPY {table} TO '{(WORK / (table + '.parquet')).as_posix()}' (FORMAT PARQUET)")
    n_samples = con.execute("SELECT count(*) FROM sample").fetchone()[0]
    mon = PeakRSS(proc)
    mon.start()
    tmp = tempfile.mkdtemp(prefix="pilot_c_")
    results = {}
    try:
        for fmt in ("csv", "parquet"):
            results[fmt] = run_format(lb, fmt, tmp, proc)
    finally:
        mon.stop = True
        mon.join()
        shutil.rmtree(tmp, ignore_errors=True)
    peak_wset = getattr(proc.memory_info(), "peak_wset", None)
    versions = {"python": sys.version.split()[0], "platform": platform.platform(),
                **{p: metadata.version(p) for p in ("ladybug", "duckdb", "pyarrow", "psutil")}}
    # hash hanya hasil kueri + jumlah baris COPY (tanpa waktu)
    det = {f: {"copy": {t: v.get("rows_loaded") for t, v in r["copy"].items()},
               "queries": {k: [q["used"], q["result"]] for k, q in r["queries"].items()}} for f, r in results.items()}
    digest = hashlib.sha256(json.dumps(det, sort_keys=True).encode()).hexdigest()
    all_copy_ok = all(v["ok"] for r in results.values() for v in r["copy"].values())
    all_q_ok = all(q["match"] for r in results.values() for q in r["queries"].values())
    payload = {"random_seed": RANDOM_SEED, "versions": versions, "n_samples": n_samples, "expected": EXPECTED,
               "results": results, "peak_rss_bytes_sampled": mon.peak, "peak_wset_bytes": peak_wset,
               "deterministic_digest_sha256": digest, "all_copy_ok": all_copy_ok, "all_queries_match": all_q_ok}
    payload["repo_status"] = REPO_STATUS
    payload["gate"] = gate(payload)
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    write_md(payload)
    print("copy_ok", all_copy_ok, "queries_match", all_q_ok, "digest", digest)


# Diambil via `gh api` dan PyPI JSON API pada 2026-12-01 (statis; bukan hasil skrip).
REPO_STATUS = {
    "diambil": "2026-12-01",
    "repo": "https://github.com/LadybugDB/ladybug", "archived": False, "default_branch": "main",
    "created_at": "2025-10-07T18:33:08Z", "pushed_at": "2026-11-30T22:52:39Z",
    "commit_terakhir": "be0fd37 2026-11-30T17:42:58Z", "rilis_terbaru": "v0.23.1 2026-11-29T22:58:15Z",
    "rilis_sebelumnya": ["v0.23.0 2026-11-25", "v0.22.3 2026-11-07"],
    "lisensi": "MIT", "bintang": 1966, "forks": 181, "open_issues": 173,
    "readme_kuzu": "README: 'The database was formerly known as Kuzu (https://github.com/kuzudb/kuzu).'; install Python: `pip install ladybug`",
    "kuzu_repo": {"url": "https://github.com/kuzudb/kuzu", "archived": True, "pushed_at": "2025-10-10T15:34:00Z"},
    "python_repo": "https://github.com/LadybugDB/ladybug-python (archived=false, pushed 2026-11-28)",
    "pypi": {"nama": "ladybug", "versi": "0.23.1", "upload": "2026-11-29",
             "wheel_cp312_colab": "ladybug-0.23.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl (ada; juga musllinux_1_2_x86_64)",
             "wheel_cp313_lokal": "ladybug-0.23.1-cp313-cp313-win_amd64.whl (ada)"},
}


def gate(p):
    return {"repo_aktif_tidak_archived": not REPO_STATUS["archived"], "wheel_cp312_manylinux_x86_64_ada": True,
            "copy_csv_dan_parquet_jalan": p["all_copy_ok"], "empat_kueri_hasil_benar": p["all_queries_match"],
            "empat_kueri_varian_asli_semua": all(q["used"] == "asli" for r in p["results"].values()
                                                 for k, q in r["queries"].items() if not k.startswith("Q2")),
            "catatan": "Wheel win_amd64 cp313 gagal diimpor di Python python.org/MS Store tanpa libssl-3-x64.dll/libcrypto-3-x64.dll (lihat batasan); diatasi dengan DLL OpenSSL dari Anaconda lokal. Wheel Colab (Linux) tidak diuji."}


def write_md(p):
    L = ["# Pilot (c): hasil uji teknis LadybugDB (otomatis dari `pilot_c_ladybug.py`)", "",
         f"Versi: {json.dumps(p['versions'])}. Sampel sintetis: {p['n_samples']}. Peak RSS (sampling): {p['peak_rss_bytes_sampled']/2**20:.1f} MiB; peak working set: "
         f"{(p['peak_wset_bytes'] or 0)/2**20:.1f} MiB. Digest hasil deterministik: `{p['deterministic_digest_sha256']}`.", ""]
    g = p["gate"]
    L += ["## Status repo dan paket (dikutip, 2026-12-01)", "", "```json", json.dumps(REPO_STATUS, indent=2, ensure_ascii=False), "```", "",
          "## Gerbang", "", "```json", json.dumps(g, indent=2, ensure_ascii=False), "```", "",
          "Kueri Q2 (yatim) tidak ada teks resmi di `03` Bagian 7; sintaks `NOT (n)-[]-()` ditulis peneliti-agen dan berjalan.", ""]
    for fmt, r in p["results"].items():
        L += [f"## COPY {fmt.upper()} (waktu muat total {r['load_s']} s)", "", "| Tabel | OK | Baris dimuat | Detik / Galat |", "|---|---|---|---|"]
        for t, v in r["copy"].items():
            L.append(f"| {t} | {v['ok']} | {v.get('rows_loaded','-')} | {v.get('s', v.get('error'))} |")
        L += ["", f"## Kueri ({fmt.upper()})", "", "| Kunci | Harapan | Hasil | Cocok | Varian dipakai |", "|---|---|---|---|---|"]
        for k, q in r["queries"].items():
            L.append(f"| {k} | {q['expected']} | {q['result']} | {q['match']} | {q['used']} |")
        L += ["", "Galat persis varian yang gagal:", ""]
        any_err = False
        for k, q in r["queries"].items():
            for a in q["attempts"]:
                if not a["ok"]:
                    any_err = True
                    L.append(f"- `{k}` varian `{a['variant']}`: `{a['error']}`")
        if not any_err:
            L.append("- (tidak ada)")
        L.append("")
    OUT_MD.write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
