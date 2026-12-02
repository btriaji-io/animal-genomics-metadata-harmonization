"""Bangun 4 gambar naskah (docs/figures/fig{1..4}-*.png|pdf) dari berkas olahan.

Angka dibaca dari data-eksperimen/processed/*.json dan parquet graf; tidak ada angka di-hard-code
selain label. Fig. 2(b) memilih instans graf nyata secara deterministik.
"""
import json
from pathlib import Path

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = Path(__file__).resolve().parents[3]
PROC = ROOT / "data-eksperimen" / "processed"
WORK = PROC / "main_kg_work"
OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7, "axes.linewidth": 0.6,
                     "savefig.dpi": 300, "pdf.fonttype": 42})
COL1, COL2 = 3.5, 7.16  # lebar kolom IEEE (inci)
FILL = {"Sample": "#cfe2f3", "StandardBreed": "#d9ead3", "Species": "#fff2cc", "Tissue": "#ead1dc",
        "QTL": "#fce5cd", "Trait": "#e6e6e6"}

sil = json.loads((PROC / "main_silver.json").read_text(encoding="utf-8"))
kg = json.loads((PROC / "main_kg_linkage.json").read_text(encoding="utf-8"))


def save(fig, name):
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"{name}.{ext}", bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)
    print("tulis", OUT / f"{name}.png")


def box(ax, x, y, w, h, text, fc="#ffffff", fs=6, bold_first=False, lw=0.7):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.25",
                                fc=fc, ec="black", lw=lw))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, linespacing=1.25)


def arrow(ax, p, q, lw=0.8, style="-|>", ls="-"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=7, lw=lw, color="black",
                                 linestyle=ls, shrinkA=0, shrinkB=0))


def fmt(n):
    return f"{n:,}"


# ---------------- Fig. 1: arsitektur pipeline ----------------
def fig1():
    h = kg["harmonisasi"]
    fig, ax = plt.subplots(figsize=(COL2, 2.35))
    ax.set_xlim(0, 100); ax.set_ylim(0, 40); ax.axis("off")
    ax.text(9.5, 37.5, f"{fmt(h['n_sampel_pool'])} ENA non-FAANG\nsample records", ha="center", va="center", fontsize=6)
    arrow(ax, (9.5, 34.3), (9.5, 29.5))
    box(ax, 1, 10, 17, 19, "Stage 1\nIngest and profile\n(DuckDB)\n\nunit = unique\n(species, attribute,\nraw text)", "#f3f3f3")
    ax.add_patch(FancyBboxPatch((21, 4), 45, 29, boxstyle="round,pad=0.02,rounding_size=0.25",
                                fc="none", ec="black", lw=0.7, ls="--"))
    ax.text(43.5, 30.6, "Stage 2: mapping cascade (cheapest deciding stage first)",
            ha="center", va="center", fontsize=5.6)
    sub = [(22.5, "Exact/Rule\n\nnormalize, then\nlabel or EXACT\nsynonym match", fmt(h["n_exact"]) + " values"),
           (37, "Fuzzy\n\nRapidFuzz WRatio\nT=98, margin 0", fmt(h["n_fuzzy_diterima"]) + " values"),
           (51.5, "LLM on residue\n\nqwen3-32b, top-5\ncandidates, JSON\nschema, T=0", fmt(h["n_panggilan_llm_dibutuhkan"]) + " calls")]
    for x, t, cnt in sub:
        box(ax, x, 10, 13.5, 17, t, "#ffffff", fs=5.6)
        ax.text(x + 6.75, 7, cnt, ha="center", va="center", fontsize=6, fontweight="bold")
    arrow(ax, (18, 19.5), (22.5, 19.5))
    arrow(ax, (36, 19.5), (37, 19.5)); arrow(ax, (50.5, 19.5), (51.5, 19.5))
    box(ax, 69, 10, 13, 19, "Stage 3\nMaterialize\nproperty graph\n(LadybugDB)\n\n6 node labels\n7 edge types", "#d9ead3")
    box(ax, 85, 10, 14, 19, "Stage 4\nCypher audit and\nlinkage gain\n\nCypher = Python\non every check", "#fce5cd")
    arrow(ax, (66, 19.5), (69, 19.5)); arrow(ax, (82, 19.5), (85, 19.5))
    ax.text(43.5, 1.2, f"{fmt(h['n_unik_gabungan'])} unique values; {h['n_tanpa_kandidat']} with empty normalized text have no candidate. "
            f"LLM cost USD {h['biaya']['cost_usd']:.4f}.", ha="center", va="center", fontsize=5.6)
    save(fig, "fig1-pipeline")


# ---------------- Fig. 2: skema dan instans KG ----------------
def pick_instance():
    c = duckdb.connect()
    for n, f in [("s", "sample"), ("hb", "has_breed"), ("rib", "reported_in_breed"), ("aw", "associated_with"),
                 ("q", "qtl"), ("t", "trait"), ("sb", "standardbreed")]:
        c.execute(f"create view {n} as select * from '{(WORK / (f + '.parquet')).as_posix()}'")
    vbo = "VBO:0000237"
    a = c.execute("select s.sample_id, s.breed_raw, hb.stage, hb.score from hb join s using(sample_id) "
                  "where hb.vbo_id=? and s.source='ENA_nonFAANG' and s.breed_raw='canadian holstein' and hb.stage='llm' "
                  "order by s.sample_id limit 1", [vbo]).fetchone()
    b = c.execute("select s.sample_id, s.breed_raw, hb.stage, hb.score from hb join s using(sample_id) "
                  "where hb.vbo_id=? and s.source='ENA_nonFAANG' and s.breed_raw='holstein' "
                  "order by s.sample_id limit 1", [vbo]).fetchone()
    label = c.execute("select label from sb where vbo_id=?", [vbo]).fetchone()[0]
    qt = c.execute("select q.qtl_id, q.breed_raw, t.trait_id from rib join q using(qtl_id) join aw using(qtl_id) "
                   "join t using(trait_id) where rib.vbo_id=? and t.scheme='VT' and q.breed_raw='holstein' "
                   "order by q.qtl_id limit 1", [vbo]).fetchone()
    return vbo, label, a, b, qt


def edge(ax, p, q, label, off=(0, 0), fs=5.2, ls="-"):
    arrow(ax, p, q, lw=0.7, ls=ls)
    mx, my = (p[0] + q[0]) / 2 + off[0], (p[1] + q[1]) / 2 + off[1]
    ax.text(mx, my, label, ha="center", va="center", fontsize=fs, linespacing=1.15,
            bbox=dict(fc="white", ec="none", pad=0.6))


def fig2():
    cp = kg["kg"]["copy"]
    n = lambda t: fmt(cp[t]["baris_dimuat"])
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(COL2, 3.15), gridspec_kw={"width_ratios": [1.0, 0.95]})
    # (a) skema
    a1.set_xlim(0, 12); a1.set_ylim(0, 9); a1.axis("off")
    a1.text(6, 8.85, "(a) Schema: 6 node labels, 7 edge types", ha="center", va="top", fontsize=6.5, fontweight="bold")
    pos = {"Tissue": (1.5, 6.8), "Sample": (1.5, 3.9), "StandardBreed": (6.0, 3.9), "Trait": (10.5, 6.8),
           "QTL": (10.5, 3.9), "Species": (6.0, 0.9)}
    W, H = 2.3, 1.15
    for k, (x, y) in pos.items():
        box(a1, x - W / 2, y - H / 2, W, H, f"{k}\n{n(k)}", FILL[k], fs=5.8)
    top, bot = H / 2, -H / 2
    P = lambda k, dx=0, dy=0: (pos[k][0] + dx, pos[k][1] + dy)
    edge(a1, P("Sample", 0, top), P("Tissue", 0, bot), f"HAS_TISSUE {n('HAS_TISSUE')}\n{{stage, score}}", off=(1.2, 0))
    edge(a1, P("Sample", W / 2), P("StandardBreed", -W / 2), f"HAS_BREED {n('HAS_BREED')}\n{{stage, score}}", off=(0, -0.85))
    edge(a1, P("Sample", 0.4, bot), P("Species", -W / 2 + 0.2, 0.1), f"OF_SPECIES\n{n('OF_SPECIES')}", off=(-0.55, 0))
    edge(a1, P("StandardBreed", 0, bot), P("Species", 0, top), f"BREED_OF\n{n('BREED_OF')}", off=(0.9, 0))
    edge(a1, P("QTL", -0.4, bot), P("Species", W / 2 - 0.2, 0.1), f"IN_SPECIES\n{n('IN_SPECIES')}", off=(0.55, 0))
    edge(a1, P("QTL", -W / 2), P("StandardBreed", W / 2), f"REPORTED_IN_BREED\n{n('REPORTED_IN_BREED')}", off=(0, -0.85))
    edge(a1, P("QTL", 0, top), P("Trait", 0, bot), f"ASSOCIATED_WITH\n{n('ASSOCIATED_WITH')}", off=(-1.25, 0))
    # (b) instans
    vbo, label, a, b, qt = pick_instance()
    a2.set_xlim(0, 10); a2.set_ylim(0, 9); a2.axis("off")
    a2.text(5, 8.85, "(b) Instance from the pool (real records)", ha="center", va="top", fontsize=6.5, fontweight="bold")
    W2, H2 = 4.5, 1.2
    ya, yb, yq, yt = 7.2, 4.9, 2.9, 0.9
    sa, sb_ = (2.55, ya), (7.45, ya)
    box(a2, sa[0] - W2 / 2, ya - H2 / 2, W2, H2, f"Sample {a[0]}\nbreed_raw = '{a[1]}'", FILL["Sample"], fs=5.3)
    box(a2, sb_[0] - W2 / 2, ya - H2 / 2, W2, H2, f"Sample {b[0]}\nbreed_raw = '{b[1]}'", FILL["Sample"], fs=5.3)
    bx = 5.0
    box(a2, bx - 2.9, yb - H2 / 2, 5.8, H2, f"StandardBreed {vbo}\n{label}", FILL["StandardBreed"], fs=5.3)
    box(a2, bx - 2.2, yq - H2 / 2, 4.4, H2, f"QTL {qt[0]}\nbreed_raw = '{qt[1]}'", FILL["QTL"], fs=5.3)
    box(a2, bx - 2.2, yt - H2 / 2, 4.4, H2, f"Trait {qt[2]}\n(scheme VT)", FILL["Trait"], fs=5.3)
    edge(a2, (sa[0], ya - H2 / 2), (bx - 1.0, yb + H2 / 2), f"HAS_BREED {{stage: {a[2]}, score: {a[3]:.0f}}}", off=(-0.5, 0.0), fs=5)
    edge(a2, (sb_[0], ya - H2 / 2), (bx + 1.0, yb + H2 / 2), f"HAS_BREED {{stage: {b[2]}, score: {b[3]:.0f}}}", off=(0.5, 0.0), fs=5)
    edge(a2, (bx, yq + H2 / 2), (bx, yb - H2 / 2), "REPORTED_IN_BREED", off=(0, 0), fs=5)
    edge(a2, (bx, yq - H2 / 2), (bx, yt + H2 / 2), "ASSOCIATED_WITH", off=(0, 0), fs=5)
    fig.tight_layout(w_pad=0.3)
    save(fig, "fig2-kg-schema-instance")
    return vbo, a, b, qt


# ---------------- Fig. 3: trade-off biaya-F1 ----------------
def fig3():
    m = sil["metrik"]["jaringan_semua"]
    pk = sil["penurunan_panggilan"]
    calls = {"B1": 0, "B2": 0, "B3": pk["B3_panggilan"], "B4": 0, "B5bersih": 0, "B6": pk["B6_panggilan"]}
    names = {"B1": "B1 Exact", "B2": "B2 Exact+Fuzzy", "B3": "B3 Cascade", "B4": "B4 text2term",
             "B5bersih": "B5 ZOOMA (clean)", "B6": "B6 Full-LLM"}
    off = {"B1": (6, -8), "B2": (6, 3), "B3": (-3, 6), "B4": (6, 2), "B5bersih": (6, -2), "B6": (-4, -10)}
    ha = {"B3": "right", "B6": "right"}
    fig, ax = plt.subplots(figsize=(COL1, 2.55))
    ax.set_xscale("symlog", linthresh=10, linscale=0.4)
    for k in calls:
        f1 = m[k]["F1"]
        filled = k in ("B3", "B6")
        ax.scatter(calls[k], f1, s=28, marker="o" if k == "B3" else ("s" if k == "B6" else "^"),
                   facecolor="black" if k == "B3" else ("white" if not filled else "#888888"), edgecolor="black",
                   lw=0.8, zorder=3, clip_on=False)
        ax.annotate(names[k], (calls[k], f1), textcoords="offset points", xytext=off[k],
                    fontsize=6, ha=ha.get(k, "left"), va="center")
        print(f"fig3 {k}: calls={calls[k]} F1={f1:.3f}")
    ax.annotate("", xy=(calls["B3"], m["B3"]["F1"] - 0.004), xytext=(calls["B6"], m["B6"]["F1"] + 0.004),
                arrowprops=dict(arrowstyle="-|>", lw=0.8, ls="--", color="black"))
    ax.text(220, 0.952, f"−{100 * pk['penurunan_semua_nilai_unik']:.1f}% LLM calls\n(F1 not lower)",
            fontsize=6, ha="center", va="bottom")
    ax.set_xlim(-1.5, 1300); ax.set_ylim(0.86, 0.96)
    ax.set_xticks([0, 10, 100, 1000]); ax.set_xticklabels(["0", "10", "100", "1000"])
    ax.set_xlabel("LLM calls (unique raw texts, 617 test pairs; symlog scale)")
    ax.set_ylabel("Tissue mapping F1 (n = 590)")
    ax.grid(alpha=0.25, lw=0.4)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    save(fig, "fig3-cost-f1")


# ---------------- Fig. 4: linkage per spesies ----------------
def fig4():
    L = kg["L"]["ras_per_spesies"]
    order = [("sapi", "Cattle"), ("babi", "Pig"), ("ayam", "Chicken"), ("domba", "Sheep"), ("kambing", "Goat"), ("kuda", "Horse")]
    rows = [(en, L[k]["total"]) for k, en in order]
    tot = kg["L"]["ras_total_denominator_semua_sampel_pool"]["total"]
    rows.append(("Pooled", tot))
    fig, ax = plt.subplots(figsize=(COL1, 2.7))
    ys = list(range(len(rows)))[::-1]
    bh = 0.36
    for y, (lab, r) in zip(ys, rows):
        ax.barh(y + bh / 2, 100 * r["L_raw"], bh, color="white", edgecolor="black", hatch="////", lw=0.6,
                label="Raw text match" if y == ys[0] else None)
        ax.barh(y - bh / 2, 100 * r["L_harm"], bh, color="#555555", edgecolor="black", lw=0.6,
                label="Harmonized (VBO id)" if y == ys[0] else None)
        g = r["gain_pp"]
        ax.text(100 * r["L_harm"] + 0.8, y - bh / 2, (f"+{g:.2f} pp" if lab == "Pooled" else f"+{g:.1f} pp") + ("" if g >= 10 else " (<10)"), va="center", fontsize=6,
                fontweight="bold" if lab == "Pooled" else "normal")
        print(f"fig4 {lab}: L_raw={100 * r['L_raw']:.2f} L_harm={100 * r['L_harm']:.2f} gain={g:.2f}")
    ax.set_yticks(ys); ax.set_yticklabels([r[0] for r in rows])
    ax.axhline(0.5, color="black", lw=0.5, ls=":")
    ax.set_xlabel("Samples linked to at least one trait (%)")
    ax.set_xlim(0, 50)
    ax.legend(fontsize=6, frameon=False, loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=2,
              handlelength=1.6, columnspacing=1.0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    save(fig, "fig4-linkage-per-species")


if __name__ == "__main__":
    fig1()
    print("fig2 instans:", fig2())
    fig3()
    fig4()
