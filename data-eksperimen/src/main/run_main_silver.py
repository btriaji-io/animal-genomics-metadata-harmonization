"""Eksperimen utama RQ1/H1 dan H2 (komponen akurasi + hemat panggilan) pada Silver test (03 Bagian 14 butir 13-14).
Jalankan dari root proyek:  python data-eksperimen/src/main/run_main_silver.py   (tanpa -I; B4/B5 lewat subprocess venv baseline)

Urutan: (1) sha256 test + config beku dicatat ke config/versions_main_silver.yaml SEBELUM test dibaca;
(2) B4/B5 (subprocess); (3) B1-B3, B6 (qwen3-32b, run 1) ; (4) replikasi B3/B6 run 2-3 pada subset non-Exact;
(5) B3/B6 dengan MODEL_KECIL qwen3-14b pada subset non-Exact; (6) metrik, bootstrap, McNemar, Holm.
Tidak ada penyetelan apa pun setelah test dibuka. Tidak membuka gold_*.csv.
Unit pemrosesan = nilai unik (species, atribut, raw_text); penilaian per pasangan Silver (617), seperti uji dev.
Keluaran: processed/main_silver.{json,md}, processed/main_silver_calls.jsonl, processed/main_silver_predictions.csv"""
import csv, hashlib, json, math, os, platform, subprocess, sys, threading, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rapidfuzz
import requests
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROJ = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))
from cascade.exact import ExactMatcher                                              # noqa: E402
from cascade.fuzzy import FuzzyMatcher                                              # noqa: E402
from cascade.ontology_loader import parse_obo, vbo_candidates, uberon_candidates   # noqa: E402
from cascade import llm                                                             # noqa: E402

PROC, CONF = ROOT / "processed", ROOT / "config"
TEST = PROC / "silver" / "silver_TEST_DISEGEL_jangan_dibuka_sebelum_konfigurasi_beku.csv"
DEV = PROC / "silver" / "silver_dev.csv"
CALLS = PROC / "main_silver_calls.jsonl"
WORK = PROC / "baselines_work"
VENV_PY = ROOT / ".venv-baselines" / "Scripts" / "python.exe"
F_VBO = ROOT / "raw" / "ontology" / "vbo-2026-11-17.obo"
F_UBERON = ROOT / "raw" / "ontology" / "uberon-2026-11-05-basic.obo"
FROZEN = yaml.safe_load((CONF / "cascade_frozen.yaml").read_text(encoding="utf-8"))
T, M, K, PROMPT = FROZEN["T_fuzzy"], FROZEN["M_margin"], FROZEN["k"], FROZEN["prompt_id"]
MODEL_BIG, MODEL_SMALL = "qwen/qwen3-32b", "qwen/qwen3-14b"
BOOT_SEED, N_BOOT, DELTA, WORKERS = 2026, 10000, 0.03, 6
assert llm.SYSTEMS[PROMPT] == FROZEN["prompt_sistem"] and llm.MODEL_UTAMA == FROZEN["model"]
assert FROZEN["provider_pin"] == llm.PROVIDER_PIN


def sha_file(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def sha_s(s): return hashlib.sha256(s.encode()).hexdigest()
def fmt(x, d=3): return "n/a" if x is None else f"{x:.{d}f}"


# ------------------------------------------------------------------ (1) pra-run: sha256
def prerun_versions():
    files = [TEST, DEV, CONF / "cascade_frozen.yaml", CONF / "baselines_frozen.yaml", CONF / "requirements_baselines.lock",
             F_VBO, F_UBERON, PROC / "pilot_g2_calls.jsonl", HERE / "run_main_silver.py", HERE / "run_main_b45_test.py",
             HERE / "dryrun_baselines_dev.py"]
    files += sorted(CONF.glob("versions_*.yaml")) if False else []
    files += [p for p in sorted(CONF.glob("versions_*.yaml")) if p.name != "versions_main_silver.yaml"]
    files += sorted((ROOT / "src" / "cascade").glob("*.py")) + [ROOT / "src" / "cascade" / "abbreviations_v1.json"]
    files += sorted((ROOT / "src" / "baselines").glob("*.py"))
    return {str(p.relative_to(ROOT)).replace("\\", "/"): sha_file(p) for p in files}


# ------------------------------------------------------------------ metrik
def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * tp / (2 * tp + fp + fn) if tp else 0.0
    return p, r, f


def tpfpfn(pred, gold):
    """vektor per pasangan: (tp, fp, fn); abstain = fn; salah = fp dan fn (6.1)."""
    tp = np.array([p is not None and p == g for p, g in zip(pred, gold)], dtype=np.int64)
    fp = np.array([p is not None and p != g for p, g in zip(pred, gold)], dtype=np.int64)
    fn = 1 - tp
    return tp, fp, fn


def summarize(pred, gold, idx):
    tp, fp, fn = tpfpfn(pred, gold)
    a, b, c = int(tp[idx].sum()), int(fp[idx].sum()), int(fn[idx].sum())
    p, r, f = prf(a, b, c)
    n = len(idx)
    cov = sum(pred[i] is not None for i in idx) / n if n else None
    return {"n": n, "coverage": cov, "P": p, "R": r, "F1": f, "TP": a, "FP": b, "FN": c}


def mcnemar_p(b, c):
    """b = hanya sistem A benar, c = hanya sistem B benar. Eksak binomial dua sisi bila diskordan < 25, selain itu chi-kuadrat koreksi kontinuitas."""
    n = b + c
    if n == 0:
        return 1.0, "eksak"
    if n < 25:
        k = min(b, c)
        p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
        return min(1.0, p), "eksak"
    chi = (abs(b - c) - 1) ** 2 / n
    return math.erfc(math.sqrt(chi / 2)), "chi2"


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, run = [None] * len(ps), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i]))
        adj[i] = run
    return adj


def boot_matrix(n, rng):
    return rng.integers(0, n, size=(N_BOOT, n))


def boot_f1(tp, fp, fn, B):
    a, b, c = tp[B].sum(1), fp[B].sum(1), fn[B].sum(1)
    den = 2 * a + b + c
    return np.where(den > 0, 2 * a / np.maximum(den, 1), 0.0)


# ------------------------------------------------------------------ LLM
class Logger:
    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        self.cache = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    self.cache[(r["system"], r["run"], r["model"], r["pair_id"])] = r

    def add(self, rec):
        with self.lock:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self.cache[(rec["system"], rec["run"], rec["model"], rec["pair_id"])] = rec


def run_llm_batch(log, key, system, run, model, vals, V):
    """vals = daftar kunci nilai unik. Satu panggilan per nilai; hasil di cache log (resume). -> {val: parsed ID | None}."""
    errors = []
    abort = threading.Event()

    def job(v):
        if abort.is_set():
            return
        d = V[v]
        ck = (system, run, model, d["pair_id"])
        if ck in log.cache:
            return
        cands = d["cands"]
        msgs = llm.build_messages(d["pair_id"], d["species"], d["attribute"], d["raw"], cands, K, PROMPT)
        resp, lat, retry, err = llm.call_llm(msgs, [c[0] for c in cands], key, model=model)
        if resp is None:
            errors.append(f"{system} run{run} {model} {d['pair_id']}: {err}")
            abort.set()
            return
        raw = resp["choices"][0]["message"].get("content") or ""
        u = resp.get("usage") or {}
        try:
            parsed = json.loads(raw).get("id")
        except Exception:
            parsed = None
        log.add({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "system": system, "run": run, "model": model,
                 "provider": resp.get("provider"), "model_resp": resp.get("model"), "pair_id": d["pair_id"],
                 "term": d["raw"], "species": d["species"], "attribute": d["attribute"], "k": K, "prompt": PROMPT,
                 "prompt_hash": sha_s(json.dumps(msgs, sort_keys=True, ensure_ascii=False)),
                 "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                 "latency_s": round(lat, 3), "raw_response": raw, "parsed_id": parsed, "retry": retry,
                 "cost_usd": u.get("cost") or 0.0, "finish_reason": resp["choices"][0].get("finish_reason")})

    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(job, vals))
    if errors:
        raise SystemExit("BERHENTI (jangan ganti model/provider diam-diam; lapor peneliti): " + errors[0] +
                         f" (+{len(errors)-1} galat lain)")
    out = {}
    for v in vals:
        r = log.cache[(system, run, model, V[v]["pair_id"])]
        pid = r["parsed_id"]
        ids = {c[0] for c in V[v]["cands"]}
        out[v] = pid if pid not in (None, "NONE") and pid in ids else None
        if r.get("provider") != "DeepInfra":
            raise SystemExit(f"provider bukan DeepInfra: {r.get('provider')} pada {system} run{run}; berhenti")
    return out


def pctile(xs, q):
    return float(np.percentile(xs, q)) if xs else None


def cost_stats(recs):
    lat = [r["latency_s"] for r in recs]
    return {"calls": len(recs), "retries": sum(r["retry"] for r in recs), "prompt_tokens": sum(r["prompt_tokens"] or 0 for r in recs),
            "completion_tokens": sum(r["completion_tokens"] or 0 for r in recs), "cost_usd": round(sum(r["cost_usd"] for r in recs), 6),
            "latency_p50_s": pctile(lat, 50), "latency_p95_s": pctile(lat, 95)}


# ------------------------------------------------------------------ main
def main():
    t_start = time.time()
    # (1) catat sha256 SEBELUM test dibaca
    pre = prerun_versions()
    test_sha = pre[str(TEST.relative_to(ROOT)).replace("\\", "/")]
    ver_path = CONF / "versions_main_silver.yaml"
    ver = {"eksperimen": "exp:main-silver", "dibangkitkan_oleh": "src/main/run_main_silver.py",
           "pra_run": {"waktu_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "silver_test_dibuka_setelah_baris_ini": True,
                       "silver_test_sha256": test_sha, "sha256_semua_berkas_beku": pre}}
    if not ver_path.exists():     # jangan menimpa catatan pra-run bila skrip dijalankan ulang (resume)
        ver_path.write_text(yaml.safe_dump(ver, allow_unicode=True, sort_keys=False), encoding="utf-8")
    else:
        old = yaml.safe_load(ver_path.read_text(encoding="utf-8"))
        assert old["pra_run"]["silver_test_sha256"] == test_sha, "sha test berubah sejak pra-run"
        ver = old
    llm.load_dotenv(PROJ)
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit("OPENROUTER_API_KEY tidak ada")

    # (2) muat test + matcher
    rows = list(csv.DictReader(open(TEST, encoding="utf-8")))
    assert len(rows) == 617
    vc, uc = vbo_candidates(parse_obo(F_VBO)), uberon_candidates(parse_obo(F_UBERON))
    ex, fz = {}, {}
    V = {}                      # nilai unik -> info
    for r in rows:
        kk = (r["species"], r["attribute"], r["raw_text"])
        if kk not in V:
            ak = (r["attribute"], r["species"])
            if ak not in ex:
                terms = vc[r["species"]] if r["attribute"] == "breed" else uc
                ex[ak], fz[ak] = ExactMatcher(terms, r["attribute"], r["species"]), FuzzyMatcher(terms, r["attribute"], r["species"])
            st, ids, _ = ex[ak].match(r["raw_text"])
            d = {"pair_id": r["pair_id"], "species": r["species"], "attribute": r["attribute"], "raw": r["raw_text"],
                 "exact": ids[0] if st == "match" else None, "exact_status": st}
            d["f_id"], d["s1"], d["s2"] = fz[ak].top2(r["raw_text"]) if d["exact"] is None else (None, 0.0, 0.0)
            d["fuzzy_ok"] = d["exact"] is None and bool(d["f_id"]) and d["s1"] >= T and d["s1"] - d["s2"] >= M
            d["cands"] = [(i, lab) for i, lab, _s in fz[ak].topk(r["raw_text"], K)]
            V[kk] = d
    vals = list(V)
    assert sha_file(TEST) == test_sha

    # (3) B4/B5 lewat venv baseline
    b45_out = WORK / "main_test_b45.json"
    if not b45_out.exists():
        vf = WORK / "main_test_values.json"
        vf.write_text(json.dumps([list(v) for v in vals], ensure_ascii=False), encoding="utf-8")
        print("B4/B5 subprocess ...", flush=True)
        res = subprocess.run([str(VENV_PY), str(HERE / "run_main_b45_test.py"), str(vf), str(b45_out)], cwd=str(PROJ))
        if res.returncode != 0:
            raise SystemExit("subprocess B4/B5 gagal")
    B45 = json.loads(b45_out.read_text(encoding="utf-8"))
    bp = {tuple(json.loads(k)): v for k, v in B45["preds"].items()}

    # (4) LLM run 1 (32B)
    log = Logger(CALLS)
    llm_b3 = [v for v in vals if V[v]["exact"] is None and not V[v]["fuzzy_ok"]]
    nonex_vals = [v for v in vals if V[v]["exact"] is None]
    print(f"nilai unik {len(vals)}; non-Exact {len(nonex_vals)}; ke LLM (B3) {len(llm_b3)}", flush=True)
    b3_llm = {1: run_llm_batch(log, key, "B3", 1, MODEL_BIG, llm_b3, V)}
    b6_llm = {1: run_llm_batch(log, key, "B6", 1, MODEL_BIG, vals, V)}
    print("run 1 selesai", flush=True)
    for run in (2, 3):
        b3_llm[run] = run_llm_batch(log, key, "B3", run, MODEL_BIG, llm_b3, V)
        b6_llm[run] = run_llm_batch(log, key, "B6", run, MODEL_BIG, nonex_vals, V)
    print("replikasi selesai", flush=True)
    small_b3 = run_llm_batch(log, key, "B3", 1, MODEL_SMALL, llm_b3, V)
    small_b6 = run_llm_batch(log, key, "B6", 1, MODEL_SMALL, nonex_vals, V)
    print("model kecil selesai", flush=True)

    # (5) prediksi per nilai -> per pasangan
    def sys_pred(v, name, run=1, small=False):
        d = V[v]
        if name == "B1":
            return d["exact"]
        if name == "B2":
            return d["exact"] or (d["f_id"] if d["fuzzy_ok"] else None)
        if name == "B3":
            if d["exact"]:
                return d["exact"]
            if d["fuzzy_ok"]:
                return d["f_id"]
            return (small_b3 if small else b3_llm[run])[v]
        if name == "B4":
            return bp[v]["b4_id"]
        if name == "B5bersih":
            return bp[v]["b5_clean"][0]
        if name == "B5penuh":
            return bp[v]["b5_full"][0]
        if name == "B6":
            return (small_b6.get(v) if small else b6_llm[run].get(v))
        raise KeyError(name)

    pair = [(r["pair_id"], r["species"], r["attribute"], r["raw_text"], r["gold_id"], r["silver_status"], r["in_candidate_set"]) for r in rows]
    pv = [(p[1], p[2], p[3]) for p in pair]
    gold = [p[4] for p in pair]
    NAMES = ["B1", "B2", "B3", "B4", "B5bersih", "B5penuh", "B6"]
    preds = {n: [sys_pred(v, n) for v in pv] for n in NAMES}
    stage_b3 = []
    for v in pv:
        d = V[v]
        stage_b3.append("exact" if d["exact"] else "fuzzy" if d["fuzzy_ok"] else "llm")
    attr = [p[2] for p in pair]
    nonex = [V[v]["exact"] is None for v in pv]
    SETS = {
        "jaringan_semua": [i for i in range(len(pair)) if attr[i] == "tissue"],
        "jaringan_nonExact": [i for i in range(len(pair)) if attr[i] == "tissue" and nonex[i]],
        "ras_semua": [i for i in range(len(pair)) if attr[i] == "breed"],
        "ras_nonExact": [i for i in range(len(pair)) if attr[i] == "breed" and nonex[i]],
        "gabungan_semua": list(range(len(pair))),
        "gabungan_nonExact": [i for i in range(len(pair)) if nonex[i]],
    }
    for sp in sorted({p[1] for p in pair}):
        SETS[f"jaringan_{sp}"] = [i for i in range(len(pair)) if attr[i] == "tissue" and pair[i][1] == sp]
    metrics = {s: {n: summarize(preds[n], gold, idx) for n in NAMES} for s, idx in SETS.items()}
    in_cand = {s: (sum(pair[i][6] == "True" for i in idx) / len(idx) if idx else None) for s, idx in SETS.items()}

    # (6) inferensi: bootstrap berpasangan, McNemar, Holm (hanya himpunan jaringan, n >= 30)
    rng = np.random.default_rng(BOOT_SEED)
    G = np.array(gold)
    vec = {n: tpfpfn(preds[n], gold) for n in NAMES}
    COMP = [("B3", "B1", "superior"), ("B3", "B2", "superior"), ("B3", "B4", "noninferior"), ("B3", "B5bersih", "noninferior"),
            ("B3", "B6", "noninferior"), ("B3", "B5penuh", "info_sirkular")]
    inf = {}
    for s in ("jaringan_semua", "jaringan_nonExact", "gabungan_semua", "gabungan_nonExact"):
        idx = np.array(SETS[s])
        n = len(idx)
        if n < 30:
            inf[s] = {"n": n, "catatan": "n<30: deskriptif tanpa uji (6.4)"}
            continue
        B = boot_matrix(n, rng)       # satu matriks indeks per himpunan; dipakai ulang untuk semua pasangan sistem
        out = []
        for a, b, kind in COMP:
            fa = boot_f1(vec[a][0][idx], vec[a][1][idx], vec[a][2][idx], B)
            fb = boot_f1(vec[b][0][idx], vec[b][1][idx], vec[b][2][idx], B)
            d = fa - fb
            point = metrics[s][a]["F1"] - metrics[s][b]["F1"]
            lo, hi = float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))
            ca, cb = vec[a][0][idx].astype(bool), vec[b][0][idx].astype(bool)
            bb, cc = int((ca & ~cb).sum()), int((~ca & cb).sum())
            pm, mode = mcnemar_p(bb, cc)
            if kind == "superior":
                pb = (int((d <= 0).sum()) + 1) / (N_BOOT + 1)
                ok = lo > 0
            elif kind == "noninferior":
                pb = (int((d <= -DELTA).sum()) + 1) / (N_BOOT + 1)
                ok = lo > -DELTA
            else:
                pb, ok = None, None
            out.append({"A": a, "B": b, "jenis": kind, "dF1": point, "CI95": [lo, hi], "batas_bawah_lolos": ok,
                        "p_bootstrap_satu_sisi": pb, "mcnemar_A_benar_B_salah": bb, "mcnemar_A_salah_B_benar": cc,
                        "mcnemar_p": pm, "mcnemar_mode": mode})
        main_rows = [o for o in out if o["jenis"] != "info_sirkular"]
        hm = holm([o["mcnemar_p"] for o in main_rows])
        hb = holm([o["p_bootstrap_satu_sisi"] for o in main_rows])
        for o, h1, h2 in zip(main_rows, hm, hb):
            o["mcnemar_p_holm"], o["p_bootstrap_holm"] = h1, h2
        inf[s] = {"n": n, "perbandingan": out, "peran": "utama" if s.startswith("jaringan") else "sensitivitas (bukan dasar keputusan)"}

    # replikasi (32B) dan model kecil pada subset non-Exact; metrik F1 per run
    def run_f1(sysname, run, small=False):
        pr = [sys_pred(v, sysname, run, small) for v in pv]
        return {s: summarize(pr, gold, SETS[s])["F1"] for s in ("jaringan_nonExact", "gabungan_nonExact")}
    reps = {}
    for sysname in ("B3", "B6"):
        runs = [run_f1(sysname, r) for r in (1, 2, 3)]
        reps[sysname] = {"runs": runs}
        for s in ("jaringan_nonExact", "gabungan_nonExact"):
            xs = [r[s] for r in runs]
            reps[sysname][s] = {"median": float(np.median(xs)), "min": min(xs), "max": max(xs)}
        # kestabilan prediksi antar run (nilai non-Exact)
        reps[sysname]["nilai_prediksi_berbeda_antar_run"] = sum(
            len({(b3_llm if sysname == "B3" else b6_llm)[r].get(v, "-") for r in (1, 2, 3)}) > 1
            for v in (llm_b3 if sysname == "B3" else nonex_vals))
    small = {}
    for sysname in ("B3", "B6"):
        pr = [sys_pred(v, sysname, 1, True) for v in pv]
        small[sysname] = {s: summarize(pr, gold, SETS[s]) for s in ("jaringan_nonExact", "gabungan_nonExact", "ras_nonExact")}
        # non-Exact saja dievaluasi untuk 14B: item Exact tidak melibatkan LLM
    # (14B dievaluasi hanya pada non-Exact; himpunan 'semua' tidak dijalankan untuk B6)

    # (7) biaya
    recs = list(log.cache.values())
    def grp(system, run, model, only=None):
        return [r for r in recs if r["system"] == system and r["run"] == run and r["model"] == model]
    cost = {"B3_32b_run1": cost_stats(grp("B3", 1, MODEL_BIG)), "B6_32b_run1": cost_stats(grp("B6", 1, MODEL_BIG))}
    for run in (2, 3):
        cost[f"B3_32b_run{run}"] = cost_stats(grp("B3", run, MODEL_BIG))
        cost[f"B6_32b_run{run}"] = cost_stats(grp("B6", run, MODEL_BIG))
    cost["B3_14b"] = cost_stats(grp("B3", 1, MODEL_SMALL))
    cost["B6_14b"] = cost_stats(grp("B6", 1, MODEL_SMALL))
    cost["total"] = cost_stats(recs)
    c3, c6 = cost["B3_32b_run1"]["calls"], cost["B6_32b_run1"]["calls"]
    n_nonex_b6 = len(nonex_vals)
    reduction = {"B3_panggilan": c3, "B6_panggilan": c6, "penurunan_semua_nilai_unik": 1 - c3 / c6,
                 "B6_panggilan_subset_nonExact": n_nonex_b6, "penurunan_vs_B6_nonExact": 1 - c3 / n_nonex_b6,
                 "kriteria_ge_60pct": (1 - c3 / c6) >= 0.6, "usd_B3": cost["B3_32b_run1"]["cost_usd"], "usd_B6": cost["B6_32b_run1"]["cost_usd"],
                 "usd_penurunan": 1 - cost["B3_32b_run1"]["cost_usd"] / cost["B6_32b_run1"]["cost_usd"]}
    provs = Counter(f"{r.get('provider')} | {r.get('model_resp')}" for r in recs)

    # tahap B3 dan presisi per tahap (jaringan_semua dan semua)
    stage = {}
    for s in ("jaringan_semua", "gabungan_semua"):
        st = Counter(stage_b3[i] for i in SETS[s])
        prec = {}
        for stg in ("exact", "fuzzy", "llm"):
            sel = [i for i in SETS[s] if stage_b3[i] == stg and preds["B3"][i] is not None]
            prec[stg] = {"n_prediksi": len(sel), "benar": sum(preds["B3"][i] == gold[i] for i in sel)}
        stage[s] = {"n_per_tahap": dict(st), "presisi_tahap": prec}

    # sirkularitas ZOOMA: sumber prediksi B5 penuh
    zsrc = Counter(f"{bp[v]['b5_full'][2]}|{bp[v]['b5_full'][1]}" for v in vals if bp[v]["b5_full"][0])
    zfaang = sum(1 for v in vals if bp[v]["b5_full"][0] and bp[v]["b5_full"][2] == "faang")

    # (8) keluaran
    with open(PROC / "main_silver_predictions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["pair_id", "species", "attribute", "raw_text", "gold_id", "silver_status", "non_exact", "stage_B3"] + [f"pred_{n}" for n in NAMES])
        for i, p in enumerate(pair):
            w.writerow([p[0], p[1], p[2], p[3], p[4], p[5], int(nonex[i]), stage_b3[i]] + [preds[n][i] or "" for n in NAMES])

    res = {"eksperimen": "exp:main-silver", "n_pasangan": len(pair), "n_nilai_unik": len(vals), "n_nonExact_nilai_unik": len(nonex_vals),
           "n_nonExact_pasangan": sum(nonex), "seed_bootstrap": BOOT_SEED, "n_bootstrap": N_BOOT, "delta": DELTA,
           "konfigurasi": {"T": T, "M": M, "k": K, "prompt": PROMPT, "model_utama": MODEL_BIG, "model_kecil": MODEL_SMALL},
           "silver_test_sha256": test_sha, "metrik": metrics, "gold_dalam_himpunan_kandidat": in_cand, "inferensi": inf,
           "replikasi_32b_nonExact": reps, "model_kecil_14b_nonExact": small, "biaya": cost, "penurunan_panggilan": reduction,
           "provider_model": dict(provs), "tahap_B3": stage, "B5_penuh_sumber_prediksi": dict(zsrc), "B5_penuh_prediksi_faang": zfaang,
           "zooma": B45["zooma_stats"], "B4_B5_versi": B45["versions"], "ukuran_set": {s: len(i) for s, i in SETS.items()},
           "waktu_dinding_s": time.time() - t_start}
    (PROC / "main_silver.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")

    ver["pasca_run"] = {"waktu_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "python": platform.python_version(),
                        "numpy": np.__version__, "rapidfuzz": rapidfuzz.__version__, "requests": requests.__version__, "pyyaml": yaml.__version__,
                        "venv_baselines": B45["versions"], "seed_bootstrap": BOOT_SEED, "seed_kandidat_llm": llm.SEED,
                        "calls_sha256": sha_file(CALLS), "predictions_sha256": sha_file(PROC / "main_silver_predictions.csv"),
                        "main_silver_json_sha256": sha_file(PROC / "main_silver.json"),
                        "catatan": "segel test dibuka setelah pra_run dicatat; tidak ada penyetelan setelah itu"}
    ver_path.write_text(yaml.safe_dump(ver, allow_unicode=True, sort_keys=False), encoding="utf-8")
    write_md(res, SETS)
    print(json.dumps({"penurunan": reduction, "total_cost": cost["total"]}, indent=1, default=str))


def write_md(res, SETS):
    m = res["metrik"]
    L = ["# Eksperimen utama Silver test (exp:main-silver)", "",
         f"Silver test {res['n_pasangan']} pasangan ({res['n_nilai_unik']} nilai unik); non-Exact {res['n_nonExact_pasangan']} pasangan "
         f"({res['n_nonExact_nilai_unik']} nilai unik). Config beku T={res['konfigurasi']['T']}, M={res['konfigurasi']['M']}, k={res['konfigurasi']['k']}, "
         f"{res['konfigurasi']['prompt']}, {res['konfigurasi']['model_utama']} (DeepInfra fp8). Bootstrap {res['n_bootstrap']} resample, seed {res['seed_bootstrap']}. "
         f"sha256 test `{res['silver_test_sha256']}`.", "",
         "Semua kolom: micro P/R/F1 (6.1); cakupan = proporsi pasangan yang diberi ID. B5-penuh sirkular terhadap Silver (pelengkap).", ""]
    for s, title in [("jaringan_semua", "Jaringan, semua item (UTAMA)"), ("jaringan_nonExact", "Jaringan, subset non-Exact (UTAMA, uji keras)"),
                     ("ras_semua", "Ras, semua item (deskriptif, n<30 untuk non-Exact)"), ("ras_nonExact", "Ras, non-Exact (deskriptif)"),
                     ("gabungan_semua", "Gabungan 617 (deskriptif)"), ("gabungan_nonExact", "Gabungan non-Exact (deskriptif)")]:
        L += [f"## {title}", "", f"n={m[s]['B1']['n']}; gold ada di himpunan kandidat: {fmt(res['gold_dalam_himpunan_kandidat'][s])}", "",
              "| Sistem | Cakupan | P | R | F1 | TP | FP | FN |", "|---|---|---|---|---|---|---|---|"]
        for n in ["B1", "B2", "B3", "B4", "B5bersih", "B5penuh", "B6"]:
            v = m[s][n]
            L.append(f"| {n} | {fmt(v['coverage'])} | {fmt(v['P'])} | {fmt(v['R'])} | {fmt(v['F1'])} | {v['TP']} | {v['FP']} | {v['FN']} |")
        L.append("")
    L += ["## Perbandingan berpasangan (dF1 = A - B)", "",
          "Keputusan memakai batas bawah CI 95% persentil (superior: > 0; non-inferior: > -0,03). Holm per himpunan atas 5 perbandingan utama.", "",
          "| Himpunan | A-B | jenis | dF1 | CI95 | lolos | b/c McNemar | p McNemar (Holm) | p boot (Holm) |", "|---|---|---|---|---|---|---|---|---|"]
    for s, d in res["inferensi"].items():
        if "perbandingan" not in d:
            continue
        for o in d["perbandingan"]:
            hm = fmt(o.get("mcnemar_p_holm"), 4) if "mcnemar_p_holm" in o else "-"
            hb = fmt(o.get("p_bootstrap_holm"), 4) if "p_bootstrap_holm" in o else "-"
            ok = {True: "ya", False: "tidak", None: "info"}[o["batas_bawah_lolos"]]
            L.append(f"| {s} (n={d['n']}; {d['peran']}) | {o['A']}-{o['B']} | {o['jenis']} | {o['dF1']:+.3f} | [{o['CI95'][0]:+.3f}, {o['CI95'][1]:+.3f}] | {ok} | "
                     f"{o['mcnemar_A_benar_B_salah']}/{o['mcnemar_A_salah_B_benar']} ({o['mcnemar_mode']}) | {fmt(o['mcnemar_p'], 4)} ({hm}) | {fmt(o.get('p_bootstrap_satu_sisi'), 4)} ({hb}) |")
    r = res["penurunan_panggilan"]
    L += ["", "## Biaya dan penurunan panggilan", "",
          f"Panggilan LLM B3 {r['B3_panggilan']} vs B6 {r['B6_panggilan']} (nilai unik): penurunan {r['penurunan_semua_nilai_unik']*100:.1f}% (kriteria >= 60%: {'LOLOS' if r['kriteria_ge_60pct'] else 'GAGAL'}); "
          f"terhadap B6 pada non-Exact saja ({r['B6_panggilan_subset_nonExact']}): {r['penurunan_vs_B6_nonExact']*100:.1f}%. USD B3 {r['usd_B3']:.5f} vs B6 {r['usd_B6']:.5f} (turun {r['usd_penurunan']*100:.1f}%).", "",
          "| Run | panggilan | retry | token prompt | token completion | USD | p50 s | p95 s |", "|---|---|---|---|---|---|---|---|"]
    for k, v in res["biaya"].items():
        L.append(f"| {k} | {v['calls']} | {v['retries']} | {v['prompt_tokens']} | {v['completion_tokens']} | {v['cost_usd']:.5f} | {fmt(v['latency_p50_s'], 2)} | {fmt(v['latency_p95_s'], 2)} |")
    L += ["", "Latensi diukur dengan 6 utas paralel; nilai absolut dapat sedikit lebih tinggi daripada panggilan tunggal.", "",
          "## Replikasi 3x (32B, subset non-Exact) dan model kecil 14B", "", "| Sistem | himpunan | F1 run1/2/3 | median | rentang |", "|---|---|---|---|---|"]
    for sysn, d in res["replikasi_32b_nonExact"].items():
        for s in ("jaringan_nonExact", "gabungan_nonExact"):
            xs = "/".join(fmt(rn[s]) for rn in d["runs"])
            L.append(f"| {sysn} | {s} | {xs} | {fmt(d[s]['median'])} | {fmt(d[s]['min'])}-{fmt(d[s]['max'])} |")
    L += ["", "Nilai dengan prediksi berbeda antar run: " + ", ".join(f"{k} {v['nilai_prediksi_berbeda_antar_run']}" for k, v in res["replikasi_32b_nonExact"].items()), "",
          "| Sistem (14B) | himpunan | n | cakupan | P | R | F1 |", "|---|---|---|---|---|---|---|"]
    for sysn, d in res["model_kecil_14b_nonExact"].items():
        for s, v in d.items():
            L.append(f"| {sysn} | {s} | {v['n']} | {fmt(v['coverage'])} | {fmt(v['P'])} | {fmt(v['R'])} | {fmt(v['F1'])} |")
    L += ["", "## Tahap B3", "", json.dumps(res["tahap_B3"], ensure_ascii=False), "",
          f"Sumber prediksi B5-penuh (nilai unik): {res['B5_penuh_sumber_prediksi']}; prediksi bersumber faang: {res['B5_penuh_prediksi_faang']}.",
          f"ZOOMA: {res['zooma']}. Provider/model: {res['provider_model']}.", "",
          "## Per spesies (jaringan; n<30 deskriptif)", "", "| Spesies | n | " + " | ".join(["B1", "B2", "B3", "B4", "B5bersih", "B5penuh", "B6"]) + " |", "|---|---|---|---|---|---|---|---|---|"]
    for s in SETS:
        if s.startswith("jaringan_") and s not in ("jaringan_semua", "jaringan_nonExact"):
            L.append(f"| {s[9:]} | {m[s]['B1']['n']} | " + " | ".join(fmt(m[s][n]['F1']) for n in ["B1", "B2", "B3", "B4", "B5bersih", "B5penuh", "B6"]) + " |")
    L.append("")
    (PROC / "main_silver.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
