"""Langkah 6 eksperimen utama: kurva skala (03 Bagian 9 dan 7 butir kurva skala; komponen H2).

Pipeline tahap 1-4 end-to-end pada subsampel acak tanpa pengembalian dari pool ENA non-FAANG (bersarang per seed):
  1 Exact/Rule, 2 Fuzzy (+kandidat top-k), 3 LLM dalam mode REPLAY (cache respons, tanpa jaringan), 4 muat KG LadybugDB + linkage ras.
Ukuran {5.000; 10.000; 20.000; 50.000} x 3 ulangan (seed 101-103). Tiap (ukuran, seed) dijalankan di SUBPROSES baru agar Peak RAM bersih
(RSS puncak proses, termasuk interpreter, pool termuat, dan DB). Kandidat/prompt/model/T/M/k identik dengan konfigurasi beku (diverifikasi
lewat sha256 cascade yang sama seperti run utama). LLM tidak dipanggil: unit yang butuh LLM diambil dari main_replay_cache.jsonl.

Pakai: .venv-ladybug/Scripts/python.exe data-eksperimen/src/scale/run_scale_curve.py            (semua 12 run + agregasi)
       ... --sizes 5000 --seeds 101                                                              (sebagian)
       ... --aggregate                                                                          (agregasi saja)
Batas sumber daya laptop: buffer LadybugDB 3 GiB, 2 thread, 1 proses Python tanpa pool proses; jeda pendinginan antar run.
Tidak membaca Gold atau Silver test."""
import argparse, csv, importlib.util, json, os, platform, statistics, subprocess, sys, threading, time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
_spec = importlib.util.spec_from_file_location("rmk", ROOT / "src" / "main" / "run_main_kg_linkage.py")
rmk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rmk)

PROC, RAW, CONF, WORK = rmk.PROC, rmk.RAW, rmk.CONF, rmk.WORK
OUT_RUNS = PROC / "main_scale_runs.jsonl"
OUT_JSON, OUT_MD = PROC / "main_scale_curve.json", PROC / "main_scale_curve.md"
SIZES, SEEDS = [5000, 10000, 20000, 50000], [101, 102, 103]
RAM_LIMIT_GIB, R2_MIN = 8.0, 0.95
K = 5


def run_one(n, seed):
    import numpy as np, duckdb, psutil, yaml
    from cascade.exact import ExactMatcher
    from cascade.fuzzy import FuzzyMatcher
    from cascade.ontology_loader import parse_obo, vbo_candidates, uberon_candidates
    if os.name == "nt" and rmk.DLL_DIR.exists():
        os.add_dll_directory(str(rmk.DLL_DIR))
    import ladybug as lb
    import shutil
    FZ = yaml.safe_load((CONF / "cascade_frozen.yaml").read_text(encoding="utf-8"))
    T_F, M_F, K_F = FZ["T_fuzzy"], FZ["M_margin"], FZ["k"]
    assert (T_F, M_F, K_F) == (98, 0, K)
    integ = rmk.prerun_integrity()

    proc = psutil.Process()
    class Peak(threading.Thread):
        def __init__(s): super().__init__(daemon=True); s.peak, s.stop = 0, False
        def run(s):
            while not s.stop:
                s.peak = max(s.peak, proc.memory_info().rss); time.sleep(0.05)
    mon = Peak(); mon.start()
    tm = {}
    t_run = time.time()

    # ---- tahap 0: sampel subsampel (ingest pool dari parquet fase 1; tidak dihitung sebagai tahap 1-4)
    con = duckdb.connect()
    con.execute("SET threads=2")
    smp_all = con.execute(f"SELECT acc, taxid, species, sci, tissue, breed FROM read_parquet('{(WORK / 'pool_samples.parquet').as_posix()}') ORDER BY acc").fetchall()
    idx = np.sort(np.random.default_rng(seed).permutation(len(smp_all))[:n])
    smp = [smp_all[i] for i in idx]
    del smp_all
    qtls = rmk.load_qtl()
    replay = {}
    with open(rmk.REPLAY, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            replay[(r["species"], r["attribute"], r["raw_text"])] = r["parsed_id"]
    ph = set(rmk.PLACEHOLDERS)
    def sample_vals(breed, tissue):
        bv = []
        for v in (breed.split(" | ") if breed else []):
            v = v.strip()
            if v and v not in ph and v not in bv:
                bv.append(v)
        return bv, (tissue if tissue and tissue not in ph else None)

    # ---- unit unik (bagian awal tahap 1: ekstraksi nilai)
    t = time.time()
    units = set()
    for a, tid, sp, sci, ti, br in smp:
        bv, tv = sample_vals(br, ti)
        for v in bv:
            units.add((sp, "breed", v))
        if tv:
            units.add((sp, "tissue", tv))
    for q in qtls:
        for v in rmk.qtl_breed_values(q["breed"]):
            units.add((q["species"], "breed", v))
    units = sorted(units)
    vc, uc = vbo_candidates(parse_obo(rmk.F_VBO)), uberon_candidates(parse_obo(rmk.F_UBERON))
    tm["t1_ontologi_dan_unit_s"] = time.time() - t

    # ---- tahap 1 Exact
    t = time.time()
    exm, V = {}, {}
    for (sp, attr, raw) in units:
        if (attr, sp) not in exm:
            terms = vc[sp] if attr == "breed" else uc
            exm[(attr, sp)] = ExactMatcher(terms, attr, sp)
        st, ids, _ = exm[(attr, sp)].match(raw)
        V[(sp, attr, raw)] = {"exact": ids[0] if st == "match" else None, "f_id": None, "s1": 0.0, "s2": 0.0, "cands": []}
    tm["t1_exact_s"] = time.time() - t

    # ---- tahap 2 Fuzzy (+ kandidat top-k untuk LLM)
    t = time.time()
    fzm = {}
    for kk, d in V.items():
        if d["exact"] is not None:
            continue
        sp, attr, raw = kk
        if (attr, sp) not in fzm:
            terms = vc[sp] if attr == "breed" else uc
            fzm[(attr, sp)] = FuzzyMatcher(terms, attr, sp)
        fz = fzm[(attr, sp)]
        d["f_id"], d["s1"], d["s2"] = fz.top2(raw)
        d["cands"] = [(i, lab, sc) for i, lab, sc in fz.topk(raw, K)]
        d["fuzzy_ok"] = bool(d["f_id"]) and d["s1"] >= T_F and d["s1"] - d["s2"] >= M_F
    tm["t2_fuzzy_s"] = time.time() - t

    # ---- tahap 3 LLM replay
    t = time.time()
    mp, replay_miss, n_llm = {}, 0, 0
    for kk, d in V.items():
        sp, attr, raw = kk
        if d["exact"]:
            mp[kk] = ("exact", d["exact"], 100.0)
        elif d.get("fuzzy_ok"):
            mp[kk] = ("fuzzy", d["f_id"], d["s1"])
        elif d["cands"]:
            n_llm += 1
            if kk not in replay:
                replay_miss += 1
                mp[kk] = ("llm_none", "", None)
                continue
            p = replay[kk]
            ids = {i: sc for i, lab, sc in d["cands"]}
            mp[kk] = ("llm", p, ids[p]) if p not in (None, "NONE") and p in ids else ("llm_none", "", None)
        else:
            mp[kk] = ("tanpa_kandidat", "", None)
    tm["t3_llm_replay_s"] = time.time() - t

    # konsistensi dengan pemetaan fase 1 (run utama)
    with open(rmk.MAPPING_CSV, encoding="utf-8", newline="") as f:
        ref = {(r["species"], r["attribute"], r["raw_text"]): (r["stage"], r["id"]) for r in csv.DictReader(f)}
    beda = sum(1 for kk, v in mp.items() if ref.get(kk) != (v[0], v[1]))

    # ---- tahap 4 KG: tabel, parquet, COPY, linkage
    t = time.time()
    taxon = {sp: tid for tid, sp in rmk.TAXA.items()}
    Tb = defaultdict(list)
    Tb["sample"] = [(a, a, "ENA_nonFAANG", br, ti, sci) for a, tid, sp, sci, ti, br in smp]
    Tb["species"] = [(tid, rmk.SCI[sp]) for tid, sp in rmk.TAXA.items()]
    breeds = {}
    for sp, terms in vc.items():
        for tt in terms:
            breeds[tt["id"]] = tt["name"]
            Tb["breed_of"].append((tt["id"], taxon[sp]))
    Tb["standardbreed"] = sorted(breeds.items())
    Tb["tissue"] = [(tt["id"], tt["name"]) for tt in uc]
    hb, ht, osp = {}, {}, []
    for a, tid, sp, sci, ti, br in smp:
        osp.append((a, tid))
        bv, tv = sample_vals(br, ti)
        for v in bv:
            m = mp[(sp, "breed", v)]
            if m[1]:
                k = (a, m[1]); cand = (rmk.STAGE_RANK[m[0]], -float(m[2]))
                if k not in hb or cand < hb[k][0]:
                    hb[k] = (cand, m[0], float(m[2]))
        if tv:
            m = mp[(sp, "tissue", tv)]
            if m[1]:
                k = (a, m[1]); cand = (rmk.STAGE_RANK[m[0]], -float(m[2]))
                if k not in ht or cand < ht[k][0]:
                    ht[k] = (cand, m[0], float(m[2]))
    Tb["of_species"] = osp
    Tb["has_breed"] = [(a, i, v[1], v[2]) for (a, i), v in sorted(hb.items())]
    Tb["has_tissue"] = [(a, i, v[1], v[2]) for (a, i), v in sorted(ht.items())]
    traits, qrows, in_sp, rib, awt = {}, [], [], set(), set()
    for q in qtls:
        qid, sp = q["qtl_id"], q["species"]
        qrows.append((qid, "", "", q["breed"]))
        in_sp.append((qid, taxon[sp]))
        tids = []
        if q["vt"]:
            tids.append((q["vt"], q["vt"], "VT"))
        if q["lpt"]:
            tids.append((q["lpt"], q["lpt"], "LPT"))
        if not tids:
            tids.append((f"AQTL:{q['trait_id']}", q["trait"], "AQTL"))
        for tid_, lab, sch in tids:
            traits.setdefault(tid_, (tid_, lab, sch))
            awt.add((qid, tid_))
        for v in rmk.qtl_breed_values(q["breed"]):
            i = mp[(sp, "breed", v)][1]
            if i:
                rib.add((qid, i))
    Tb["trait"], Tb["qtl"], Tb["in_species"] = sorted(traits.values()), qrows, in_sp
    Tb["reported_in_breed"], Tb["associated_with"] = sorted(rib), sorted(awt)
    COLS = {"sample": ["sample_id VARCHAR", "accession VARCHAR", "source VARCHAR", "breed_raw VARCHAR", "tissue_raw VARCHAR", "species_raw VARCHAR"],
            "species": ["taxon_id BIGINT", "label VARCHAR"], "standardbreed": ["vbo_id VARCHAR", "label VARCHAR"],
            "tissue": ["uberon_id VARCHAR", "label VARCHAR"], "trait": ["trait_id VARCHAR", "label VARCHAR", "scheme VARCHAR"],
            "qtl": ["qtl_id VARCHAR", "trait_class VARCHAR", "trait_type VARCHAR", "breed_raw VARCHAR"],
            "has_breed": ["sample_id VARCHAR", "vbo_id VARCHAR", "stage VARCHAR", "score DOUBLE"],
            "has_tissue": ["sample_id VARCHAR", "uberon_id VARCHAR", "stage VARCHAR", "score DOUBLE"],
            "of_species": ["sample_id VARCHAR", "taxon_id BIGINT"], "breed_of": ["vbo_id VARCHAR", "taxon_id BIGINT"],
            "in_species": ["qtl_id VARCHAR", "taxon_id BIGINT"], "reported_in_breed": ["qtl_id VARCHAR", "vbo_id VARCHAR"],
            "associated_with": ["qtl_id VARCHAR", "trait_id VARCHAR"]}
    wdir = WORK / f"scale_{n}_{seed}"
    if wdir.exists():
        shutil.rmtree(wdir)
    wdir.mkdir(parents=True)
    import pyarrow as pa, pyarrow.parquet as pq
    PAT = {"VARCHAR": pa.string(), "BIGINT": pa.int64(), "DOUBLE": pa.float64()}
    for name, cols in COLS.items():
        names = [c.split()[0] for c in cols]
        types = [PAT[c.split()[1]] for c in cols]
        rows_ = Tb[name]
        tbl = pa.table({nm: pa.array([r[i] for r in rows_], type=ty) for i, (nm, ty) in enumerate(zip(names, types))})
        pq.write_table(tbl, str(wdir / (name + ".parquet")))
    tm["t4a_tabel_parquet_s"] = time.time() - t

    t = time.time()
    db = lb.Database(str(wdir / "kg_db"), buffer_pool_size=3 * 2**30, max_num_threads=2)
    conn = lb.Connection(db)
    conn.set_max_threads_for_exec(2)
    conn.set_query_timeout(120000)
    NODE = ["Sample(sample_id STRING PRIMARY KEY, accession STRING, source STRING, breed_raw STRING, tissue_raw STRING, species_raw STRING)",
            "Species(taxon_id INT64 PRIMARY KEY, label STRING)", "StandardBreed(vbo_id STRING PRIMARY KEY, label STRING)",
            "Tissue(uberon_id STRING PRIMARY KEY, label STRING)", "Trait(trait_id STRING PRIMARY KEY, label STRING, scheme STRING)",
            "QTL(qtl_id STRING PRIMARY KEY, trait_class STRING, trait_type STRING, breed_raw STRING)"]
    REL = ["HAS_BREED(FROM Sample TO StandardBreed, stage STRING, score DOUBLE)", "HAS_TISSUE(FROM Sample TO Tissue, stage STRING, score DOUBLE)",
           "OF_SPECIES(FROM Sample TO Species)", "BREED_OF(FROM StandardBreed TO Species)", "IN_SPECIES(FROM QTL TO Species)",
           "REPORTED_IN_BREED(FROM QTL TO StandardBreed)", "ASSOCIATED_WITH(FROM QTL TO Trait)"]
    for d_ in NODE:
        conn.execute("CREATE NODE TABLE " + d_)
    for d_ in REL:
        conn.execute("CREATE REL TABLE " + d_)
    for tbl, base in [("Sample", "sample"), ("Species", "species"), ("StandardBreed", "standardbreed"), ("Tissue", "tissue"), ("Trait", "trait"),
                      ("QTL", "qtl"), ("HAS_BREED", "has_breed"), ("HAS_TISSUE", "has_tissue"), ("OF_SPECIES", "of_species"), ("BREED_OF", "breed_of"),
                      ("IN_SPECIES", "in_species"), ("REPORTED_IN_BREED", "reported_in_breed"), ("ASSOCIATED_WITH", "associated_with")]:
        conn.execute(f"COPY {tbl} FROM '{(wdir / (base + '.parquet')).as_posix()}'")
    tm["t4b_copy_ladybug_s"] = time.time() - t

    t = time.time()
    rows_of = lambda r: (r[-1] if isinstance(r, list) else r).get_all()
    ids = [x[0] for x in rows_of(conn.execute("MATCH (b:StandardBreed)<-[:REPORTED_IN_BREED]-(:QTL)-[:ASSOCIATED_WITH]->(:Trait) RETURN DISTINCT b.vbo_id"))]
    lit = "[" + ",".join(f"'{i}'" for i in ids) + "]"
    linked_cy = rows_of(conn.execute(f"MATCH (s:Sample {{source:'ENA_nonFAANG'}})-[:HAS_BREED]->(b:StandardBreed) WHERE b.vbo_id IN {lit} RETURN count(DISTINCT s)"))[0][0]
    n_node = {l: rows_of(conn.execute(f"MATCH (x:{l}) RETURN count(x)"))[0][0] for l in ("Sample", "QTL", "StandardBreed")}
    tm["t4c_linkage_cypher_s"] = time.time() - t
    qids = set(ids)
    linked_py = len({a for (a, i) in hb if i in qids})
    del conn, db
    shutil.rmtree(wdir, ignore_errors=True)

    mon.stop = True
    time.sleep(0.1)
    tm["tahap1_s"] = tm["t1_ontologi_dan_unit_s"] + tm["t1_exact_s"]
    tm["tahap2_s"] = tm["t2_fuzzy_s"]
    tm["tahap3_s"] = tm["t3_llm_replay_s"]
    tm["tahap4_s"] = tm["t4a_tabel_parquet_s"] + tm["t4b_copy_ladybug_s"] + tm["t4c_linkage_cypher_s"]
    tm["total_tahap1_4_s"] = tm["tahap1_s"] + tm["tahap2_s"] + tm["tahap3_s"] + tm["tahap4_s"]
    return {"n": n, "seed": seed, "waktu": {k: round(v, 3) for k, v in tm.items()}, "wall_proses_s": round(time.time() - t_run, 2),
            "peak_rss_MiB": round(mon.peak / 2**20, 1), "n_unit": len(V), "n_unit_llm_replay": n_llm, "replay_miss": replay_miss,
            "unit_beda_dari_pemetaan_fase1": beda, "simpul": n_node, "n_has_breed": len(hb),
            "sampel_tertaut_cypher": linked_cy, "sampel_tertaut_python": linked_py, "linkage_cocok": linked_cy == linked_py,
            "integritas_beku_ok": all(v["sama_dengan_beku"] for v in integ.values()),
            "python": platform.python_version(), "tanggal": time.strftime("%Y-%m-%d %H:%M:%S")}


def aggregate():
    import numpy as np
    runs = [json.loads(l) for l in OUT_RUNS.read_text(encoding="utf-8").splitlines() if l.strip()]
    by = defaultdict(list)
    for r in runs:
        by[r["n"]].append(r)
    rows = []
    for n in sorted(by):
        rs = by[n]
        tt = [r["waktu"]["total_tahap1_4_s"] for r in rs]
        rows.append({"n": n, "ulangan": len(rs), "waktu_total_mean_s": round(statistics.mean(tt), 2),
                     "waktu_total_sd_s": round(statistics.stdev(tt), 2) if len(tt) > 1 else 0.0,
                     "waktu_per_tahap_mean_s": {k: round(statistics.mean(r["waktu"][k] for r in rs), 2) for k in ("tahap1_s", "tahap2_s", "tahap3_s", "tahap4_s")},
                     "peak_rss_max_MiB": max(r["peak_rss_MiB"] for r in rs), "peak_rss_mean_MiB": round(statistics.mean(r["peak_rss_MiB"] for r in rs), 1),
                     "replay_miss": sum(r["replay_miss"] for r in rs), "linkage_cocok": all(r["linkage_cocok"] for r in rs),
                     "unit_beda_dari_pemetaan_fase1": sum(r["unit_beda_dari_pemetaan_fase1"] for r in rs)})
    x = np.array([r["n"] for r in runs], float)
    y = np.array([r["waktu"]["total_tahap1_4_s"] for r in runs], float)
    slope, icpt = np.polyfit(x, y, 1)
    ss_res = float(((y - (slope * x + icpt)) ** 2).sum()); ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot else 1.0
    xm = np.array([r["n"] for r in rows], float); ym = np.array([r["waktu_total_mean_s"] for r in rows], float)
    s2, i2 = np.polyfit(xm, ym, 1)
    r2m = 1 - float(((ym - (s2 * xm + i2)) ** 2).sum()) / float(((ym - ym.mean()) ** 2).sum()) if len(set(ym)) > 1 else 1.0
    big = max(by)
    peak_big = max(r["peak_rss_MiB"] for r in by[big])
    ok = {"r2_ge_0.95": r2 >= R2_MIN, "peak_ram_50k_le_8GiB": peak_big / 1024 <= RAM_LIMIT_GIB}
    out = {"eksperimen": "exp:main-scale-curve", "ukuran": SIZES, "seed": SEEDS, "regresi_semua_run": {"slope_s_per_rekaman": slope, "intersep_s": icpt, "r2": r2, "n_titik": len(runs)},
           "regresi_rata_rata_per_ukuran": {"slope_s_per_rekaman": float(s2), "intersep_s": float(i2), "r2": r2m},
           "per_ukuran": rows, "peak_rss_ukuran_terbesar_MiB": peak_big, "ukuran_terbesar": big,
           "kriteria_03": {"r2_min": R2_MIN, "ram_maks_GiB": RAM_LIMIT_GIB, **ok, "komponen_H2_kurva_skala_terpenuhi": all(ok.values())},
           "perangkat": {"python": platform.python_version(), "platform": platform.platform(), "cpu_logis": os.cpu_count()},
           "catatan": ["LLM mode replay (tanpa latensi jaringan); latensi LLM dilaporkan dari Gold",
                       "tiap run di subproses baru: Peak RAM = RSS puncak proses termasuk interpreter, pool termuat, ontologi, QTL, DB LadybugDB (buffer 3 GiB, 2 thread)",
                       "sisi QTL (265.967 QTL) dimuat penuh di semua ukuran: komponen waktu/RAM konstan (masuk intersep)",
                       "ingest pool dari parquet fase 1 tidak dihitung dalam waktu tahap 1-4",
                       "dijalankan di laptop dengan batas CPU/RAM (bukan Colab); angka waktu absolut tidak dapat dibandingkan lintas mesin"]}
    OUT_JSON.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    md = ["# Kurva skala (langkah 6)", "", f"Regresi linear waktu total tahap 1-4 vs rekaman: R² = {r2:.4f} (semua {len(runs)} run), R² rata-rata per ukuran = {r2m:.4f}; "
          f"kemiringan {slope*1000:.3f} ms/rekaman, intersep {icpt:.1f} s.", "",
          f"Peak RAM {big:,} rekaman: {peak_big:.0f} MiB ({peak_big/1024:.2f} GiB), batas {RAM_LIMIT_GIB:.0f} GiB.", "",
          f"Kriteria 03: R² ≥ {R2_MIN} -> {ok['r2_ge_0.95']}; Peak RAM ≤ {RAM_LIMIT_GIB:.0f} GiB -> {ok['peak_ram_50k_le_8GiB']}; komponen kurva skala H2: **{'TERPENUHI' if all(ok.values()) else 'TIDAK TERPENUHI'}**.", "",
          "| Rekaman | Ulangan | Waktu total mean (s) | SD | Tahap 1 | Tahap 2 | Tahap 3 | Tahap 4 | Peak RSS maks (MiB) | Linkage cocok | Replay miss |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        w = r["waktu_per_tahap_mean_s"]
        md.append(f"| {r['n']:,} | {r['ulangan']} | {r['waktu_total_mean_s']} | {r['waktu_total_sd_s']} | {w['tahap1_s']} | {w['tahap2_s']} | {w['tahap3_s']} | {w['tahap4_s']} | {r['peak_rss_max_MiB']} | {r['linkage_cocok']} | {r['replay_miss']} |")
    md += ["", "Catatan:"] + [f"- {c}" for c in out["catatan"]]
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md), flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", nargs=2, type=int, metavar=("N", "SEED"), help="satu run (dipakai subproses)")
    ap.add_argument("--sizes", nargs="*", type=int, default=SIZES)
    ap.add_argument("--seeds", nargs="*", type=int, default=SEEDS)
    ap.add_argument("--cooldown", type=int, default=20, help="detik jeda antar run (laptop)")
    ap.add_argument("--aggregate", action="store_true")
    a = ap.parse_args()
    if a.run:
        print("RESULT " + json.dumps(run_one(*a.run), ensure_ascii=False), flush=True)
        return
    if not a.aggregate:
        done = set()
        if OUT_RUNS.exists():
            done = {(r["n"], r["seed"]) for r in (json.loads(l) for l in OUT_RUNS.read_text(encoding="utf-8").splitlines() if l.strip())}
        for n in a.sizes:
            for sd in a.seeds:
                if (n, sd) in done:
                    print(f"lewati {n} seed {sd} (sudah ada)", flush=True)
                    continue
                print(f"== run N={n} seed={sd}", flush=True)
                p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--run", str(n), str(sd)], capture_output=True, text=True, cwd=str(ROOT.parent))
                line = [l for l in p.stdout.splitlines() if l.startswith("RESULT ")]
                if p.returncode != 0 or not line:
                    raise SystemExit(f"run N={n} seed={sd} gagal rc={p.returncode}\n{p.stderr[-1500:]}\n{p.stdout[-500:]}")
                r = json.loads(line[0][7:])
                with open(OUT_RUNS, "a", encoding="utf-8") as f:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                print(f"   total {r['waktu']['total_tahap1_4_s']:.1f}s peak {r['peak_rss_MiB']} MiB linkage_cocok={r['linkage_cocok']} replay_miss={r['replay_miss']} beda_fase1={r['unit_beda_dari_pemetaan_fase1']}", flush=True)
                time.sleep(a.cooldown)
    aggregate()


if __name__ == "__main__":
    main()
