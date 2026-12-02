"""Uji kering baseline B4 (text2term) dan B5 (ZOOMA) HANYA pada silver_dev.csv; menyetel dan membekukan konfigurasi di dev.
Tidak membuka silver_TEST_* maupun gold_*. B1-B3 dihitung ulang dari cache pilot g2 (tanpa panggilan LLM baru); B6 belum ada.
Jalankan dari root proyek dengan venv baseline:  experiment-data/.venv-baselines/Scripts/python.exe experiment-data/src/main/dryrun_baselines_dev.py
Keluaran: processed/dryrun_baselines_dev.{json,md}, processed/baselines_work/*, config/baselines_frozen.yaml, config/versions_baselines.yaml,
          processed/baselines_dev_predictions_{B4,B5}.csv, raw/zooma_cache/*"""
import csv, hashlib, json, platform, random, sys, time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "pilot"))
from cascade.exact import ExactMatcher                                              # noqa: E402
from cascade.fuzzy import FuzzyMatcher                                              # noqa: E402
from cascade.ontology_loader import parse_obo, vbo_candidates, uberon_candidates   # noqa: E402
from baselines import text2term_b4 as b4                                            # noqa: E402
from baselines import zooma_b5 as b5                                                # noqa: E402

SEED = 42
random.seed(SEED); np.random.seed(SEED)
PROC, CONF = ROOT / "processed", ROOT / "config"
WORK = PROC / "baselines_work"
DEV = PROC / "silver" / "silver_dev.csv"
assert "TEST" not in DEV.name and "gold" not in str(DEV).lower()
F_VBO = ROOT / "raw" / "ontology" / "vbo-2026-11-17.obo"
F_UBERON = ROOT / "raw" / "ontology" / "uberon-2026-11-05-basic.obo"
ZCACHE = ROOT / "raw" / "zooma_cache"
FROZEN = yaml.safe_load((CONF / "cascade_frozen.yaml").read_text(encoding="utf-8"))
SCORE_GRID = [float(round(x, 2)) for x in np.arange(0.0, 1.0001, 0.05)]
CONF_GRID = ["HIGH", "GOOD", "MEDIUM", "LOW"]


def sha_file(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def fmt(x): return "n/a" if x is None else f"{x:.3f}"


def prf(preds, items, sel=lambda it: True):
    """6.1: TP/FP/FN; gold selalu ID di Silver. Prediksi None = abstain."""
    tp = fp = fn = n = cov = 0
    for it, p in zip(items, preds):
        if not sel(it):
            continue
        n += 1
        cov += p is not None
        if p is None:
            fn += 1
        elif p == it["gold"]:
            tp += 1
        else:
            fp += 1; fn += 1
    P = tp / (tp + fp) if tp + fp else None
    R = tp / (tp + fn) if tp + fn else None
    F = 2 * P * R / (P + R) if P and R else 0.0
    return {"P": P, "R": R, "F1": F, "TP": tp, "FP": fp, "FN": fn, "n": n, "coverage": cov / n if n else None}


def load():
    rows = list(csv.DictReader(open(DEV, encoding="utf-8")))
    vc, uc = vbo_candidates(parse_obo(F_VBO)), uberon_candidates(parse_obo(F_UBERON))
    cand = {}
    items = []
    ex, fz = {}, {}
    for r in rows:
        key = (r["attribute"], r["species"])
        if key not in cand:
            cand[key] = vc[r["species"]] if r["attribute"] == "breed" else uc
            ex[key] = ExactMatcher(cand[key], key[0], key[1])
            fz[key] = FuzzyMatcher(cand[key], key[0], key[1])
        st, ids, _ = ex[key].match(r["raw_text"])
        it = {"pair_id": r["pair_id"], "attribute": r["attribute"], "species": r["species"], "raw": r["raw_text"],
              "gold": r["gold_id"], "exact": ids[0] if st == "match" else None, "key": key}
        it["f_id"], it["s1"], it["s2"] = fz[key].top2(r["raw_text"]) if it["exact"] is None else (None, 0, 0)
        items.append(it)
    return items, cand


def cascade_baselines(items):
    """B1 exact, B2 exact+fuzzy (T,M beku, residu kosong), B3 dari cache LLM pilot g2 (tidak ada panggilan baru)."""
    T, M, k, pr = FROZEN["T_fuzzy"], FROZEN["M_margin"], FROZEN["k"], FROZEN["prompt_id"]
    calls = {}
    for line in (PROC / "pilot_g2_calls.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            calls[(r["pair_id"], r["k"], r["prompt"])] = r["parsed_id"]
    b1, b2, b3, miss = [], [], [], 0
    for it in items:
        if it["exact"] is not None:
            b1.append(it["exact"]); b2.append(it["exact"]); b3.append(it["exact"]); continue
        b1.append(None)
        if it["f_id"] and it["s1"] >= T and it["s1"] - it["s2"] >= M:
            b2.append(it["f_id"]); b3.append(it["f_id"]); continue
        b2.append(None)
        pid = calls.get((it["pair_id"], k, pr), "MISSING")
        if pid == "MISSING":
            miss += 1; pid = None
        b3.append(None if pid in (None, "NONE") else pid)
    return {"B1": b1, "B2": b2, "B3": b3}, miss


def run_b4(items, cand):
    """Peringkat-1 text2term per mapper per (atribut,spesies); di-cache ke baselines_work/b4_raw.json."""
    cache_f = WORK / "b4_raw.json"
    if cache_f.exists():
        return json.loads(cache_f.read_text(encoding="utf-8"))
    out = {m: {} for m in b4.MAPPERS}
    by_key = defaultdict(list)
    for it in items:
        by_key[it["key"]].append(it)
    for key, its in by_key.items():
        owl = WORK / f"cand_{key[0]}_{key[1] if key[0] == 'breed' else 'all'}.owl"
        if not owl.exists():
            b4.obo_to_owl(cand[key], owl)
        for m in b4.MAPPERS:
            t0 = time.time()
            res = b4.run_mapper([i["raw"] for i in its], owl, m)
            for i in its:
                out[m][i["pair_id"]] = list(res[i["raw"]])
            print(f"B4 {m} {key} {len(its)} item {time.time()-t0:.1f}s", flush=True)
    WORK.mkdir(parents=True, exist_ok=True)
    cache_f.write_text(json.dumps(out), encoding="utf-8")
    return out


def run_b5(items, cand):
    """Satu permintaan per (raw,atribut,filter); respons dicache. -> resp[(raw,attr,filter)] dan statistik galat."""
    sess = __import__("requests").Session()
    resp, stats = {}, Counter()
    uniq = sorted({(it["raw"], it["attribute"]) for it in items})
    for n, (raw, at) in enumerate(uniq, 1):
        for flt in (False, True):
            d = b5.query(raw, at, flt, ZCACHE, sess)
            resp[(raw, at, flt)] = d
            stats["cache" if d["from_cache"] else "jaringan"] += 1
            if d.get("status") != 200:
                stats[f"status_{d.get('status')}"] += 1
                if d.get("error"):
                    stats["galat:" + d["error"][:60]] += 1
        if n % 50 == 0:
            print(f"B5 {n}/{len(uniq)} {dict(stats)}", flush=True)
    return resp, stats


def pick(grid, order_key):
    return sorted(grid, key=order_key)[0]


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    items, cand = load()
    cand_ids = {k: {t["id"] for t in v} for k, v in cand.items()}
    n_non_exact = sum(it["exact"] is None for it in items)
    nonexact = lambda it: it["exact"] is None  # noqa: E731
    base, miss = cascade_baselines(items)
    report = {"n_dev": len(items), "n_non_exact": n_non_exact, "silver_dev_sha256": sha_file(DEV), "cache_B3_hilang": miss,
              "seed": SEED, "python": platform.python_version()}
    systems = {}

    # ---- B4
    r4 = run_b4(items, cand)
    g4 = []
    for m in b4.MAPPERS:
        for s in SCORE_GRID:
            preds = []
            for it in items:
                pid, sc = r4[m][it["pair_id"]]
                preds.append(pid if pid is not None and sc >= s else None)
            g4.append({"mapper": m, "min_score": s, **prf(preds, items)})
    best4 = pick(g4, lambda g: (-g["F1"], -g["min_score"], b4.MAPPERS.index(g["mapper"])))
    near4 = sum(best4["F1"] - g["F1"] <= 0.005 for g in g4)
    preds4 = [r4[best4["mapper"]][it["pair_id"]][0] if r4[best4["mapper"]][it["pair_id"]][1] >= best4["min_score"] else None for it in items]
    systems["B4"] = preds4

    # ---- B5
    resp, zstats = run_b5(items, cand)
    g5 = []
    for flt in (False, True):
        for restrict in (False, True):
            for mc in CONF_GRID:
                preds = [b5.predict(resp[(it["raw"], it["attribute"], flt)], it["attribute"], mc,
                                    cand_ids[it["key"]] if restrict else None)[0] for it in items]
                g5.append({"onto_filter": flt, "restrict_candidates": restrict, "min_confidence": mc, **prf(preds, items)})
    best5 = pick(g5, lambda g: (-g["F1"], CONF_GRID.index(g["min_confidence"]), g["onto_filter"], g["restrict_candidates"]))
    near5 = sum(best5["F1"] - g["F1"] <= 0.005 for g in g5)
    preds5, srcs = [], Counter()
    for it in items:
        pid, conf, src = b5.predict(resp[(it["raw"], it["attribute"], best5["onto_filter"])], it["attribute"], best5["min_confidence"],
                                    cand_ids[it["key"]] if best5["restrict_candidates"] else None)
        preds5.append(pid)
        if pid:
            srcs[f"{src}|{conf}"] += 1
    systems["B5"] = preds5
    z_http = Counter(d.get("status") for d in resp.values())
    z_any_target = sum(bool(b5.annotations(resp[(it["raw"], it["attribute"], False)], it["attribute"])) for it in items)
    z_any_target_f = sum(bool(b5.annotations(resp[(it["raw"], it["attribute"], True)], it["attribute"])) for it in items)

    # diagnosis sirkularitas (tanpa penyetelan): B5 dengan konfigurasi beku, anotasi bersumber `faang` dibuang
    pn = [b5.predict(resp[(it["raw"], it["attribute"], best5["onto_filter"])], it["attribute"], best5["min_confidence"],
                     cand_ids[it["key"]] if best5["restrict_candidates"] else None, exclude_sources=("faang",))[0] for it in items]
    nofaang = {"semua": prf(pn, items), "non_exact": prf(pn, items, lambda it: it["exact"] is None)}
    systems = {**base, **systems}
    summary = {}
    for name, preds in systems.items():
        summary[name] = {"semua": prf(preds, items),
                         "non_exact": prf(preds, items, nonexact),
                         "breed": prf(preds, items, lambda it: it["attribute"] == "breed"),
                         "tissue": prf(preds, items, lambda it: it["attribute"] == "tissue")}
    # tumpang tindih B4/B5 dengan benar (non-Exact) untuk diagnosis
    diag = {}
    for name in ("B4", "B5"):
        ne = [(it, p) for it, p in zip(items, systems[name]) if nonexact(it)]
        diag[name] = {"non_exact_benar": sum(p == it["gold"] for it, p in ne), "non_exact_salah": sum(p is not None and p != it["gold"] for it, p in ne),
                      "non_exact_abstain": sum(p is None for it, p in ne)}

    # tulis prediksi (format = (species, attribute, raw_text) -> ID tunggal atau kosong)
    for name in ("B4", "B5"):
        with open(PROC / f"baselines_dev_predictions_{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["pair_id", "species", "attribute", "raw_text", "pred_id", "system"])
            for it, p in zip(items, systems[name]):
                w.writerow([it["pair_id"], it["species"], it["attribute"], it["raw"], p or "", name])

    frozen = {
        "dibekukan_dari": "dryrun_baselines_dev.py (silver_dev.csv saja)",
        "B4_text2term": {"versi_text2term": b4.versions()["text2term"], "mapper": best4["mapper"], "min_score": best4["min_score"],
                         "max_mappings_prediksi": 1, "ngram_tfidf": "char_wb n=3 (tetap di text2term 4.1.2, tidak dapat dikonfigurasi)",
                         "ntop_internal_tfidf": 50, "sinonim": "label + EXACT (bawaan text2term)",
                         "target": "kandidat cascade identik (VBO per spesies; UBERON anatomical entity) dari OBO terkunci diubah ke OWL turunan",
                         "grid": {"mapper": b4.MAPPERS, "min_score": SCORE_GRID}, "konfigurasi_dicoba": len(g4)},
        "B5_zooma": {"endpoint": b5.BASE, "propertyType": "= atribut (breed|tissue)", "filter_ontologi": best5["onto_filter"],
                     "batasi_ke_kandidat": best5["restrict_candidates"], "min_confidence": best5["min_confidence"],
                     "aturan_prediksi": "anotasi ID VBO (breed)/UBERON (tissue) pertama menurut urutan respons dengan keyakinan >= min_confidence",
                     "konfigurasi_dicoba": len(g5), "rate_limit_detik": b5.MIN_INTERVAL, "cache": "raw/zooma_cache (kunci = sha256 URL)"},
        "seed": SEED,
        "ontologi": FROZEN["ontologi"],
        "silver_dev_sha256": sha_file(DEV),
        "silver_test_dan_gold_dibuka": False,
    }
    (CONF / "baselines_frozen.yaml").write_text(yaml.safe_dump(frozen, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (CONF / "versions_baselines.yaml").write_text(yaml.safe_dump({
        "dibangkitkan_oleh": "src/main/dryrun_baselines_dev.py", "python": platform.python_version(), "pip_lock": "config/requirements_baselines.lock",
        "venv": "experiment-data/.venv-baselines (tidak di-commit)", "pustaka": b4.versions(),
        "catatan_kompatibilitas": ["text2term==4.1.2 dipasang --no-deps; dependensi pin lama tidak punya wheel Python 3.13, dipakai versi modern",
                                   "shim sparse_dot_topn.awesome_cossim_topn dan rapidfuzz.string_metric (lihat src/baselines/text2term_b4.py)",
                                   "OBO terkunci diubah ke OWL/RDF-XML turunan (Owlready2 tidak membaca OBO)"],
        "ontologi": FROZEN["ontologi"], "zooma": {"base": b5.BASE, "tanggal_akses": time.strftime("%Y-%m-%d", time.gmtime())}},
        allow_unicode=True, sort_keys=False), encoding="utf-8")

    report.update({"B4": {"terpilih": best4, "setara_dalam_0.005": near4, "grid_top5": sorted(g4, key=lambda g: -g["F1"])[:5]},
                   "B5": {"terpilih": best5, "setara_dalam_0.005": near5, "grid": g5, "sumber_anotasi_terpilih": dict(srcs),
                          "http_status": {str(k): v for k, v in z_http.items()}, "stat_permintaan": dict(zstats),
                          "item_dengan_ID_target_tanpa_filter": z_any_target, "item_dengan_ID_target_filter": z_any_target_f},
                   "ringkasan": summary, "B5_tanpa_sumber_faang_diagnostik": nofaang, "diagnosis_non_exact": diag, "versi": b4.versions(), "grid_B4_penuh": g4})
    (PROC / "dryrun_baselines_dev.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")

    L = ["# Uji kering baseline B4/B5 (dev Silver saja)", "",
         f"Dev {len(items)} pasangan; non-Exact {n_non_exact}. Test dan Gold tidak dibuka. Seed {SEED}. Cache B3 hilang: {miss}.", "",
         "## Konfigurasi beku (disetel di dev; file `config/baselines_frozen.yaml`)", "",
         f"- B4 text2term {b4.versions()['text2term']}: mapper={best4['mapper']}, min_score={best4['min_score']}, prediksi=peringkat-1; {len(g4)} konfigurasi dicoba, {near4} dalam 0,005 F1 dari terbaik.",
         f"- B5 ZOOMA: filter_ontologi={best5['onto_filter']}, batasi_ke_kandidat={best5['restrict_candidates']}, min_confidence={best5['min_confidence']}; {len(g5)} konfigurasi dicoba, {near5} dalam 0,005 F1.", "",
         "## Metrik dev (micro; 6.1)", "", "| Sistem | Himpunan | n | Cakupan | P | R | F1 | TP | FP | FN |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name in ("B1", "B2", "B3", "B4", "B5"):
        for h in ("semua", "non_exact", "breed", "tissue"):
            v = summary[name][h]
            L.append(f"| {name} | {h} | {v['n']} | {fmt(v['coverage'])} | {fmt(v['P'])} | {fmt(v['R'])} | {fmt(v['F1'])} | {v['TP']} | {v['FP']} | {v['FN']} |")
    L += ["", "B6 (Full-LLM) belum dijalankan. B3 dihitung ulang dari cache panggilan pilot g2 (tanpa panggilan LLM baru).", "",
          "## B4: 5 konfigurasi terbaik", "", "| mapper | min_score | P | R | F1 | cakupan |", "|---|---|---|---|---|---|"]
    for g in sorted(g4, key=lambda g: -g["F1"])[:5]:
        L.append(f"| {g['mapper']} | {g['min_score']} | {fmt(g['P'])} | {fmt(g['R'])} | {fmt(g['F1'])} | {fmt(g['coverage'])} |")
    L += ["", "## B5: grid", "", "| filter | batasi_kandidat | min_conf | P | R | F1 | cakupan |", "|---|---|---|---|---|---|---|"]
    for g in g5:
        L.append(f"| {g['onto_filter']} | {g['restrict_candidates']} | {g['min_confidence']} | {fmt(g['P'])} | {fmt(g['R'])} | {fmt(g['F1'])} | {fmt(g['coverage'])} |")
    L += ["", f"ZOOMA: status HTTP {dict(z_http)}; permintaan {dict(zstats)}; item dengan ID target (tanpa filter) {z_any_target}/{len(items)}, "
          f"(filter ontologi) {z_any_target_f}/{len(items)}; sumber/keyakinan prediksi terpilih {dict(srcs)}.", "",
          f"Diagnostik B5 tanpa anotasi sumber `faang` (konfigurasi beku, tidak disetel ulang): semua F1 {fmt(nofaang['semua']['F1'])} (P {fmt(nofaang['semua']['P'])}, R {fmt(nofaang['semua']['R'])}, cakupan {fmt(nofaang['semua']['coverage'])}); non-Exact F1 {fmt(nofaang['non_exact']['F1'])} (P {fmt(nofaang['non_exact']['P'])}, R {fmt(nofaang['non_exact']['R'])}, cakupan {fmt(nofaang['non_exact']['coverage'])}).", "",
          f"Diagnosis non-Exact ({n_non_exact}): {diag}", "",
          "## Kendala", "",
          "- text2term 4.1.2 tidak terpasang utuh di Python 3.13: dependensi pin lama dilonggarkan, dua shim kompatibilitas, dan OBO dikonversi ke OWL (lihat docstring `text2term_b4.py`). n-gram TF-IDF tetap trigram (tidak dapat dikonfigurasi).",
          "- Penyetelan B4/B5 memakai metrik yang sama dengan cascade (F1 dev) pada 254 item dengan 86% diselesaikan Exact, sehingga F1 keseluruhan dominan oleh item mudah; lihat himpunan non-Exact.",
          "- ZOOMA memakai sumber kurasi (mis. FAANG/BioSamples) yang dapat memuat pasangan Silver yang sama: risiko sirkularitas terhadap Silver (label FAANG). Periksa sumber anotasi di atas sebelum menafsirkan B5 di test.",
          "- Hasil ZOOMA bergantung pada layanan hidup dan datagenerasinya (`generatedDate` dalam respons); cache menjamin ulang identik, bukan kekekalan layanan.", ""]
    (PROC / "dryrun_baselines_dev.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L[:40]))


if __name__ == "__main__":
    main()
