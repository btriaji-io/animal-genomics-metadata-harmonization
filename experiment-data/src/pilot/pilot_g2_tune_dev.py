"""Pilot (g2): penyetelan dev Silver (T_fuzzy, M_margin, k, prompt) lalu pembekuan konfigurasi cascade (03 Bagian 8.3g).
Hanya membaca silver_dev.csv; TIDAK menyentuh split test maupun Gold.
LLM dipanggil sekali per (item dev non-Exact, k, prompt) dan di-cache di processed/pilot_g2_calls.jsonl;
seluruh grid ambang disimulasikan offline. `--offline` hanya membangun ulang laporan dari cache (tanpa jaringan).
Keluaran: processed/pilot_g2.{json,md}, processed/pilot_g2_calls.jsonl, config/cascade_frozen.yaml, config/versions_pilot_g2.yaml"""
import argparse, csv, hashlib, json, os, sys
from collections import Counter
from pathlib import Path

import rapidfuzz
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROJ = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))
from cascade.exact import ExactMatcher                         # noqa: E402
from cascade.fuzzy import FuzzyMatcher                         # noqa: E402
from cascade.ontology_loader import parse_obo, vbo_candidates, uberon_candidates  # noqa: E402
from cascade import llm                                        # noqa: E402

PROC, CONF = ROOT / "processed", ROOT / "config"
DEV = PROC / "silver" / "silver_dev.csv"
CALLS = PROC / "pilot_g2_calls.jsonl"
F_VBO = ROOT / "raw" / "ontology" / "vbo-2026-11-17.obo"
F_UBERON = ROOT / "raw" / "ontology" / "uberon-2026-11-05-basic.obo"
assert "TEST" not in DEV.name and "gold" not in str(DEV).lower()

T_GRID = list(range(80, 99, 2))
M_GRID = [0, 5, 10]
K_GRID = [5, 10, 20]
PROMPTS = ["P1", "P2"]
PREC_MIN = 0.95
MAX_COST_STOP = 1.0


def sha(b): return hashlib.sha256(b).hexdigest()
def sha_file(p): return sha(Path(p).read_bytes())


def load_items():
    rows = list(csv.DictReader(open(DEV, encoding="utf-8")))
    vbo, ub = parse_obo(F_VBO), parse_obo(F_UBERON)
    vc, uc = vbo_candidates(vbo), uberon_candidates(ub)
    ex, fz = {}, {}
    items = []
    for r in rows:
        key = (r["attribute"], r["species"])
        if key not in ex:
            terms = vc[r["species"]] if r["attribute"] == "breed" else uc
            ex[key] = ExactMatcher(terms, r["attribute"], r["species"])
            fz[key] = FuzzyMatcher(terms, r["attribute"], r["species"])
        st, ids, _ = ex[key].match(r["raw_text"])
        it = {"pair_id": r["pair_id"], "attribute": r["attribute"], "species": r["species"], "raw": r["raw_text"],
              "gold": r["gold_id"], "exact": ids[0] if st == "match" else None, "exact_status": st}
        if it["exact"] is None:
            it["f_id"], it["s1"], it["s2"] = fz[key].top2(r["raw_text"])
            it["cands"] = fz[key].topk(r["raw_text"], max(K_GRID))
        items.append(it)
    return items, {"vbo_terms": sum(len(v) for v in vc.values()), "uberon_terms": len(uc)}


def read_cache():
    out = {}
    if CALLS.exists():
        for line in CALLS.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                out[(r["pair_id"], r["k"], r["prompt"])] = r
    return out


def run_calls(items, cache, limit):
    llm.load_dotenv(PROJ)
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit("OPENROUTER_API_KEY tidak ada di .env/environment")
    total = sum(r.get("cost_usd") or 0 for r in cache.values())
    todo = [(it, k, p) for it in items if it["exact"] is None for k in K_GRID for p in PROMPTS
            if (it["pair_id"], k, p) not in cache]
    if limit:
        todo = todo[:limit]
    print(f"panggilan tersisa: {len(todo)}; biaya cache ${total:.4f}")
    with open(CALLS, "a", encoding="utf-8") as f:
        for n, (it, k, p) in enumerate(todo, 1):
            cands = [(i, lab) for i, lab, _ in it["cands"][:k]]
            msgs = llm.build_messages(it["pair_id"], it["species"], it["attribute"], it["raw"], cands, k, p)
            resp, lat, retry, err = llm.call_llm(msgs, [c[0] for c in cands], key)
            if resp is None:
                raise SystemExit(f"HTTP error pair={it['pair_id']} k={k} {p}: {err} (jangan ganti model diam-diam; lapor peneliti)")
            raw = resp["choices"][0]["message"].get("content") or ""
            u = resp.get("usage") or {}
            try:
                parsed = json.loads(raw).get("id")
            except Exception:
                parsed = None
            cost = u.get("cost") or 0.0
            total += cost
            rec = {"pair_id": it["pair_id"], "k": k, "prompt": p, "model": llm.MODEL_UTAMA, "provider": resp.get("provider"),
                   "model_resp": resp.get("model"), "prompt_hash": sha(json.dumps(msgs, sort_keys=True, ensure_ascii=False).encode()),
                   "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                   "latency_s": round(lat, 3), "raw_response": raw, "parsed_id": parsed, "retry": retry, "cost_usd": cost,
                   "finish_reason": resp["choices"][0].get("finish_reason")}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            cache[(it["pair_id"], k, p)] = rec
            if n % 50 == 0:
                print(n, f"${total:.4f}")
            if total > MAX_COST_STOP:
                raise SystemExit(f"biaya > ${MAX_COST_STOP}: berhenti")


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else 0.0
    return p, r, f


def simulate(items, cache, T, M, k, prompt):
    preds = []
    for it in items:
        if it["exact"] is not None:
            preds.append((it["exact"], "exact"))
            continue
        if it["f_id"] and it["s1"] >= T and it["s1"] - it["s2"] >= M:
            preds.append((it["f_id"], "fuzzy"))
            continue
        pid = cache[(it["pair_id"], k, prompt)]["parsed_id"]
        preds.append((None if pid in (None, "NONE") else pid, "llm"))
    return preds


def score(items, preds, sel=lambda it: True):
    tp = fp = fn = 0
    for it, (p, _st) in zip(items, preds):
        if not sel(it):
            continue
        if p is None:
            fn += 1
        elif p == it["gold"]:
            tp += 1
        else:
            fp += 1
            fn += 1
    return prf(tp, fp, fn) + (tp, fp, fn)


def fmt(x): return "n/a" if x is None else f"{x:.3f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    items, onto = load_items()
    cache = read_cache()
    if not a.offline:
        run_calls(items, cache, a.limit)
    need = [(it["pair_id"], k, p) for it in items if it["exact"] is None for k in K_GRID for p in PROMPTS]
    miss = [x for x in need if x not in cache]
    if miss:
        print(f"cache belum lengkap ({len(miss)} panggilan); jalankan tanpa --limit/--offline sampai lengkap")
        return

    non_exact = [it for it in items if it["exact"] is None]
    recall_k = {k: sum(any(c[0] == it["gold"] for c in it["cands"][:k]) for it in non_exact) / len(non_exact) for k in K_GRID}
    ex_res = [it for it in items if it["exact"] is not None]
    exact_prec = sum(it["exact"] == it["gold"] for it in ex_res) / len(ex_res) if ex_res else None

    grid = []
    for T in T_GRID:
        for M in M_GRID:
            acc = [it for it in non_exact if it["f_id"] and it["s1"] >= T and it["s1"] - it["s2"] >= M]
            fprec = sum(it["f_id"] == it["gold"] for it in acc) / len(acc) if acc else None
            for k in K_GRID:
                for pr in PROMPTS:
                    preds = simulate(items, cache, T, M, k, pr)
                    P, R, F, tp, fp, fn = score(items, preds)
                    grid.append({"T": T, "M": M, "k": k, "prompt": pr, "n_fuzzy": len(acc), "fuzzy_precision": fprec,
                                 "P": P, "R": R, "F1": F, "llm_calls": sum(1 for _, st in preds if st == "llm")})
    ok = [g for g in grid if g["fuzzy_precision"] is not None and g["fuzzy_precision"] >= PREC_MIN]
    deviasi = not ok
    pool = ok if ok else [g for g in grid if g["fuzzy_precision"] is not None]
    if deviasi:
        best_fp = max(g["fuzzy_precision"] for g in pool)
        pool = [g for g in pool if g["fuzzy_precision"] == best_fp]
    pr_rank = {p: i for i, p in enumerate(PROMPTS)}
    best = sorted(pool, key=lambda g: (-g["F1"], -g["T"], g["k"], pr_rank[g["prompt"]], g["M"]))[0]
    near = [g for g in pool if best["F1"] - g["F1"] <= 0.005]

    preds = simulate(items, cache, best["T"], best["M"], best["k"], best["prompt"])
    per_stage = Counter(st for _, st in preds)
    per_attr = {at: score(items, preds, lambda it, at=at: it["attribute"] == at) for at in ("breed", "tissue")}
    per_sp = {sp: score(items, preds, lambda it, sp=sp: it["species"] == sp) for sp in sorted({it["species"] for it in items})}
    stage_prec = {}
    for st in ("exact", "fuzzy", "llm"):
        sel = [(it, p) for it, (p, s) in zip(items, preds) if s == st and p is not None]
        stage_prec[st] = (sum(p == it["gold"] for it, p in sel) / len(sel) if sel else None, len(sel))
    all_cost = sum(r.get("cost_usd") or 0 for r in cache.values())
    all_ptok = sum(r.get("prompt_tokens") or 0 for r in cache.values())
    all_ctok = sum(r.get("completion_tokens") or 0 for r in cache.values())
    prov = Counter(f"{r.get('provider')} | {r.get('model_resp')}" for r in cache.values())

    sysp = {p: llm.SYSTEMS[p] for p in PROMPTS}
    frozen = {
        "dibekukan_dari": "pilot g2 (silver_dev.csv saja)",
        "T_fuzzy": best["T"], "M_margin": best["M"], "k": best["k"], "prompt_id": best["prompt"],
        "prompt_sistem": sysp[best["prompt"]], "prompt_sistem_sha256": sha(sysp[best["prompt"]].encode()),
        "format_user": "Species/Attribute/Label/Candidates (llm.build_messages); kandidat diacak seed 42 per (item,k)",
        "model": llm.MODEL_UTAMA, "provider_pin": llm.PROVIDER_PIN, "temperature": 0, "reasoning": {"enabled": False},
        "scorer": "rapidfuzz.fuzz.WRatio", "rapidfuzz": rapidfuzz.__version__,
        "sinonim": {"exact": ["EXACT"], "fuzzy_penerimaan": ["EXACT"], "kandidat_llm": ["EXACT", "NARROW", "RELATED", "BROAD"]},
        "ontologi": {"vbo": {"file": F_VBO.name, "sha256": sha_file(F_VBO)}, "uberon": {"file": F_UBERON.name, "sha256": sha_file(F_UBERON)}},
        "silver_dev_sha256": sha_file(DEV), "silver_test_dan_gold_dibuka": False,
        "konfigurasi_dicoba": len(grid), "deviasi_presisi_fuzzy": deviasi,
    }
    (CONF / "cascade_frozen.yaml").write_text(yaml.safe_dump(frozen, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (CONF / "versions_pilot_g2.yaml").write_text(yaml.safe_dump({
        "pilot": "g2", "dibangkitkan_oleh": "src/pilot/pilot_g2_tune_dev.py", "rapidfuzz": rapidfuzz.__version__,
        "grid": {"T_fuzzy": T_GRID, "M_margin": M_GRID, "k": K_GRID, "prompt": PROMPTS},
        "prompt_sha256": {p: sha(s.encode()) for p, s in sysp.items()},
        "calls_sha256": sha_file(CALLS), "ontologi_item": onto}, allow_unicode=True, sort_keys=False), encoding="utf-8")

    keys = ("P", "R", "F1", "TP", "FP", "FN")
    res = {"n_dev": len(items), "n_exact": len(ex_res), "exact_precision": exact_prec, "n_non_exact": len(non_exact),
           "recall_at_k_kandidat": recall_k, "terpilih": best, "deviasi_presisi_fuzzy": deviasi,
           "setara_dalam_0.005": len(near), "stage_resolved": dict(per_stage), "presisi_per_tahap": stage_prec,
           "per_atribut": {k: dict(zip(keys, v)) for k, v in per_attr.items()},
           "per_spesies": {k: dict(zip(keys, v)) for k, v in per_sp.items()},
           "biaya_total_usd": round(all_cost, 5), "token_prompt": all_ptok, "token_completion": all_ctok,
           "provider_model": dict(prov), "grid": grid}
    (PROC / "pilot_g2.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")

    L = ["# Pilot (g2): penyetelan dev Silver", "",
         f"Dev {len(items)} pasangan; Exact menyelesaikan {len(ex_res)} (presisi {fmt(exact_prec)}); sisa {len(non_exact)} ke Fuzzy/LLM.",
         f"Konfigurasi dicoba: {len(grid)} (T {len(T_GRID)} x M {len(M_GRID)} x k {len(K_GRID)} x prompt {len(PROMPTS)}); catatan risiko overfit.", "",
         "Recall kandidat top-k (item non-Exact): " + ", ".join(f"k={k}: {fmt(v)}" for k, v in recall_k.items()), "",
         "## Konfigurasi terpilih", "",
         f"T_fuzzy={best['T']}, M_margin={best['M']}, k={best['k']}, prompt={best['prompt']}; F1 dev {fmt(best['F1'])} (P {fmt(best['P'])}, R {fmt(best['R'])}); "
         f"presisi Fuzzy {fmt(best['fuzzy_precision'])} pada {best['n_fuzzy']} item; panggilan LLM {best['llm_calls']}.",
         f"Konfigurasi dalam 0,005 F1 dari terbaik: {len(near)}." + (" **DEVIASI: tak ada kombinasi dengan presisi Fuzzy >= 0,95.**" if deviasi else ""), "",
         "Tahap: " + ", ".join(f"{k}={v}" for k, v in per_stage.items()) + "; presisi per tahap: " +
         ", ".join(f"{k} {fmt(v[0])} (n={v[1]})" for k, v in stage_prec.items()), "",
         "| Atribut | P | R | F1 | TP | FP | FN |", "|---|---|---|---|---|---|---|"]
    for k, v in per_attr.items():
        L.append(f"| {k} | {fmt(v[0])} | {fmt(v[1])} | {fmt(v[2])} | {v[3]} | {v[4]} | {v[5]} |")
    L += ["", "| Spesies | P | R | F1 | TP | FP | FN |", "|---|---|---|---|---|---|---|"]
    for k, v in per_sp.items():
        L.append(f"| {k} | {fmt(v[0])} | {fmt(v[1])} | {fmt(v[2])} | {v[3]} | {v[4]} | {v[5]} |")
    L += ["", "## Grid k x prompt pada T,M terpilih", "", "| k | prompt | F1 | llm_calls |", "|---|---|---|---|"]
    for g in grid:
        if g["T"] == best["T"] and g["M"] == best["M"]:
            L.append(f"| {g['k']} | {g['prompt']} | {fmt(g['F1'])} | {g['llm_calls']} |")
    L += ["", "## Grid T x M pada k,prompt terpilih", "", "| T | M | presisi Fuzzy | n Fuzzy | F1 | llm_calls |", "|---|---|---|---|---|---|"]
    for g in grid:
        if g["k"] == best["k"] and g["prompt"] == best["prompt"]:
            L.append(f"| {g['T']} | {g['M']} | {fmt(g['fuzzy_precision'])} | {g['n_fuzzy']} | {fmt(g['F1'])} | {g['llm_calls']} |")
    L += ["", f"Biaya total semua panggilan g2: ${all_cost:.4f}; token {all_ptok}/{all_ctok}; provider/model: {dict(prov)}.", ""]
    (PROC / "pilot_g2.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L[:14]))


if __name__ == "__main__":
    main()
