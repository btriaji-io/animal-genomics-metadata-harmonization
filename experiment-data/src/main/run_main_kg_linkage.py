"""Langkah 5: harmonisasi cascade BEKU pada pool ENA non-FAANG + breed QTL FAANGMine, materialisasi KG di LadybugDB,
audit Cypher, dan linkage RQ3/H3 (03 Bagian 1, 6.3, 7, 8.1 H3, Bagian 14 butir 4, 10, 13).

Dua fase (dua interpreter karena wheel ladybug hidup di venv terpisah; semuanya satu skrip):
  python experiment-data/src/main/run_main_kg_linkage.py                 # fase harmonize (python sistem) lalu fase kg (venv ladybug)
  python experiment-data/src/main/run_main_kg_linkage.py --phase harmonize
  .venv-ladybug/Scripts/python.exe experiment-data/src/main/run_main_kg_linkage.py --phase kg
Di Colab/Linux: pip install ladybug==0.23.1 duckdb numpy pyarrow rapidfuzz requests pyyaml psutil, lalu jalankan tanpa --phase
(subprocess otomatis memakai interpreter yang sama bila .venv-ladybug tidak ada; DLL OpenSSL hanya dipakai di Windows).

Cascade BEKU (config/cascade_frozen.yaml): tidak ada penyetelan. Unit = nilai unik (spesies, atribut, teks mentah lowercase+trim).
Seed: bootstrap 2026 (10.000 resample), pengacakan urutan kandidat LLM 42 (cascade/llm.py).
Tidak membaca Gold berlabel atau Silver test."""
import argparse, csv, hashlib, json, math, os, platform, subprocess, sys, threading, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROJ = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))
PROC, CONF, RAW = ROOT / "processed", ROOT / "config", ROOT / "raw"
WORK = PROC / "main_kg_work"
CALLS = PROC / "main_kg_calls.jsonl"
REPLAY = RAW / "openrouter" / "main_replay_cache.jsonl"
MAPPING_CSV = PROC / "main_kg_mapping.csv"
UNITS_JSON = WORK / "units_summary.json"
OUT_JSON, OUT_MD = PROC / "main_kg_linkage.json", PROC / "main_kg_linkage.md"
F_VBO = RAW / "ontology" / "vbo-2026-11-17.obo"
F_UBERON = RAW / "ontology" / "uberon-2026-11-05-basic.obo"
VENV_LB = ROOT / ".venv-ladybug" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
DLL_DIR = ROOT / ".venv-ladybug" / "dll_openssl"
TAXA = {9913: "sapi", 9823: "babi", 9031: "ayam", 9940: "domba", 9925: "kambing", 9796: "kuda"}
QTL_CODE = {"BT": "sapi", "SS": "babi", "GG": "ayam", "OA": "domba", "EC": "kuda", "CH": "kambing"}
SCI = {"sapi": "Bos taurus", "babi": "Sus scrofa", "ayam": "Gallus gallus", "domba": "Ovis aries", "kambing": "Capra hircus", "kuda": "Equus caballus"}
PLACEHOLDERS = ["missing", "not collected", "not applicable", "na", "n/a", "n.a.", "unknown", "-", "--", "not provided",
                "not available", "not determined", "not specified", "none", "null", "nd", "unspecified", "?",
                "restricted access", "not known", "unk"]
CSV_OPTS = "delim='\\t', header=true, quote='', escape='', all_varchar=true, compression='gzip', strict_mode=false"
BOOT_SEED, N_BOOT, H3_PP, ALPHA = 2026, 10000, 10.0, 0.05
STAGE_RANK = {"exact": 0, "fuzzy": 1, "llm": 2}
SCHEME_BIT = {"VT": 1, "LPT": 2, "AQTL": 4}
WORKERS = 8


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sha_s(s): return hashlib.sha256(s.encode()).hexdigest()
def rel(p): return str(Path(p).relative_to(ROOT)).replace("\\", "/")


# =====================================================================================================  FASE 1: HARMONISASI
def load_pool_samples():
    """Pool ENA non-FAANG seperti pilot g1/f (kriteria FAANG gabungan, placeholder dikecualikan).
    -> list sampel dict(acc, taxid, sci, tissue, breed) dan n pool menurut definisi SQL asli."""
    import duckdb
    con = duckdb.connect(":memory:")
    con.execute("SET threads=1")
    con.execute("CREATE TABLE ena(taxid INT, acc VARCHAR, sci VARCHAR, tissue VARCHAR, datahub VARCHAR)")
    for t in TAXA:
        p = RAW / "ena" / f"{t}.tsv.gz"
        con.execute(f"INSERT INTO ena SELECT {t}, sample_accession, scientific_name, tissue_type, datahub FROM read_csv('{p.as_posix()}', {CSV_OPTS})")
    po, ps = RAW / "faang" / "organism.ids.tsv.gz", RAW / "faang" / "specimen.ids.tsv.gz"
    con.execute(f"""CREATE TABLE fid AS SELECT DISTINCT id FROM (SELECT biosample_id id FROM read_csv('{po.as_posix()}', {CSV_OPTS})
        UNION ALL SELECT biosample_id FROM read_csv('{ps.as_posix()}', {CSV_OPTS}))""")
    con.execute("CREATE TABLE bsraw(accession VARCHAR, key VARCHAR, breed_raw VARCHAR[])")
    for p in sorted((RAW / "biosamples").glob("breed_*.jsonl.gz")):
        con.execute(f"INSERT INTO bsraw SELECT accession, key, breed_raw FROM read_json('{p.as_posix()}', format='newline_delimited', compression='gzip', columns={{accession:'VARCHAR', taxId:'BIGINT', key:'VARCHAR', query_organism:'VARCHAR', breed_raw:'VARCHAR[]', organism_raw:'VARCHAR[]'}})")
    con.execute("""CREATE TABLE bs AS SELECT accession, list_sort(list_distinct(flatten(list(breed_raw)))) arr, key FROM bsraw GROUP BY accession, key""")
    con.execute("""CREATE TABLE bsa AS SELECT accession,
        any_value(lower(trim(array_to_string(list_sort(list_distinct(list_transform(list_filter(arr, lambda x: x IS NOT NULL), lambda x: trim(x)))), ' | ')))) FILTER (WHERE key='breed') b1,
        any_value(lower(trim(array_to_string(list_sort(list_distinct(list_transform(list_filter(arr, lambda x: x IS NOT NULL), lambda x: trim(x)))), ' | ')))) FILTER (WHERE key='Breed') b2
        FROM bs GROUP BY accession""")
    con.execute("CREATE TABLE bsb AS SELECT accession, coalesce(nullif(b1,''), b2) breed FROM bsa")
    con.execute("""CREATE TABLE e AS SELECT taxid, acc, any_value(sci) sci, any_value(lower(trim(tissue))) tissue, any_value(datahub) datahub
        FROM ena WHERE acc IS NOT NULL AND acc<>'' GROUP BY taxid, acc""")
    con.execute("""CREATE TABLE nf AS SELECT e.taxid, e.acc, e.sci, e.tissue, bsb.breed FROM e LEFT JOIN fid ON e.acc=fid.id LEFT JOIN bsb ON e.acc=bsb.accession
        WHERE fid.id IS NULL AND coalesce(e.datahub,'')<>'dcc_faang'""")
    ph = ",".join("'%s'" % x for x in PLACEHOLDERS)
    rows = con.execute(f"""SELECT taxid, acc, coalesce(sci,''), coalesce(tissue,''), coalesce(breed,'') FROM nf
        WHERE (coalesce(breed,'')<>'' AND breed NOT IN ({ph})) OR (coalesce(tissue,'')<>'' AND tissue NOT IN ({ph})) ORDER BY acc""").fetchall()
    n_nonfaang = con.execute("SELECT count(*) FROM nf").fetchone()[0]
    return [dict(taxid=r[0], acc=r[1], sci=r[2], tissue=r[3], breed=r[4]) for r in rows], n_nonfaang


def sample_values(s):
    """-> (daftar nilai breed valid unik per sampel, nilai tissue valid atau None)."""
    ph = set(PLACEHOLDERS)
    bv = []
    if s["breed"]:
        for v in s["breed"].split(" | "):
            v = v.strip()
            if v and v not in ph and v not in bv:
                bv.append(v)
    tv = s["tissue"] if s["tissue"] and s["tissue"] not in ph else None
    return bv, tv


def load_qtl():
    """-> list dict(qtl_id, species, trait, trait_id, breed, vt, lpt, cmo, organism)"""
    out = []
    for code, sp in QTL_CODE.items():
        with open(RAW / "animalqtldb" / f"faangmine_qtl_{code}.tsv", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                r["species"] = sp
                out.append(r)
    return out


def qtl_breed_values(field):
    return sorted({x.strip().lower() for x in (field or "").split(",") if x.strip()})


def prerun_integrity():
    """Pastikan cascade + config beku identik dengan yang dibekukan sebelum Silver test (sha di versions_main_silver.yaml)."""
    import yaml
    old = yaml.safe_load((CONF / "versions_main_silver.yaml").read_text(encoding="utf-8"))["pra_run"]["sha256_semua_berkas_beku"]
    files = ["config/cascade_frozen.yaml", "raw/ontology/vbo-2026-11-17.obo", "raw/ontology/uberon-2026-11-05-basic.obo",
             "src/cascade/exact.py", "src/cascade/fuzzy.py", "src/cascade/llm.py", "src/cascade/normalize.py",
             "src/cascade/ontology_loader.py", "src/cascade/abbreviations_v1.json"]
    res = {f: {"sha256": sha_file(ROOT / f), "sama_dengan_beku": sha_file(ROOT / f) == old[f]} for f in files}
    if not all(v["sama_dengan_beku"] for v in res.values()):
        raise SystemExit("BERHENTI: berkas cascade/config/ontologi berbeda dari versi beku: " + str([f for f, v in res.items() if not v["sama_dengan_beku"]]))
    return res


class Logger:
    def __init__(self, path):
        self.path, self.lock, self.cache = path, threading.Lock(), {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    self.cache[(r["species"], r["attribute"], r["term"])] = r

    def add(self, rec):
        with self.lock:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self.cache[(rec["species"], rec["attribute"], rec["term"])] = rec


_STAGE_CACHE = {}


def _stage12_chunk(args):
    """Pekerja proses: Exact + top2 Fuzzy + kandidat top-k untuk satu potongan unit (satu atribut, satu spesies)."""
    (attr, sp), K, keys = args
    from cascade.exact import ExactMatcher
    from cascade.fuzzy import FuzzyMatcher
    from cascade.ontology_loader import parse_obo, vbo_candidates, uberon_candidates
    if "vc" not in _STAGE_CACHE:
        _STAGE_CACHE["vc"], _STAGE_CACHE["uc"] = vbo_candidates(parse_obo(F_VBO)), uberon_candidates(parse_obo(F_UBERON))
    if (attr, sp) not in _STAGE_CACHE:
        terms = _STAGE_CACHE["vc"][sp] if attr == "breed" else _STAGE_CACHE["uc"]
        _STAGE_CACHE[(attr, sp)] = (ExactMatcher(terms, attr, sp), FuzzyMatcher(terms, attr, sp))
    ex, fz = _STAGE_CACHE[(attr, sp)]
    out = {}
    for kk in keys:
        raw = kk[2]
        st, ids, _ = ex.match(raw)
        d = {"species": sp, "attribute": attr, "raw": raw, "exact": ids[0] if st == "match" else None, "exact_status": st,
             "f_id": None, "s1": 0.0, "s2": 0.0, "cands": []}
        if d["exact"] is None:
            d["f_id"], d["s1"], d["s2"] = fz.top2(raw)
            d["cands"] = [(i, lab, sc) for i, lab, sc in fz.topk(raw, K)]
        out[kk] = d
    return out


def harmonize():
    import numpy as np
    import rapidfuzz, yaml, requests
    from cascade.exact import ExactMatcher
    from cascade.fuzzy import FuzzyMatcher
    from cascade.ontology_loader import parse_obo, vbo_candidates, uberon_candidates
    from cascade import llm
    t_all = time.time()
    WORK.mkdir(parents=True, exist_ok=True)
    integ = prerun_integrity()
    FROZEN = yaml.safe_load((CONF / "cascade_frozen.yaml").read_text(encoding="utf-8"))
    T, M, K, PROMPT = FROZEN["T_fuzzy"], FROZEN["M_margin"], FROZEN["k"], FROZEN["prompt_id"]
    assert (T, M, K, PROMPT) == (98, 0, 5, "P1")
    assert llm.SYSTEMS[PROMPT] == FROZEN["prompt_sistem"] and llm.MODEL_UTAMA == FROZEN["model"] and FROZEN["provider_pin"] == llm.PROVIDER_PIN
    llm.load_dotenv(PROJ)
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit("OPENROUTER_API_KEY tidak ada")

    t0 = time.time()
    samples, n_nonfaang = load_pool_samples()
    qtls = load_qtl()
    print(f"pool {len(samples)} sampel (non-FAANG {n_nonfaang}); QTL {len(qtls)}; {time.time()-t0:.1f}s", flush=True)
    # unit nilai unik
    units = {}   # (sp, attr, raw) -> {n_pool, n_qtl}
    n_breed_multi = 0
    for s in samples:
        sp = TAXA[s["taxid"]]
        bv, tv = sample_values(s)
        n_breed_multi += len(bv) > 1
        for v in bv:
            units.setdefault((sp, "breed", v), {"n_pool": 0, "n_qtl": 0})["n_pool"] += 1
        if tv:
            units.setdefault((sp, "tissue", tv), {"n_pool": 0, "n_qtl": 0})["n_pool"] += 1
    n_pool_units = len(units)
    pool_units_only = dict(units)
    qtl_units = Counter()
    for q in qtls:
        for v in qtl_breed_values(q["breed"]):
            units.setdefault((q["species"], "breed", v), {"n_pool": 0, "n_qtl": 0})["n_qtl"] += 1
            qtl_units[(q["species"], v)] += 1
    n_qtl_units = len(qtl_units)
    both = sum(1 for k, v in units.items() if v["n_pool"] and v["n_qtl"])
    print(f"unit unik: pool {n_pool_units}, qtl-breed {n_qtl_units}, gabungan {len(units)} (irisan {both})", flush=True)

    vc, uc = vbo_candidates(parse_obo(F_VBO)), uberon_candidates(parse_obo(F_UBERON))
    # tahap 1-2 (Exact, Fuzzy) dan kandidat LLM; dibagi per (atribut, spesies) ke proses paralel (hasil deterministik)
    t1 = time.time()
    groups = defaultdict(list)
    for kk in sorted(units):
        groups[(kk[1], kk[0])].append(kk)
    chunks = []
    for g, ks in groups.items():
        for i in range(0, len(ks), 400):
            chunks.append((g, K, ks[i:i + 400]))
    from concurrent.futures import ProcessPoolExecutor
    V = {}
    with ProcessPoolExecutor(min(8, os.cpu_count() or 2)) as pe:
        for n_done, res_ in enumerate(pe.map(_stage12_chunk, chunks)):
            V.update(res_)
            if n_done % 5 == 0:
                print(f"  tahap 1-2: chunk {n_done+1}/{len(chunks)} {time.time()-t1:.0f}s", flush=True)
    for kk, d in V.items():
        d["fuzzy_ok"] = d["exact"] is None and bool(d["f_id"]) and d["s1"] >= T and d["s1"] - d["s2"] >= M
        d["pid"] = "KG-" + sha_s("|".join(kk))[:12]
    t_stage12 = time.time() - t1
    llm_units = [k for k, d in V.items() if d["exact"] is None and not d["fuzzy_ok"] and d["cands"]]
    nocand = [k for k, d in V.items() if d["exact"] is None and not d["fuzzy_ok"] and not d["cands"]]
    print(f"tahap 1-2 {t_stage12:.1f}s; exact {sum(1 for d in V.values() if d['exact'])}; fuzzy {sum(1 for d in V.values() if d['fuzzy_ok'])}; "
          f"ke LLM {len(llm_units)}; tanpa kandidat {len(nocand)}", flush=True)

    # tahap 3 LLM (cache JSONL, resume)
    log = Logger(CALLS)
    errors, abort = [], threading.Event()
    def job(kk):
        if abort.is_set() or (kk[0], kk[1], kk[2]) in log.cache:
            return
        d = V[kk]
        cands = [(i, lab) for i, lab, _ in d["cands"]]
        msgs = llm.build_messages(d["pid"], d["species"], d["attribute"], d["raw"], cands, K, PROMPT)
        resp, lat, retry, err = llm.call_llm(msgs, [c[0] for c in cands], key)
        if resp is None:
            errors.append(f"{kk}: {err}")
            abort.set()
            return
        if resp.get("provider") != "DeepInfra":
            errors.append(f"provider bukan DeepInfra: {resp.get('provider')} pada {kk}")
            abort.set()
            return
        raw = resp["choices"][0]["message"].get("content") or ""
        u = resp.get("usage") or {}
        try:
            parsed = json.loads(raw).get("id")
        except Exception:
            parsed = None
        log.add({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "system": "B3-KG", "model": llm.MODEL_UTAMA,
                 "provider": resp.get("provider"), "model_resp": resp.get("model"), "pair_id": d["pid"], "term": d["raw"],
                 "species": d["species"], "attribute": d["attribute"], "k": K, "prompt": PROMPT, "cand_ids": [c[0] for c in cands],
                 "prompt_hash": sha_s(json.dumps(msgs, sort_keys=True, ensure_ascii=False)),
                 "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                 "latency_s": round(lat, 3), "raw_response": raw, "parsed_id": parsed, "retry": retry,
                 "cost_usd": u.get("cost") or 0.0, "finish_reason": resp["choices"][0].get("finish_reason")})

    todo = [k for k in llm_units if k not in log.cache]
    print(f"panggilan LLM: tersisa {len(todo)} dari {len(llm_units)} (cache {len(llm_units)-len(todo)})", flush=True)
    t2 = time.time()
    done = [0]
    def job2(kk):
        job(kk)
        done[0] += 1
        if done[0] % 500 == 0:
            print(f"  {done[0]}/{len(todo)} {time.time()-t2:.0f}s", flush=True)
    # panggilan pertama sendirian: gerbang provider (BERHENTI bila DeepInfra fp8 tidak tersedia)
    if todo:
        job(todo[0])
        if errors:
            raise SystemExit("BERHENTI (jangan ganti model/provider diam-diam; lapor peneliti): " + errors[0])
        with ThreadPoolExecutor(WORKERS) as ex_:
            list(ex_.map(job2, todo[1:]))
        if errors:
            raise SystemExit("BERHENTI (jangan ganti model/provider diam-diam; lapor peneliti): " + errors[0] + f" (+{len(errors)-1})")
    t_llm = time.time() - t2

    # keputusan per unit
    LABELS = {"breed": {t["id"]: t["name"] for ts in vc.values() for t in ts}, "tissue": {t["id"]: t["name"] for t in uc}}
    mapping = []
    for kk, d in V.items():
        stage, pid, score, label = None, None, None, ""
        if d["exact"]:
            stage, pid, score = "exact", d["exact"], 100.0
        elif d["fuzzy_ok"]:
            stage, pid, score = "fuzzy", d["f_id"], d["s1"]
        elif kk in log.cache:
            r = log.cache[kk]
            ids = {c[0]: sc for c, sc in [((i, lab), s) for i, lab, s in d["cands"]]}
            p = r["parsed_id"]
            if p not in (None, "NONE") and p in ids:
                stage, pid, score = "llm", p, ids[p]
            else:
                stage = "llm_none"
        else:
            stage = "tanpa_kandidat"
        lab = LABELS["breed" if d["attribute"] == "breed" else "tissue"]
        mapping.append({"species": d["species"], "attribute": d["attribute"], "raw_text": d["raw"],
                        "n_pool": units[kk]["n_pool"], "n_qtl": units[kk]["n_qtl"], "stage": stage, "id": pid or "",
                        "label": lab.get(pid, "") if pid else "", "score": "" if score is None else round(float(score), 2),
                        "n_cands": len(d["cands"]), "exact_status": d["exact_status"]})
    with open(MAPPING_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(mapping[0]))
        w.writeheader()
        w.writerows(mapping)

    # cache replay ringkas (langkah 6): satu baris per unit yang dipanggil ke LLM, urut tetap
    with open(REPLAY, "w", encoding="utf-8") as f:
        for kk in sorted(log.cache):
            r = log.cache[kk]
            f.write(json.dumps({"species": r["species"], "attribute": r["attribute"], "raw_text": r["term"], "cand_ids": r["cand_ids"],
                                "parsed_id": r["parsed_id"], "raw_response": r["raw_response"], "prompt_hash": r["prompt_hash"],
                                "prompt_tokens": r["prompt_tokens"], "completion_tokens": r["completion_tokens"], "latency_s": r["latency_s"],
                                "provider": r["provider"], "model": r["model"], "k": r["k"], "prompt": r["prompt"]}, ensure_ascii=False) + "\n")

    recs = list(log.cache.values())
    lat = sorted(r["latency_s"] for r in recs)
    pct = lambda q: float(np.percentile(lat, q)) if lat else None
    cost = {"calls": len(recs), "retries": sum(r["retry"] for r in recs), "prompt_tokens": sum(r["prompt_tokens"] or 0 for r in recs),
            "completion_tokens": sum(r["completion_tokens"] or 0 for r in recs), "cost_usd": round(sum(r["cost_usd"] for r in recs), 6),
            "latency_p50_s": pct(50), "latency_p95_s": pct(95), "providers": dict(Counter(r["provider"] for r in recs)),
            "models": dict(Counter(r["model"] for r in recs)), "finish": dict(Counter(r["finish_reason"] for r in recs))}
    stage_cnt = Counter((m["attribute"], m["stage"]) for m in mapping)
    stage_pool = Counter()
    for m in mapping:
        stage_pool[(m["attribute"], m["stage"])] += m["n_pool"]
    summ = {
        "n_unik_pool": n_pool_units, "n_unik_pool_breed": sum(1 for k in pool_units_only if k[1] == "breed"),
        "n_unik_pool_tissue": sum(1 for k in pool_units_only if k[1] == "tissue"),
        "n_unik_qtl_breed": n_qtl_units, "n_unik_qtl_breed_juga_di_pool": sum(1 for k, v in units.items() if v["n_qtl"] and v["n_pool"]),
        "n_unik_gabungan": len(units), "n_sampel_pool": len(samples), "n_non_faang": n_nonfaang,
        "n_sampel_breed_multinilai": n_breed_multi, "n_qtl": len(qtls),
        "n_tahap": {f"{a}|{s}": c for (a, s), c in sorted(stage_cnt.items())},
        "n_rekaman_nilai_per_tahap": {f"{a}|{s}": c for (a, s), c in sorted(stage_pool.items())},
        "n_panggilan_llm_dibutuhkan": len(llm_units), "n_tanpa_kandidat": len(nocand),
        "n_fuzzy_diterima": sum(1 for d in V.values() if d["fuzzy_ok"]), "n_exact": sum(1 for d in V.values() if d["exact"]),
        "n_exact_ambigu": sum(1 for d in V.values() if d["exact_status"] == "ambiguous"),
        "biaya": cost, "waktu_tahap12_s": round(t_stage12, 1), "waktu_llm_sesi_ini_s": round(t_llm, 1),
        "waktu_total_fase1_s": round(time.time() - t_all, 1),
        "integritas_beku": integ,
        "config_beku": {"T_fuzzy": T, "M_margin": M, "k": K, "prompt": PROMPT, "model": llm.MODEL_UTAMA, "provider_pin": llm.PROVIDER_PIN},
        "versi": {"python": platform.python_version(), "rapidfuzz": rapidfuzz.__version__, "numpy": np.__version__, "requests": requests.__version__},
        "sha256": {rel(MAPPING_CSV): sha_file(MAPPING_CSV), rel(CALLS): sha_file(CALLS), rel(REPLAY): sha_file(REPLAY)},
        "catatan": ["unit tanpa kandidat (teks ternormalisasi kosong) tidak dipanggil ke LLM: satu-satunya jawaban sah adalah NONE",
                    "breed QTL di-lowercase + trim agar unit bersama dengan pool (cache LLM dipakai bersama)"],
    }
    UNITS_JSON.write_text(json.dumps(summ, indent=1, ensure_ascii=False), encoding="utf-8")
    # simpan pool sampel dan QTL ke parquet untuk fase kg
    import duckdb
    con = duckdb.connect()
    con.execute("CREATE TABLE s(acc VARCHAR, taxid BIGINT, species VARCHAR, sci VARCHAR, tissue VARCHAR, breed VARCHAR)")
    con.executemany("INSERT INTO s VALUES (?,?,?,?,?,?)", [(s["acc"], s["taxid"], TAXA[s["taxid"]], s["sci"], s["tissue"], s["breed"]) for s in samples])
    con.execute(f"COPY s TO '{(WORK / 'pool_samples.parquet').as_posix()}' (FORMAT PARQUET)")
    # versi (provenans)
    ver = {"eksperimen": "exp:main-kg-linkage", "dibangkitkan_oleh": "src/main/run_main_kg_linkage.py", "tanggal": time.strftime("%Y-%m-%d"),
           "seed": {"bootstrap": BOOT_SEED, "n_bootstrap": N_BOOT, "urutan_kandidat_llm": llm.SEED}, "versi": summ["versi"],
           "config_beku": summ["config_beku"], "integritas_beku": integ,
           "input": {rel(p): sha_file(p) for p in sorted((RAW / "animalqtldb").glob("faangmine_qtl_*.tsv")) + sorted((RAW / "ena").glob("*.tsv.gz"))
                     + sorted((RAW / "biosamples").glob("breed_*.jsonl.gz")) + sorted((RAW / "faang").glob("*ids.tsv.gz")) + [F_VBO, F_UBERON]},
           "keluaran_fase1": summ["sha256"]}
    (CONF / "versions_main_kg.yaml").write_text(yaml.safe_dump(ver, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(json.dumps({k: summ[k] for k in ("n_unik_pool", "n_unik_qtl_breed", "n_unik_gabungan", "n_exact", "n_fuzzy_diterima", "n_panggilan_llm_dibutuhkan", "biaya")}, indent=1), flush=True)


# =====================================================================================================  FASE 2: KG + AUDIT + LINKAGE
def mcnemar_p(b, c):
    n = b + c
    if n == 0:
        return 1.0, "eksak"
    if n < 25:
        k = min(b, c)
        return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n), "eksak"
    chi = (abs(b - c) - 1) ** 2 / n
    return math.erfc(math.sqrt(chi / 2)), "chi2"


def paired_stats(a, b, rng):
    """a, b: bool array per sampel (kondisi mentah, harmonisasi). Bootstrap resample sampel dilakukan lewat multinomial atas 4 sel tabel 2x2
    (distribusi identik dengan resampling baris, karena statistik hanya bergantung pada hitungan sel)."""
    import numpy as np
    n = len(a)
    n11 = int((a & b).sum()); n10 = int((a & ~b).sum()); n01 = int((~a & b).sum()); n00 = n - n11 - n10 - n01
    p, how = mcnemar_p(n10, n01)   # n10 = hanya mentah tertaut, n01 = hanya harmonisasi tertaut
    out = {"n": n, "linked_raw": n11 + n10, "linked_harm": n11 + n01, "L_raw": (n11 + n10) / n if n else None, "L_harm": (n11 + n01) / n if n else None,
           "gain_pp": 100 * (n01 - n10) / n if n else None, "gain_abs": n01 - n10, "both": n11, "only_raw": n10, "only_harm": n01, "neither": n00,
           "mcnemar_p": p, "mcnemar_metode": how, "diskordan": n10 + n01}
    if n > 0:
        draws = rng.multinomial(n, [n11 / n, n10 / n, n01 / n, n00 / n], size=N_BOOT)
        g = 100 * (draws[:, 2] - draws[:, 1]) / n
        out["gain_ci95_pp"] = [float(np.percentile(g, 2.5)), float(np.percentile(g, 97.5))]
        out["L_raw_ci95"] = [float(np.percentile((draws[:, 0] + draws[:, 1]) / n, 2.5)), float(np.percentile((draws[:, 0] + draws[:, 1]) / n, 97.5))]
        out["L_harm_ci95"] = [float(np.percentile((draws[:, 0] + draws[:, 2]) / n, 2.5)), float(np.percentile((draws[:, 0] + draws[:, 2]) / n, 97.5))]
        out["H3_kriteria"] = {"mcnemar_p_lt_0.05": p < ALPHA, "gain_ge_10pp": out["gain_pp"] >= H3_PP, "ci_lower_gt_0": out["gain_ci95_pp"][0] > 0}
        out["H3_terpenuhi"] = all(out["H3_kriteria"].values())
    return out


def kg_phase(heavy=False):
    import numpy as np
    import duckdb, psutil
    from cascade.ontology_loader import parse_obo, vbo_candidates, uberon_candidates
    if os.name == "nt" and DLL_DIR.exists():
        os.add_dll_directory(str(DLL_DIR))
    import ladybug as lb
    import shutil
    t_all = time.time()
    proc = psutil.Process()
    class Peak(threading.Thread):
        def __init__(s): super().__init__(daemon=True); s.peak, s.stop = 0, False
        def run(s):
            while not s.stop:
                s.peak = max(s.peak, proc.memory_info().rss); time.sleep(0.05)
    mon = Peak(); mon.start()
    summ = json.loads(UNITS_JSON.read_text(encoding="utf-8"))

    # ---- baca masukan
    con = duckdb.connect()
    smp = con.execute(f"SELECT acc, taxid, species, sci, tissue, breed FROM read_parquet('{(WORK / 'pool_samples.parquet').as_posix()}') ORDER BY acc").fetchall()
    with open(MAPPING_CSV, encoding="utf-8", newline="") as f:
        mp = {(r["species"], r["attribute"], r["raw_text"]): r for r in csv.DictReader(f)}
    qtls = []
    for code, sp in QTL_CODE.items():
        with open(RAW / "animalqtldb" / f"faangmine_qtl_{code}.tsv", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                r["species"] = sp
                qtls.append(r)
    ph = set(PLACEHOLDERS)
    vbo, ub = parse_obo(F_VBO), parse_obo(F_UBERON)
    vc, uc = vbo_candidates(vbo), uberon_candidates(ub)
    taxon = {sp: tid for tid, sp in TAXA.items()}

    # ---- tabel simpul dan relasi
    def sample_vals(breed, tissue):
        bv = []
        for v in (breed.split(" | ") if breed else []):
            v = v.strip()
            if v and v not in ph and v not in bv:
                bv.append(v)
        return bv, (tissue if tissue and tissue not in ph else None)
    T = defaultdict(list)
    T["sample"] = [(a, a, "ENA_nonFAANG", br, ti, sci) for a, tid, sp, sci, ti, br in smp]
    T["species"] = [(tid, SCI[sp]) for tid, sp in TAXA.items()]
    breeds = {}
    for sp, terms in vc.items():
        for t in terms:
            breeds[t["id"]] = t["name"]
            T["breed_of"].append((t["id"], taxon[sp]))
    T["standardbreed"] = sorted(breeds.items())
    T["tissue"] = [(t["id"], t["name"]) for t in uc]
    hb, ht, osp = {}, {}, []
    sample_breed_ids, sample_bvals = {}, {}
    for a, tid, sp, sci, ti, br in smp:
        osp.append((a, tid))
        bv, tv = sample_vals(br, ti)
        sample_bvals[a] = bv
        for v in bv:
            m = mp[(sp, "breed", v)]
            if m["id"]:
                k = (a, m["id"]); cand = (STAGE_RANK[m["stage"]], -float(m["score"]), m["stage"], float(m["score"]))
                if k not in hb or cand < hb[k][0]:
                    hb[k] = (cand, m["stage"], float(m["score"]))
        if tv:
            m = mp[(sp, "tissue", tv)]
            if m["id"]:
                k = (a, m["id"]); cand = (STAGE_RANK[m["stage"]], -float(m["score"]))
                if k not in ht or cand < ht[k][0]:
                    ht[k] = (cand, m["stage"], float(m["score"]))
    T["of_species"] = osp
    T["has_breed"] = [(a, i, v[1], v[2]) for (a, i), v in sorted(hb.items())]
    T["has_tissue"] = [(a, i, v[1], v[2]) for (a, i), v in sorted(ht.items())]
    traits, qrows, in_sp, rib, awt = {}, [], [], set(), set()
    qmask, qbreed_ids, qbreed_vals = {}, {}, {}
    for q in qtls:
        qid = q["qtl_id"]; sp = q["species"]
        bvals = qtl_breed_values(q["breed"])
        qrows.append((qid, "", "", q["breed"]))
        in_sp.append((qid, taxon[sp]))
        tids = []
        if q["vt"]:
            tids.append((q["vt"], q["vt"], "VT"))
        if q["lpt"]:
            tids.append((q["lpt"], q["lpt"], "LPT"))
        if not tids:
            tids.append((f"AQTL:{q['trait_id']}", q["trait"], "AQTL"))
        mask = 0
        for tid_, lab, sch in tids:
            traits.setdefault(tid_, (tid_, lab, sch))
            awt.add((qid, tid_))
            mask |= SCHEME_BIT[sch]
        qmask[qid] = mask
        qbreed_vals[qid] = bvals
        ids = set()
        for v in bvals:
            i = mp[(sp, "breed", v)]["id"]
            if i:
                ids.add(i); rib.add((qid, i))
        qbreed_ids[qid] = ids
    T["trait"] = sorted(traits.values())
    T["qtl"] = qrows
    T["in_species"] = in_sp
    T["reported_in_breed"] = sorted(rib)
    T["associated_with"] = sorted(awt)

    # ---- tulis parquet (DuckDB) lalu COPY ke LadybugDB
    COLS = {"sample": ["sample_id VARCHAR", "accession VARCHAR", "source VARCHAR", "breed_raw VARCHAR", "tissue_raw VARCHAR", "species_raw VARCHAR"],
            "species": ["taxon_id BIGINT", "label VARCHAR"], "standardbreed": ["vbo_id VARCHAR", "label VARCHAR"],
            "tissue": ["uberon_id VARCHAR", "label VARCHAR"], "trait": ["trait_id VARCHAR", "label VARCHAR", "scheme VARCHAR"],
            "qtl": ["qtl_id VARCHAR", "trait_class VARCHAR", "trait_type VARCHAR", "breed_raw VARCHAR"],
            "has_breed": ["sample_id VARCHAR", "vbo_id VARCHAR", "stage VARCHAR", "score DOUBLE"],
            "has_tissue": ["sample_id VARCHAR", "uberon_id VARCHAR", "stage VARCHAR", "score DOUBLE"],
            "of_species": ["sample_id VARCHAR", "taxon_id BIGINT"], "breed_of": ["vbo_id VARCHAR", "taxon_id BIGINT"],
            "in_species": ["qtl_id VARCHAR", "taxon_id BIGINT"], "reported_in_breed": ["qtl_id VARCHAR", "vbo_id VARCHAR"],
            "associated_with": ["qtl_id VARCHAR", "trait_id VARCHAR"]}
    for name, cols in COLS.items():
        con.execute(f"CREATE TABLE {name}({', '.join(cols)})")
        if T[name]:
            con.executemany(f"INSERT INTO {name} VALUES ({','.join('?' * len(cols))})", T[name])
        con.execute(f"COPY {name} TO '{(WORK / (name + '.parquet')).as_posix()}' (FORMAT PARQUET)")
    NODE_DDL = [
        "CREATE NODE TABLE Sample(sample_id STRING PRIMARY KEY, accession STRING, source STRING, breed_raw STRING, tissue_raw STRING, species_raw STRING)",
        "CREATE NODE TABLE Species(taxon_id INT64 PRIMARY KEY, label STRING)",
        "CREATE NODE TABLE StandardBreed(vbo_id STRING PRIMARY KEY, label STRING)",
        "CREATE NODE TABLE Tissue(uberon_id STRING PRIMARY KEY, label STRING)",
        "CREATE NODE TABLE Trait(trait_id STRING PRIMARY KEY, label STRING, scheme STRING)",
        "CREATE NODE TABLE QTL(qtl_id STRING PRIMARY KEY, trait_class STRING, trait_type STRING, breed_raw STRING)"]
    REL_DDL = [
        "CREATE REL TABLE HAS_BREED(FROM Sample TO StandardBreed, stage STRING, score DOUBLE)",
        "CREATE REL TABLE HAS_TISSUE(FROM Sample TO Tissue, stage STRING, score DOUBLE)",
        "CREATE REL TABLE OF_SPECIES(FROM Sample TO Species)", "CREATE REL TABLE BREED_OF(FROM StandardBreed TO Species)",
        "CREATE REL TABLE IN_SPECIES(FROM QTL TO Species)", "CREATE REL TABLE REPORTED_IN_BREED(FROM QTL TO StandardBreed)",
        "CREATE REL TABLE ASSOCIATED_WITH(FROM QTL TO Trait)"]
    COPY_ORDER = [("Sample", "sample"), ("Species", "species"), ("StandardBreed", "standardbreed"), ("Tissue", "tissue"), ("Trait", "trait"),
                  ("QTL", "qtl"), ("HAS_BREED", "has_breed"), ("HAS_TISSUE", "has_tissue"), ("OF_SPECIES", "of_species"), ("BREED_OF", "breed_of"),
                  ("IN_SPECIES", "in_species"), ("REPORTED_IN_BREED", "reported_in_breed"), ("ASSOCIATED_WITH", "associated_with")]
    db_dir = WORK / "kg_db"
    if db_dir.exists():
        shutil.rmtree(db_dir) if db_dir.is_dir() else db_dir.unlink()
    t0 = time.time()
    db = lb.Database(str(db_dir), buffer_pool_size=3 * 2**30, max_num_threads=2); conn = lb.Connection(db)
    conn.set_max_threads_for_exec(2)
    conn.set_query_timeout(120000)
    for ddl in NODE_DDL + REL_DDL:
        conn.execute(ddl)
    rows_of = lambda r: (r[-1] if isinstance(r, list) else r).get_all()
    NODES = {"Sample", "Species", "StandardBreed", "Tissue", "Trait", "QTL"}
    copy = {}
    for tbl, base in COPY_ORDER:
        ts = time.time()
        conn.execute(f"COPY {tbl} FROM '{(WORK / (base + '.parquet')).as_posix()}'")
        n = rows_of(conn.execute(f"MATCH (n:{tbl}) RETURN count(n)" if tbl in NODES else f"MATCH ()-[r:{tbl}]->() RETURN count(r)"))[0][0]
        copy[tbl] = {"baris_sumber": len(T[base]), "baris_dimuat": n, "cocok": n == len(T[base]), "detik": round(time.time() - ts, 2)}
        print(f"COPY {tbl}: {n} ({copy[tbl]['detik']}s)", flush=True)
    t_load = time.time() - t0

    def q1(cy):
        ts = time.time()
        try:
            return rows_of(conn.execute(cy))[0][0], None, round(time.time() - ts, 2)
        except Exception as e:
            return None, f"{type(e).__name__}: {str(e)[:300]}", round(time.time() - ts, 2)
    def qall(cy):
        ts = time.time()
        try:
            return rows_of(conn.execute(cy)), None, round(time.time() - ts, 2)
        except Exception as e:
            return None, f"{type(e).__name__}: {str(e)[:300]}", round(time.time() - ts, 2)

    # ---- ekspektasi dari Python (independen dari Cypher)
    n_s = len(smp)
    hb_set = {a for (a, _i) in hb}
    ht_set = {a for (a, _i) in ht}
    valid_b = {a for a, tid, sp, sci, ti, br in smp if sample_bvals[a]}
    valid_t = {a for a, tid, sp, sci, ti, br in smp if sample_vals(br, ti)[1]}
    species_of = {a: sp for a, tid, sp, sci, ti, br in smp}
    # linkage Python: mask bit skema per sampel
    # harmonisasi
    id_mask = defaultdict(int)
    for qid, ids in qbreed_ids.items():
        for i in ids:
            id_mask[i] |= qmask[qid]
    sp_mask = defaultdict(int)
    for q in qtls:
        sp_mask[q["species"]] |= qmask[q["qtl_id"]]
    raw_mask, raw_mask_whole = defaultdict(int), defaultdict(int)
    for q in qtls:
        for v in qbreed_vals[q["qtl_id"]]:
            raw_mask[(q["species"], v)] |= qmask[q["qtl_id"]]
        w = (q["breed"] or "").strip().lower()
        if w:
            raw_mask_whole[(q["species"], w)] |= qmask[q["qtl_id"]]
    sci_mask = defaultdict(int)
    for q in qtls:
        sci_mask[q["organism"].strip().lower()] |= qmask[q["qtl_id"]]
    sb_ids = defaultdict(set)
    for (a, i) in hb:
        sb_ids[a].add(i)
    N = n_s
    m_raw, m_raw_whole, m_harm, m_raw_sp, m_harm_sp = (np.zeros(N, dtype=np.int8) for _ in range(5))
    species_arr = np.empty(N, dtype=object)
    has_breed_val = np.zeros(N, dtype=bool)
    for j, (a, tid, sp, sci, ti, br) in enumerate(smp):
        species_arr[j] = sp
        has_breed_val[j] = bool(sample_bvals[a])
        for v in sample_bvals[a]:
            m_raw[j] |= raw_mask.get((sp, v), 0)
            m_raw_whole[j] |= raw_mask_whole.get((sp, v), 0)
        for i in sb_ids.get(a, ()):
            m_harm[j] |= id_mask.get(i, 0)
        m_raw_sp[j] = sci_mask.get(sci.strip().lower(), 0)
        m_harm_sp[j] = sp_mask.get(sp, 0)

    audit = {}
    # kelengkapan
    audit["kelengkapan"] = {}
    for key, cy in [("Q1_sampel_tanpa_HAS_BREED", "MATCH (s:Sample) WHERE NOT (s)-[:HAS_BREED]->() RETURN count(s)"),
                    ("Q1b_sampel_tanpa_HAS_TISSUE", "MATCH (s:Sample) WHERE NOT (s)-[:HAS_TISSUE]->() RETURN count(s)"),
                    ("sampel_tanpa_keduanya", "MATCH (s:Sample) WHERE NOT (s)-[:HAS_BREED]->() AND NOT (s)-[:HAS_TISSUE]->() RETURN count(s)")]:
        v, err, sec = q1(cy)
        audit["kelengkapan"][key] = {"cypher": cy, "hasil": v, "galat": err, "detik": sec}
    exp_nb = n_s - len(hb_set); exp_nt = n_s - len(ht_set); exp_nn = n_s - len(hb_set | ht_set)
    for k, e in [("Q1_sampel_tanpa_HAS_BREED", exp_nb), ("Q1b_sampel_tanpa_HAS_TISSUE", exp_nt), ("sampel_tanpa_keduanya", exp_nn)]:
        audit["kelengkapan"][k]["python"] = e; audit["kelengkapan"][k]["cocok_python"] = audit["kelengkapan"][k]["hasil"] == e
    audit["kelengkapan"]["rincian_python"] = {
        "n_sampel": n_s, "dengan_HAS_BREED": len(hb_set), "dengan_HAS_TISSUE": len(ht_set),
        "breed_mentah_valid": len(valid_b), "breed_mentah_valid_tanpa_HAS_BREED": len(valid_b - hb_set),
        "tissue_mentah_valid": len(valid_t), "tissue_mentah_valid_tanpa_HAS_TISSUE": len(valid_t - ht_set),
        "tanpa_breed_mentah_valid": n_s - len(valid_b), "tanpa_tissue_mentah_valid": n_s - len(valid_t),
        "pct_HAS_BREED_dari_breed_valid": 100 * len(hb_set) / len(valid_b) if valid_b else None,
        "pct_HAS_TISSUE_dari_tissue_valid": 100 * len(ht_set) / len(valid_t) if valid_t else None}
    # per spesies (python, silang-cek Cypher grup)
    per_sp = {}
    for sp in TAXA.values():
        S = [a for a in species_of if species_of[a] == sp]
        per_sp[sp] = {"n": len(S), "breed_valid": sum(a in valid_b for a in S), "HAS_BREED": sum(a in hb_set for a in S),
                      "tissue_valid": sum(a in valid_t for a in S), "HAS_TISSUE": sum(a in ht_set for a in S)}
    audit["kelengkapan"]["per_spesies"] = per_sp
    r, err, _ = qall("MATCH (s:Sample)-[:OF_SPECIES]->(sp:Species) OPTIONAL MATCH (s)-[:HAS_BREED]->(b:StandardBreed) WITH sp, s, count(b) AS c RETURN sp.label, count(s), sum(CASE WHEN c > 0 THEN 1 ELSE 0 END)")
    audit["kelengkapan"]["per_spesies_cypher_HAS_BREED"] = {x[0]: {"n": x[1], "HAS_BREED": x[2]} for x in r} if r else {"galat": err}
    # simpul yatim
    audit["yatim"] = {}
    for lab in ["Sample", "StandardBreed", "Tissue", "Species", "QTL", "Trait"]:
        v, err, sec = q1(f"MATCH (n:{lab}) WHERE NOT (n)-[]-() RETURN count(n)")
        audit["yatim"][lab] = {"hasil": v, "galat": err}
    for lab, cy in [("StandardBreed_tanpa_HAS_BREED_dan_REPORTED_IN_BREED", "MATCH (b:StandardBreed) WHERE NOT (b)<-[:HAS_BREED]-() AND NOT (b)<-[:REPORTED_IN_BREED]-() RETURN count(b)"),
                    ("StandardBreed_tanpa_HAS_BREED", "MATCH (b:StandardBreed) WHERE NOT (b)<-[:HAS_BREED]-() RETURN count(b)"),
                    ("Tissue_tanpa_HAS_TISSUE", "MATCH (t:Tissue) WHERE NOT (t)<-[:HAS_TISSUE]-() RETURN count(t)"),
                    ("QTL_tanpa_REPORTED_IN_BREED", "MATCH (q:QTL) WHERE NOT (q)-[:REPORTED_IN_BREED]->() RETURN count(q)"),
                    ("Trait_tanpa_ASSOCIATED_WITH", "MATCH (t:Trait) WHERE NOT (t)<-[:ASSOCIATED_WITH]-() RETURN count(t)")]:
        v, err, sec = q1(cy)
        audit["yatim"]["info_" + lab] = {"hasil": v, "galat": err}
    used_breed = {i for (_a, i) in hb} | {i for _q, i in rib}
    audit["yatim"]["python_StandardBreed_tanpa_HAS_BREED_dan_REPORTED_IN_BREED"] = len(breeds) - len(used_breed)
    audit["yatim"]["python_Tissue_tanpa_HAS_TISSUE"] = len(T["tissue"]) - len({i for (_a, i) in ht})
    audit["yatim"]["python_QTL_tanpa_REPORTED_IN_BREED"] = sum(1 for q, ids in qbreed_ids.items() if not ids)
    # konsistensi spesies
    audit["konsistensi_spesies"] = {}
    for key, cy in [("Q3_verbatim_03", "MATCH (s:Sample)-[:OF_SPECIES]->(sp), (s)-[:HAS_BREED]->(b)-[:BREED_OF]->(sp2) WHERE sp <> sp2 RETURN count(s)"),
                    ("Q3_koreksi_tanpa_BREED_OF_ke_spesies_sampel",
                     "MATCH (s:Sample)-[:OF_SPECIES]->(sp:Species), (s)-[:HAS_BREED]->(b:StandardBreed) WHERE NOT EXISTS { MATCH (b)-[:BREED_OF]->(x:Species) WHERE x.taxon_id = sp.taxon_id } RETURN count(DISTINCT s)"),
                    ("QTL_REPORTED_IN_BREED_tanpa_BREED_OF_ke_spesies_QTL",
                     "MATCH (q:QTL)-[:IN_SPECIES]->(sp:Species), (q)-[:REPORTED_IN_BREED]->(b:StandardBreed) WHERE NOT EXISTS { MATCH (b)-[:BREED_OF]->(x:Species) WHERE x.taxon_id = sp.taxon_id } RETURN count(DISTINCT q)")]:
        v, err, sec = q1(cy)
        audit["konsistensi_spesies"][key] = {"cypher": cy, "hasil": v, "galat": err, "detik": sec}
    # python: spesies ras vs spesies sampel
    br_sp = defaultdict(set)
    for sp, terms in vc.items():
        for t in terms:
            br_sp[t["id"]].add(sp)
    inc_py = len({a for (a, i) in hb if species_of[a] not in br_sp[i]})
    audit["konsistensi_spesies"]["python_sampel_inkonsisten"] = inc_py
    audit["konsistensi_spesies"]["python_VBO_id_pada_lebih_dari_satu_spesies"] = sum(1 for i, s in br_sp.items() if len(s) > 1)
    audit["konsistensi_spesies"]["python_sampel_dengan_breed_multi_spesies_id"] = len({a for (a, i) in hb if len(br_sp[i]) > 1})

    # ---- linkage: Cypher dekomposisi 2 tahap (skala penuh) + EXISTS naif (subsampel) dan Python
    SCH = {"total": None, "VT": "VT", "LPT": "LPT", "AQTL": "AQTL"}
    import random
    sub_idx = sorted(random.Random(BOOT_SEED).sample(range(n_s), min(2000, n_s)))
    sub_lit = "[" + ",".join(f"'{smp[j][0]}'" for j in sub_idx) + "]"
    SUB = None if heavy else sub_idx
    sub_f = "" if heavy else f" AND s.sample_id IN {sub_lit}"
    def cy_breed(sch):
        w = f" WHERE t.scheme = '{sch}'" if sch else ""
        return (f"MATCH (s:Sample {{source:'ENA_nonFAANG'}}) WHERE EXISTS {{ MATCH (s)-[:HAS_BREED]->(:StandardBreed)<-[:REPORTED_IN_BREED]-(:QTL)-[:ASSOCIATED_WITH]->(t:Trait){w} }}{sub_f} RETURN count(s)")
    def cy_sp(sch):
        w = f" WHERE t.scheme = '{sch}'" if sch else ""
        return f"MATCH (s:Sample {{source:'ENA_nonFAANG'}}) WHERE EXISTS {{ MATCH (s)-[:OF_SPECIES]->(:Species)<-[:IN_SPECIES]-(:QTL)-[:ASSOCIATED_WITH]->(t:Trait){w} }}{sub_f} RETURN count(s)"
    def two_stage(path, sch, sub=False, group=False):
        """Dekomposisi setara EXISTS: tahap A cari breed/spesies yang punya QTL-trait skema sch (tanpa Sample); tahap B join satu hop dari Sample."""
        w = f" WHERE t.scheme = '{sch}'" if sch else ""
        if path == "ras":
            a = f"MATCH (b:StandardBreed)<-[:REPORTED_IN_BREED]-(:QTL)-[:ASSOCIATED_WITH]->(t:Trait){w} RETURN DISTINCT b.vbo_id"
            rel, key, prop = "HAS_BREED", "b", "vbo_id"
            nd = "(b:StandardBreed)"
        else:
            a = f"MATCH (b:Species)<-[:IN_SPECIES]-(:QTL)-[:ASSOCIATED_WITH]->(t:Trait){w} RETURN DISTINCT b.taxon_id"
            rel, key, prop = "OF_SPECIES", "b", "taxon_id"
            nd = "(b:Species)"
        ra, err, sa = qall(a)
        if err or ra is None:
            return None, err, sa, None
        ids = [x[0] for x in ra]
        lit = "[" + ",".join(f"'{i}'" if isinstance(i, str) else str(i) for i in ids) + "]"
        sf = f" AND s.sample_id IN {sub_lit}" if sub else ""
        if group:
            b = f"MATCH (s:Sample {{source:'ENA_nonFAANG'}})-[:OF_SPECIES]->(sp:Species) WHERE EXISTS {{ MATCH (s)-[:{rel}]->{nd} WHERE {key}.{prop} IN {lit} }} RETURN sp.label, count(s)"
            r, err, sb = qall(b)
            return r, err, round(sa + sb, 2), len(ids)
        b = f"MATCH (s:Sample {{source:'ENA_nonFAANG'}})-[:{rel}]->{nd} WHERE {key}.{prop} IN {lit}{sf} RETURN count(DISTINCT s)"
        v, err, sb = q1(b)
        return v, err, round(sa + sb, 2), len(ids)
    link = {"cypher_vs_python": {}}
    bit = lambda sch: SCHEME_BIT[sch] if sch else 7
    for path, M_ in (("ras", m_harm), ("spesies", m_harm_sp)):
        for name, sch in SCH.items():
            hit = (M_ & bit(sch)) > 0
            py = int(hit.sum())
            v2, err2, sec2, n_id = two_stage(path, sch)
            ent = {"metode_utama": "dekomposisi 2 tahap, skala penuh", "n_id_tahap_A": n_id, "hasil_cypher": v2, "hasil_python": py,
                   "cocok": v2 == py, "galat": err2, "detik": sec2}
            if SUB is not None:
                # uji kesetaraan: EXISTS naif vs 2 tahap pada subsampel yang sama
                cy = cy_breed(sch) if path == "ras" else cy_sp(sch)
                ve, erre, sece = q1(cy)
                vs, errs, secs, _n = two_stage(path, sch, sub=True)
                ps = int(hit[SUB].sum())
                ent.update({"subsampel": len(SUB), "exists_subsampel": ve, "exists_subsampel_galat": erre, "exists_subsampel_detik": sece,
                            "dua_tahap_subsampel": vs, "python_subsampel": ps,
                            "cocok_setara": (ve == vs) if (ve is not None and vs is not None) else None,
                            "cocok_subsampel_python": (vs == ps) if vs is not None else None})
            link["cypher_vs_python"][f"{path}|{name}"] = ent
            print(f"linkage {path}|{name}: 2tahap={v2} python={py} cocok={v2 == py} galat={err2} ({sec2}s)"
                  + (f" | sub: exists={ent['exists_subsampel']} 2tahap={ent['dua_tahap_subsampel']} py={ent['python_subsampel']} galat_exists={ent['exists_subsampel_galat']}" if SUB is not None else ""), flush=True)
    # per spesies, jalur ras total (Cypher grup, 2 tahap)
    r, err, sec, _n = two_stage("ras", None, group=True)
    cy_sp_counts = {x[0]: x[1] for x in r} if r else {"galat": err}
    py_sp_counts = {SCI[sp]: int(((m_harm > 0) & (species_arr == sp)).sum()) for sp in TAXA.values()}
    link["per_spesies_ras_total_cypher_vs_python"] = {"cypher": cy_sp_counts, "python": py_sp_counts, "metode": "dekomposisi 2 tahap",
                                                       "cocok": bool(r) and all(cy_sp_counts.get(k, 0) == v for k, v in py_sp_counts.items() if v)}
    # kueri Q4 verbatim 03 dengan batas waktu (boleh meledak pada gabungan jalur)
    q4 = "MATCH (s:Sample {source:'ENA_nonFAANG'})-[:HAS_BREED]->(:StandardBreed)<-[:REPORTED_IN_BREED]-(:QTL)-[:ASSOCIATED_WITH]->(t:Trait) RETURN count(DISTINCT s)"
    if SUB is not None:
        q4 = q4.replace("MATCH (s:Sample {source:'ENA_nonFAANG'})", f"MATCH (s:Sample {{source:'ENA_nonFAANG'}}) WHERE s.sample_id IN {sub_lit} WITH s MATCH (s)", 1)
    rss0 = proc.memory_info().rss
    try:
        conn.set_query_timeout(600000)
    except Exception:
        pass
    q4_py = int((m_harm[SUB] > 0).sum()) if SUB is not None else int((m_harm > 0).sum())
    v, err, sec = q1(q4)
    link["Q4_verbatim_03"] = {"cypher": q4, "hasil": v, "galat": err, "detik": sec, "python": q4_py, "cocok": v == q4_py, **({"subsampel": len(SUB)} if SUB is not None else {}),
                              "rss_sebelum_MiB": round(rss0 / 2**20, 1), "rss_puncak_proses_MiB_sampai_titik_ini": round(mon.peak / 2**20, 1)}

    # ---- statistik berpasangan
    rng = np.random.default_rng(BOOT_SEED)
    def stat_block(mr, mh, sel=None):
        """-> dict per skema (total, VT, LPT, AQTL) pada subset sampel sel (mask bool); denominator tetap = |sel|"""
        out = {}
        for name, sch in SCH.items():
            a = ((mr & bit(sch)) > 0); b = ((mh & bit(sch)) > 0)
            if sel is not None:
                a, b = a[sel], b[sel]
            out[name] = paired_stats(a, b, rng)
        return out
    L = {}
    L["ras_total_denominator_semua_sampel_pool"] = stat_block(m_raw, m_harm)
    L["ras_per_spesies"] = {sp: stat_block(m_raw, m_harm, species_arr == sp) for sp in TAXA.values()}
    L["ras_hanya_sampel_dengan_breed_valid"] = stat_block(m_raw, m_harm, has_breed_val)
    L["sensitivitas_raw_seluruh_field_QTL"] = stat_block(m_raw_whole, m_harm)
    L["spesies_sekunder_total"] = stat_block(m_raw_sp, m_harm_sp)
    L["spesies_sekunder_per_spesies"] = {sp: stat_block(m_raw_sp, m_harm_sp, species_arr == sp) for sp in TAXA.values()}
    # diagnostik: cakupan QTL breed
    diag = {"pool_n": N, "sampel_breed_valid": int(has_breed_val.sum()),
            "sampel_HAS_BREED": len(hb_set), "sampel_raw_cocok_QTL_breed": int((m_raw > 0).sum()),
            "QTL_dengan_breed_terpetakan": sum(1 for ids in qbreed_ids.values() if ids), "QTL_total": len(qtls),
            "QTL_dengan_breed_tidak_kosong": sum(1 for q in qtls if qbreed_vals[q["qtl_id"]]),
            "distribusi_skema_QTL": {s: sum(1 for m in qmask.values() if m & b) for s, b in SCHEME_BIT.items()},
            "edge_HAS_BREED": len(hb), "edge_HAS_TISSUE": len(ht), "edge_REPORTED_IN_BREED": len(rib), "edge_ASSOCIATED_WITH": len(awt),
            "node_Trait_per_skema": dict(Counter(t[2] for t in traits.values()))}
    # sampel yang tertaut hanya karena harmonisasi: tahap pemetaan penghubung
    stage_link = Counter()
    for j, (a, tid, sp, sci, ti, br) in enumerate(smp):
        if m_harm[j] and not m_raw[j]:
            for v in sample_bvals[a]:
                mm = mp[(sp, "breed", v)]
                if mm["id"] and id_mask.get(mm["id"], 0):
                    stage_link[mm["stage"]] += 1; break
    diag["sampel_tertaut_hanya_harmonisasi_per_tahap_breed_penghubung"] = dict(stage_link)

    mon.stop = True; mon.join()
    res = {"eksperimen": "exp:main-kg-linkage", "seed_bootstrap": BOOT_SEED, "n_bootstrap": N_BOOT,
           "bootstrap_catatan": "resample sampel diimplementasikan sebagai multinomial atas 4 sel tabel 2x2 (identik secara distribusi dengan resampling baris)",
           "versi": {"python": platform.python_version(), "ladybug": lb.__version__ if hasattr(lb, "__version__") else "0.23.1",
                     "duckdb": duckdb.__version__, "numpy": np.__version__, "psutil": psutil.__version__, "platform": platform.platform()},
           "harmonisasi": summ, "kg": {"copy": copy, "waktu_muat_s": round(t_load, 1), "node_edge": {k: v["baris_dimuat"] for k, v in copy.items()}},
           "audit": audit, "linkage": link, "L": L, "diagnostik": diag,
           "H3_keputusan": None, "peak_rss_fase_kg_MiB": round(mon.peak / 2**20, 1), "waktu_fase_kg_s": round(time.time() - t_all, 1)}
    tot = L["ras_total_denominator_semua_sampel_pool"]["total"]
    res["H3_keputusan"] = {"jalur": "ras", "denominator": "semua sampel pool (spesies terpetakan)", "terpenuhi": tot["H3_terpenuhi"], "kriteria": tot["H3_kriteria"],
                           "gain_pp": tot["gain_pp"], "gain_ci95_pp": tot["gain_ci95_pp"], "mcnemar_p": tot["mcnemar_p"], "mcnemar_metode": tot["mcnemar_metode"]}
    OUT_JSON.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, "item") else str(o)), encoding="utf-8")
    write_md(res)
    conn.close(); db.close()
    print("selesai; H3:", res["H3_keputusan"], flush=True)


def write_md(r):
    f1 = lambda x: "-" if x is None else f"{100*x:.2f}%"
    def row(name, s):
        return (f"| {name} | {s['n']:,} | {s['linked_raw']:,} ({f1(s['L_raw'])}) | {s['linked_harm']:,} ({f1(s['L_harm'])}) | {s['gain_pp']:+.2f} | {s['gain_abs']:+,} | "
                f"[{s['gain_ci95_pp'][0]:+.2f}, {s['gain_ci95_pp'][1]:+.2f}] | {s['only_raw']:,}/{s['only_harm']:,} | {s['mcnemar_p']:.3g} ({s['mcnemar_metode']}) | {'YA' if s['H3_terpenuhi'] else 'tidak'} |")
    hdr = ["| Kelompok | N | Tertaut mentah (L_raw) | Tertaut harmonisasi (L_harm) | Gain pp | Gain abs | CI95 gain pp | Diskordan mentah/harm | McNemar p | Kriteria H3 |", "|---|---|---|---|---|---|---|---|---|---|"]
    H, A, G = r["harmonisasi"], r["audit"], r["H3_keputusan"]
    md = ["# Langkah 5: KG LadybugDB, audit Cypher, dan linkage RQ3 (`exp:main-kg-linkage`)", "",
          "Dibangkitkan oleh `experiment-data/src/main/run_main_kg_linkage.py`. Cascade BEKU (T=98, M=0, k=5, P1, qwen3-32b DeepInfra fp8), tanpa penyetelan.", "",
          "## 1. Harmonisasi", "",
          f"- Nilai unik pool ENA non-FAANG: {H['n_unik_pool']:,} (breed {H['n_unik_pool_breed']:,}; tissue {H['n_unik_pool_tissue']:,}); nilai unik breed QTL: {H['n_unik_qtl_breed']:,} ({H['n_unik_qtl_breed_juga_di_pool']:,} juga ada di pool); gabungan: {H['n_unik_gabungan']:,}.",
          f"- Sampel pool: {H['n_sampel_pool']:,} (non-FAANG {H['n_non_faang']:,}); QTL: {H['n_qtl']:,}.",
          f"- Tahap: Exact {H['n_exact']:,}, Fuzzy {H['n_fuzzy_diterima']:,}, ke LLM {H['n_panggilan_llm_dibutuhkan']:,}, tanpa kandidat {H['n_tanpa_kandidat']:,}. Per atribut/tahap: {H['n_tahap']}.",
          f"- Panggilan LLM: {H['biaya']['calls']:,}; token {H['biaya']['prompt_tokens']:,}/{H['biaya']['completion_tokens']:,}; biaya USD {H['biaya']['cost_usd']}; latensi p50/p95 {H['biaya']['latency_p50_s']}/{H['biaya']['latency_p95_s']} s; retry {H['biaya']['retries']}; provider {H['biaya']['providers']}.", "",
          "## 2. Materialisasi KG (LadybugDB " + r["versi"]["ladybug"] + ")", "", "| Tabel | Baris sumber | Baris dimuat | Cocok |", "|---|---|---|---|"]
    md += [f"| {k} | {v['baris_sumber']:,} | {v['baris_dimuat']:,} | {v['cocok']} |" for k, v in r["kg"]["copy"].items()]
    md += ["", f"Waktu muat {r['kg']['waktu_muat_s']} s; puncak RSS fase kg {r['peak_rss_fase_kg_MiB']} MiB.", "", "## 3. Audit Cypher", ""]
    K = A["kelengkapan"]
    md += ["**Kelengkapan**", "", "| Kueri | Cypher | Python | Cocok |", "|---|---|---|---|"]
    md += [f"| {k} | {K[k]['hasil']:,} | {K[k]['python']:,} | {K[k]['cocok_python']} |" for k in ("Q1_sampel_tanpa_HAS_BREED", "Q1b_sampel_tanpa_HAS_TISSUE", "sampel_tanpa_keduanya")]
    md += ["", f"Rincian: `{K['rincian_python']}`", "", "Per spesies (python): " + str(K["per_spesies"]), "", "**Simpul yatim**", "", "| Label / info | Hasil |", "|---|---|"]
    md += [f"| {k} | {v['hasil'] if isinstance(v, dict) else v} |" for k, v in A["yatim"].items()]
    md += ["", "**Konsistensi spesies**", "", "| Kueri | Hasil |", "|---|---|"]
    md += [f"| {k} | {v['hasil'] if isinstance(v, dict) else v} |" for k, v in A["konsistensi_spesies"].items()]
    md += ["", "**Linkage Cypher (dekomposisi 2 tahap, skala penuh) vs Python**", "", "| Jalur/skema | Cypher 2 tahap | Python | Cocok | EXISTS subsampel | 2 tahap subsampel | Setara |", "|---|---|---|---|---|---|---|"]
    md += [f"| {k} | {v['hasil_cypher']} | {v['hasil_python']} | {v['cocok']} | {v.get('exists_subsampel', '-') if v.get('exists_subsampel') is not None else 'galat'} | {v.get('dua_tahap_subsampel', '-')} | {v.get('cocok_setara', '-')} |" for k, v in r["linkage"]["cypher_vs_python"].items()]
    md += ["", "Deviasi dari 03: EXISTS naif melebihi buffer pool 3 GiB pada skala penuh; verifikasi skala penuh memakai dekomposisi 2 tahap yang setara logis, kesetaraan diuji pada subsampel 2.000 sampel (seed 2026).", ""]
    q4 = r["linkage"]["Q4_verbatim_03"]
    md += ["", f"Q4 verbatim 03: hasil {q4['hasil']} (python {q4['python']}), {q4['detik']} s, galat {q4['galat']}.", ""]
    md += ["## 4. Linkage RQ3 (jalur ras, utama; denominator = semua sampel pool dengan spesies terpetakan)", ""] + hdr
    for n, s in r["L"]["ras_total_denominator_semua_sampel_pool"].items():
        md.append(row("ras " + n, s))
    md += ["", "Per spesies (jalur ras):", ""] + hdr
    for sp, d in r["L"]["ras_per_spesies"].items():
        for n, s in d.items():
            md.append(row(f"{sp} {n}", s))
    md += ["", "Sensitivitas: hanya sampel dengan breed valid (denominator lebih kecil):", ""] + hdr
    for n, s in r["L"]["ras_hanya_sampel_dengan_breed_valid"].items():
        md.append(row("breed-valid " + n, s))
    md += ["", "Sensitivitas: L_raw memakai seluruh field breed QTL (tanpa dipecah):", ""] + hdr
    for n, s in r["L"]["sensitivitas_raw_seluruh_field_QTL"].items():
        md.append(row("raw-whole " + n, s))
    md += ["", "## 5. Jalur spesies (sekunder, tanpa keputusan H3)", ""] + hdr
    for n, s in r["L"]["spesies_sekunder_total"].items():
        md.append(row("spesies " + n, s))
    for sp, d in r["L"]["spesies_sekunder_per_spesies"].items():
        md.append(row(f"spesies {sp} total", d["total"]))
    md += ["", "## 6. Keputusan H3", "", f"- Jalur ras total: gain {G['gain_pp']:+.2f} pp, CI95 [{G['gain_ci95_pp'][0]:+.2f}, {G['gain_ci95_pp'][1]:+.2f}], McNemar p={G['mcnemar_p']:.3g} ({G['mcnemar_metode']}); kriteria {G['kriteria']}.",
           f"- **H3 {'TERPENUHI' if G['terpenuhi'] else 'TIDAK TERPENUHI'}**.", "", "## 7. Diagnostik", "", "```json", json.dumps(r["diagnostik"], indent=1, ensure_ascii=False), "```", ""]
    OUT_MD.write_text("\n".join(md), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["all", "harmonize", "kg"], default="all")
    ap.add_argument("--heavy-cypher", action="store_true", help="jalankan Cypher jalur spesies dan Q4 pada seluruh sampel (berat RAM)")
    a = ap.parse_args()
    if a.phase in ("all", "harmonize"):
        harmonize()
    if a.phase == "kg":
        kg_phase(a.heavy_cypher)
    elif a.phase == "all":
        py = str(VENV_LB) if VENV_LB.exists() else sys.executable
        rc = subprocess.run([py, str(Path(__file__).resolve()), "--phase", "kg"] + (["--heavy-cypher"] if a.heavy_cypher else []), cwd=str(PROJ)).returncode
        if rc != 0:
            raise SystemExit(f"fase kg gagal (rc={rc}); jalankan di Colab/Linux dengan ladybug==0.23.1")


if __name__ == "__main__":
    main()
