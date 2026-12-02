"""Gold TANPA label (03 Bagian 14 butir 13): B1-B6 pada 288 istilah, konfigurasi beku, tanpa penyetelan.
Jalankan dari root proyek: python experiment-data/src/main/run_main_gold_unlabeled.py
Input HANYA kolom term_id/species/attribute/raw_text/n_records dari gold_sample_manifest.csv (kolom lain tidak dibaca).
Keluaran: processed/main_gold_unlabeled.{json,md}, main_gold_unlabeled_calls.jsonl, config/versions_main_gold.yaml.
TANPA P/R/F1 dan TANPA klaim akurasi. Logika dipakai ulang dari run_main_silver.py (run_llm_batch, Logger, cost_stats) dan run_main_b45_test.py."""
import csv, itertools, json, os, platform, subprocess, sys, time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_main_silver as rms                                    # noqa: E402  (impor tidak menjalankan apa pun)
from run_main_silver import (ExactMatcher, FuzzyMatcher, parse_obo, vbo_candidates, uberon_candidates, llm, yaml, np,
                             rapidfuzz, requests, sha_file, fmt, cost_stats, Logger, run_llm_batch,
                             PROC, CONF, PROJ, F_VBO, F_UBERON, T, M, K, PROMPT, MODEL_BIG, VENV_PY, WORK)

MANIFEST = PROC / "gold" / "gold_sample_manifest.csv"
CALLS = PROC / "main_gold_unlabeled_calls.jsonl"
COLS = ["term_id", "species", "attribute", "raw_text", "n_records"]
NAMES = ["B1", "B2", "B3", "B4", "B5bersih", "B5penuh", "B6"]


def main():
    t0 = time.time()
    rows = [{c: r[c] for c in COLS} for r in csv.DictReader(open(MANIFEST, encoding="utf-8"))]
    assert len(rows) == 288
    llm.load_dotenv(PROJ)
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit("OPENROUTER_API_KEY tidak ada")
    vc, uc = vbo_candidates(parse_obo(F_VBO)), uberon_candidates(parse_obo(F_UBERON))
    ex, fz, V = {}, {}, {}
    for r in rows:
        kk = (r["species"], r["attribute"], r["raw_text"])
        if kk in V:
            continue
        ak = (r["attribute"], r["species"])
        if ak not in ex:
            terms = vc[r["species"]] if r["attribute"] == "breed" else uc
            ex[ak], fz[ak] = ExactMatcher(terms, r["attribute"], r["species"]), FuzzyMatcher(terms, r["attribute"], r["species"])
        st, ids, _ = ex[ak].match(r["raw_text"])
        d = {"pair_id": r["term_id"], "species": r["species"], "attribute": r["attribute"], "raw": r["raw_text"],
             "exact": ids[0] if st == "match" else None, "exact_status": st}
        d["f_id"], d["s1"], d["s2"] = fz[ak].top2(r["raw_text"]) if d["exact"] is None else (None, 0.0, 0.0)
        d["fuzzy_ok"] = d["exact"] is None and bool(d["f_id"]) and d["s1"] >= T and d["s1"] - d["s2"] >= M
        d["cands"] = [(i, lab) for i, lab, _s in fz[ak].topk(r["raw_text"], K)]
        V[kk] = d
    vals = list(V)
    print(f"{len(rows)} istilah, {len(vals)} nilai unik", flush=True)

    # B4/B5 (venv baseline, konfigurasi beku, cache ZOOMA yang ada; kueri baru ditambahkan ke cache)
    b45_out = WORK / "main_gold_b45.json"
    if not b45_out.exists():
        vf = WORK / "main_gold_values.json"
        vf.write_text(json.dumps([list(v) for v in vals], ensure_ascii=False), encoding="utf-8")
        res = subprocess.run([str(VENV_PY), str(HERE / "run_main_b45_test.py"), str(vf), str(b45_out)], cwd=str(PROJ))
        if res.returncode != 0:
            raise SystemExit("subprocess B4/B5 gagal (lapor peneliti; jangan ganti diam-diam)")
    B45 = json.loads(b45_out.read_text(encoding="utf-8"))
    bp = {tuple(json.loads(k)): v for k, v in B45["preds"].items()}

    # LLM run 1, model utama
    log = Logger(CALLS)
    llm_b3 = [v for v in vals if V[v]["exact"] is None and not V[v]["fuzzy_ok"]]
    b3_llm = run_llm_batch(log, key, "B3", 1, MODEL_BIG, llm_b3, V)
    b6_llm = run_llm_batch(log, key, "B6", 1, MODEL_BIG, vals, V)

    def pred(v, n):
        d = V[v]
        if n == "B1": return d["exact"]
        if n == "B2": return d["exact"] or (d["f_id"] if d["fuzzy_ok"] else None)
        if n == "B3": return d["exact"] or (d["f_id"] if d["fuzzy_ok"] else b3_llm[v])
        if n == "B4": return bp[v]["b4_id"]
        if n == "B5bersih": return bp[v]["b5_clean"][0]
        if n == "B5penuh": return bp[v]["b5_full"][0]
        return b6_llm[v]

    items = [(r["term_id"], r["species"], r["attribute"], r["raw_text"], int(r["n_records"])) for r in rows]
    P = {n: [pred((s, a, t), n) for _, s, a, t, _ in items] for n in NAMES}
    stage = []
    for _, s, a, t, _ in items:
        d = V[(s, a, t)]
        stage.append("exact" if d["exact"] else "fuzzy" if d["fuzzy_ok"] else ("llm" if b3_llm[(s, a, t)] else "abstain"))
    attr = [i[2] for i in items]
    spec = [i[1] for i in items]

    def cov(idx): return {n: (sum(P[n][i] is not None for i in idx) / len(idx) if idx else None) for n in NAMES}
    groups = {"semua": list(range(len(items)))}
    for a in ("breed", "tissue"):
        groups[a] = [i for i in range(len(items)) if attr[i] == a]
    for a in ("breed", "tissue"):
        for s in sorted(set(spec)):
            groups[f"{a}|{s}"] = [i for i in range(len(items)) if attr[i] == a and spec[i] == s]
    coverage = {g: {"n": len(ix), **cov(ix)} for g, ix in groups.items()}
    stage_dist = {g: dict(Counter(stage[i] for i in ix)) for g, ix in groups.items()}
    agree = {}
    for a, b in itertools.combinations(NAMES, 2):
        same = sum(P[a][i] == P[b][i] for i in range(len(items)))
        both = [i for i in range(len(items)) if P[a][i] is not None and P[b][i] is not None]
        sb = sum(P[a][i] == P[b][i] for i in both)
        agree[f"{a}-{b}"] = {"sepakat_semua_item": same / len(items), "n_keduanya_prediksi": len(both),
                             "sepakat_di_keduanya_prediksi": sb / len(both) if both else None}
    nonex_idx = [i for i in range(len(items)) if stage[i] != "exact"]
    agree_nonex = {f"{a}-{b}": (sum(P[a][i] == P[b][i] for i in nonex_idx) / len(nonex_idx) if nonex_idx else None)
                   for a, b in itertools.combinations(NAMES, 2)}
    all_same = sum(len({P[n][i] for n in NAMES}) == 1 and P["B1"][i] is not None for i in range(len(items)))
    recs = list(log.cache.values())
    g = lambda s: [r for r in recs if r["system"] == s and r["run"] == 1 and r["model"] == MODEL_BIG]
    cost = {"B3": cost_stats(g("B3")), "B6": cost_stats(g("B6")), "total": cost_stats(recs)}
    c3, c6 = cost["B3"]["calls"], cost["B6"]["calls"]
    red = {"B3_panggilan": c3, "B6_panggilan": c6, "penurunan": 1 - c3 / c6, "kriteria_ge_60pct": (1 - c3 / c6) >= 0.6,
           "usd_B3": cost["B3"]["cost_usd"], "usd_B6": cost["B6"]["cost_usd"],
           "usd_penurunan": (1 - cost["B3"]["cost_usd"] / cost["B6"]["cost_usd"]) if cost["B6"]["cost_usd"] else None,
           "nilai_non_exact": sum(V[v]["exact"] is None for v in vals)}
    provs = Counter(f"{r.get('provider')} | {r.get('model_resp')}" for r in recs)
    zsrc = Counter(f"{bp[v]['b5_full'][2]}|{bp[v]['b5_full'][1]}" for v in vals if bp[v]["b5_full"][0])
    with open(PROC / "main_gold_unlabeled_predictions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["term_id", "species", "attribute", "raw_text", "n_records", "stage_B3"] + [f"pred_{n}" for n in NAMES])
        for i, it in enumerate(items):
            w.writerow(list(it) + [stage[i]] + [P[n][i] or "" for n in NAMES])
    res = {"eksperimen": "exp:main-gold-unlabeled", "catatan": "TANPA label; tanpa P/R/F1; tanpa klaim akurasi",
           "n_istilah": len(items), "n_nilai_unik": len(vals), "n_records_total": sum(i[4] for i in items),
           "konfigurasi": {"T": T, "M": M, "k": K, "prompt": PROMPT, "model": MODEL_BIG}, "cakupan_prediksi": coverage,
           "tahap_B3": stage_dist, "kesepakatan_berpasangan": agree, "kesepakatan_non_exact_semua_item": agree_nonex,
           "n_istilah_ketujuh_sistem_sama_dan_terisi": all_same, "biaya": cost, "penurunan_panggilan": red,
           "provider_model": dict(provs), "B5_penuh_sumber_prediksi": dict(zsrc),
           "B5_penuh_prediksi_faang": sum(1 for v in vals if bp[v]["b5_full"][0] and bp[v]["b5_full"][2] == "faang"),
           "zooma": B45["zooma_stats"], "B4_B5_versi": B45["versions"], "waktu_dinding_s": time.time() - t0}
    (PROC / "main_gold_unlabeled.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    write_md(res)
    ver = {"eksperimen": "exp:main-gold-unlabeled", "dibangkitkan_oleh": "src/main/run_main_gold_unlabeled.py",
           "waktu_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "python": platform.python_version(),
           "numpy": np.__version__, "rapidfuzz": rapidfuzz.__version__, "requests": requests.__version__, "pyyaml": yaml.__version__,
           "venv_baselines": B45["versions"], "seed_kandidat_llm": llm.SEED,
           "sha256": {p: sha_file(q) for p, q in {"manifest": MANIFEST, "cascade_frozen": CONF / "cascade_frozen.yaml",
                      "baselines_frozen": CONF / "baselines_frozen.yaml", "vbo": F_VBO, "uberon": F_UBERON,
                      "skrip": Path(__file__), "calls": CALLS, "predictions": PROC / "main_gold_unlabeled_predictions.csv",
                      "json": PROC / "main_gold_unlabeled.json"}.items()},
           "catatan": "input manifest hanya 5 kolom non-anotasi; tanpa penyetelan"}
    (CONF / "versions_main_gold.yaml").write_text(yaml.safe_dump(ver, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(json.dumps({"penurunan": red, "cost": cost["total"], "cakupan": coverage["semua"], "tahap": stage_dist["semua"]}, indent=1, default=str))


def write_md(r):
    L = ["# Gold tanpa label (exp:main-gold-unlabeled)", "",
         f"{r['n_istilah']} istilah ({r['n_nilai_unik']} nilai unik; {r['n_records_total']} rekaman). Config beku T={r['konfigurasi']['T']}, M={r['konfigurasi']['M']}, "
         f"k={r['konfigurasi']['k']}, {r['konfigurasi']['prompt']}, {r['konfigurasi']['model']} (DeepInfra fp8). TANPA label: tidak ada P/R/F1 dan tidak ada klaim akurasi; "
         "kesepakatan antar sistem bukan ukuran kebenaran.", "", "## Cakupan prediksi (proporsi istilah diberi ID)", "",
         "| Kelompok | n | " + " | ".join(NAMES) + " |", "|---|---|" + "---|" * len(NAMES)]
    for g, d in r["cakupan_prediksi"].items():
        L.append(f"| {g} | {d['n']} | " + " | ".join(fmt(d[n]) for n in NAMES) + " |")
    L += ["", "## Tahap penyelesaian B3 (jumlah istilah)", "", "| Kelompok | exact | fuzzy | llm | abstain |", "|---|---|---|---|---|"]
    for g, d in r["tahap_B3"].items():
        L.append(f"| {g} | " + " | ".join(str(d.get(s, 0)) for s in ("exact", "fuzzy", "llm", "abstain")) + " |")
    L += ["", "## Kesepakatan berpasangan (ID sama)", "",
          "| Pasangan | sepakat semua item | n keduanya prediksi | sepakat di keduanya prediksi | sepakat pada non-Exact (semua item) |", "|---|---|---|---|---|"]
    for k, d in r["kesepakatan_berpasangan"].items():
        L.append(f"| {k} | {fmt(d['sepakat_semua_item'])} | {d['n_keduanya_prediksi']} | {fmt(d['sepakat_di_keduanya_prediksi'])} | {fmt(r['kesepakatan_non_exact_semua_item'][k])} |")
    L += ["", f"Istilah dengan ketujuh sistem memberi ID sama: {r['n_istilah_ketujuh_sistem_sama_dan_terisi']}. 'Sepakat semua item' menghitung dua abstain sebagai sepakat.", "",
          "## Panggilan LLM dan biaya", ""]
    p = r["penurunan_panggilan"]
    L += [f"B3 {p['B3_panggilan']} vs B6 {p['B6_panggilan']} panggilan: penurunan {p['penurunan']*100:.1f}% (kriteria >= 60%: {'LOLOS' if p['kriteria_ge_60pct'] else 'GAGAL'}). "
          f"USD B3 {p['usd_B3']:.5f} vs B6 {p['usd_B6']:.5f}.", "",
          "| Sistem | panggilan | retry | token prompt | token completion | USD | p50 s | p95 s |", "|---|---|---|---|---|---|---|---|"]
    for k, v in r["biaya"].items():
        L.append(f"| {k} | {v['calls']} | {v['retries']} | {v['prompt_tokens']} | {v['completion_tokens']} | {v['cost_usd']:.5f} | {fmt(v['latency_p50_s'], 2)} | {fmt(v['latency_p95_s'], 2)} |")
    L += ["", f"Provider/model: {r['provider_model']}. ZOOMA: {r['zooma']}. B5-penuh prediksi bersumber faang: {r['B5_penuh_prediksi_faang']}.", ""]
    (PROC / "main_gold_unlabeled.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
