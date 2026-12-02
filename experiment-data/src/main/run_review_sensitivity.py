"""Analisis sensitivitas pasca-review (2026-12-02), dari data tersimpan, tanpa panggilan LLM.

Menjawab temuan reviewer methodology W1, W3, W4, W5, W6 (docs/review-methodology-2026-12-02.md).
Bukan dasar keputusan hipotesis: ambang tidak diubah.

(A) bootstrap berklaster per teks mentah (bandingkan dengan bootstrap per pasangan di main_silver);
(B) hitungan panggilan LLM per populasi: Silver test (jaringan saja vs jaringan+ras) dan pool;
(C) kurva skala: R2 dengan CI bootstrap per run (stratifikasi ukuran) dan kemiringan log-log;
(D) margin non-inferioritas dalam satuan item.
"""
import csv
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "processed"
SEED = 2026
N_BOOT = 10000
NAMES = ["B1", "B2", "B3", "B4", "B5bersih", "B6"]


def vec(pred, gold):
    tp = np.array([bool(p) and p == g for p, g in zip(pred, gold)], dtype=np.int64)
    fp = np.array([bool(p) and p != g for p, g in zip(pred, gold)], dtype=np.int64)
    return tp, fp, 1 - tp


def f1(tp, fp, fn):
    den = 2 * tp + fp + fn
    return np.where(den > 0, 2 * tp / np.maximum(den, 1), 0.0)


def load():
    rows = list(csv.DictReader(open(PROC / "main_silver_predictions.csv", encoding="utf-8")))
    return rows


def cluster_boot(rows, mask, rng):
    """dF1 B3-Bk, resampling klaster = teks mentah (lowercase) di dalam himpunan `mask`."""
    sel = [r for r, m in zip(rows, mask) if m]
    gold = [r["gold_id"] for r in sel]
    keys = [r["raw_text"].strip().lower() for r in sel]
    uniq = sorted(set(keys))
    kidx = {k: i for i, k in enumerate(uniq)}
    cl = np.array([kidx[k] for k in keys])
    K = len(uniq)
    comp = {}
    for n in NAMES:
        tp, fp, fn = vec([r["pred_" + n] for r in sel], gold)
        comp[n] = tuple(np.bincount(cl, weights=x, minlength=K) for x in (tp, fp, fn))
    B = rng.integers(0, K, size=(N_BOOT, K))
    out = {"n_pairs": len(sel), "n_clusters": K, "systems": {}}
    f = {n: f1(*(c[B].sum(1) for c in comp[n])) for n in NAMES}
    for n in NAMES:
        tp, fp, fn = (int(c.sum()) for c in comp[n])
        out["systems"][n] = {"F1": 2 * tp / (2 * tp + fp + fn) if tp else 0.0}
    for n in NAMES:
        if n == "B3":
            continue
        d = f["B3"] - f[n]
        lo, hi = np.percentile(d, [2.5, 97.5])
        out["systems"][n].update({"dF1_B3_minus": out["systems"]["B3"]["F1"] - out["systems"][n]["F1"], "CI95": [float(lo), float(hi)]})
    return out


def call_counts(rows):
    def uniq(rs):
        return len({(r["species"], r["attribute"], r["raw_text"]) for r in rs})
    res = {}
    for label, rs in (("jaringan+ras", rows), ("jaringan", [r for r in rows if r["attribute"] == "tissue"]), ("ras", [r for r in rows if r["attribute"] == "breed"])):
        b6 = uniq(rs)
        b3 = uniq([r for r in rs if r["stage_B3"] == "llm"])
        res[label] = {"pasangan": len(rs), "B6_panggilan": b6, "B3_panggilan": b3, "penurunan_pct": round(100 * (1 - b3 / b6), 1) if b6 else None}
    return res


def pool_counts():
    u = json.load(open(PROC / "main_kg_work" / "units_summary.json", encoding="utf-8"))
    nt = u["n_tahap"]
    out = {}
    for attr in ("breed", "tissue"):
        ex, fz, tk = nt[f"{attr}|exact"], nt[f"{attr}|fuzzy"], nt[f"{attr}|tanpa_kandidat"]
        llm = nt[f"{attr}|llm"] + nt[f"{attr}|llm_none"]
        sendable = ex + fz + llm
        out[attr] = {"exact": ex, "fuzzy": fz, "llm": llm, "tanpa_kandidat": tk, "dapat_dikirim": sendable,
                     "penurunan_pct": round(100 * (1 - llm / sendable), 1)}
    ex, fz, tk, llm = u["n_exact"], u["n_fuzzy_diterima"], u["n_tanpa_kandidat"], u["n_panggilan_llm_dibutuhkan"]
    sendable = u["n_unik_gabungan"] - tk
    out["gabungan"] = {"exact": ex, "fuzzy": fz, "llm": llm, "tanpa_kandidat": tk, "dapat_dikirim": sendable,
                       "cek_jumlah": ex + fz + llm + tk == u["n_unik_gabungan"],
                       "penurunan_pct": round(100 * (1 - llm / sendable), 1)}
    return out


def r2(x, y):
    b, a = np.polyfit(x, y, 1)
    res = y - (a + b * x)
    return 1 - (res ** 2).sum() / ((y - y.mean()) ** 2).sum()


def scale(rng):
    runs = [json.loads(l) for l in open(PROC / "main_scale_runs.jsonl", encoding="utf-8") if l.strip()]
    n = np.array([r["n"] for r in runs], dtype=float)
    t = np.array([r["waktu"]["total_tahap1_4_s"] for r in runs])
    sizes = sorted(set(n))
    point = r2(n, t)
    bs = []
    groups = [np.where(n == s)[0] for s in sizes]
    for _ in range(N_BOOT):
        idx = np.concatenate([rng.choice(g, size=len(g), replace=True) for g in groups])
        if len(set(n[idx])) < 2:
            continue
        bs.append(r2(n[idx], t[idx]))
    lo, hi = np.percentile(bs, [2.5, 97.5])
    slope, icpt = np.polyfit(np.log(n), np.log(t), 1)
    res = np.log(t) - (icpt + slope * np.log(n))
    se = math.sqrt((res ** 2).sum() / (len(n) - 2) / ((np.log(n) - np.log(n).mean()) ** 2).sum())
    tcrit = 2.228  # t(0,975; df=10)
    means = np.array([t[g].mean() for g in groups])
    sl_m = np.polyfit(np.log(sizes), np.log(means), 1)[0]
    return {"n_run": len(runs), "R2_linear": float(point), "R2_CI95_boot_per_ukuran": [float(lo), float(hi)],
            "loglog_slope": float(slope), "loglog_slope_CI95_OLS_df10": [float(slope - tcrit * se), float(slope + tcrit * se)],
            "loglog_slope_rerata_ukuran": float(sl_m),
            "catatan": "12 run = 4 ukuran x 3 ulangan bersarang; CI bootstrap meresampel ulangan dalam ukuran; CI OLS mengasumsikan run independen (optimistis)."}


def main():
    rows = load()
    rng = np.random.default_rng(SEED)
    tissue = [r["attribute"] == "tissue" for r in rows]
    nonex = [r["attribute"] == "tissue" and r["non_exact"] == "1" for r in rows]
    res = {"eksperimen": "exp:review-sensitivity", "seed": SEED, "n_bootstrap": N_BOOT,
           "bootstrap_klaster_jaringan_semua": cluster_boot(rows, tissue, rng),
           "bootstrap_klaster_jaringan_nonExact": cluster_boot(rows, nonex, rng),
           "panggilan_silver_test": call_counts(rows),
           "panggilan_pool": pool_counts(),
           "skala": scale(rng),
           "margin_noninferioritas": {"delta": 0.03, "item_setara_semua": round(0.03 * sum(tissue), 1),
                                      "n_nonExact": sum(nonex), "porsi_nonExact_pct": round(100 * 0.03 * sum(tissue) / sum(nonex), 1)}}
    (PROC / "review_sensitivity.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
