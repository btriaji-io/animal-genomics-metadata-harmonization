"""Prediksi B4 (text2term) dan B5 (ZOOMA) untuk nilai unik Silver test, konfigurasi BEKU (config/baselines_frozen.yaml).
Dipanggil oleh run_main_silver.py lewat subprocess memakai venv baseline (Python 3.13 + text2term 4.1.2):
  experiment-data/.venv-baselines/Scripts/python.exe experiment-data/src/main/run_main_b45_test.py <values.json> <out.json>
values.json = [[species, attribute, raw_text], ...]. TIDAK membaca silver test atau Gold; tidak ada penyetelan di sini."""
import json, sys, time
from collections import defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade.ontology_loader import parse_obo, vbo_candidates, uberon_candidates   # noqa: E402
from baselines import text2term_b4 as b4                                            # noqa: E402
from baselines import zooma_b5 as b5                                                # noqa: E402

CONF = ROOT / "config"
WORK = ROOT / "processed" / "baselines_work"
ZCACHE = ROOT / "raw" / "zooma_cache"
FZ = yaml.safe_load((CONF / "baselines_frozen.yaml").read_text(encoding="utf-8"))
F_VBO = ROOT / "raw" / "ontology" / "vbo-2026-11-17.obo"
F_UBERON = ROOT / "raw" / "ontology" / "uberon-2026-11-05-basic.obo"
B4C, B5C = FZ["B4_text2term"], FZ["B5_zooma"]


def main():
    vals = [tuple(v) for v in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))]
    vc, uc = vbo_candidates(parse_obo(F_VBO)), uberon_candidates(parse_obo(F_UBERON))
    cand = {}
    for sp, at, _ in vals:
        cand[(at, sp)] = vc[sp] if at == "breed" else uc
    cand_ids = {k: {t["id"] for t in v} for k, v in cand.items()}
    out = {}
    # ---- B4
    by_key = defaultdict(list)
    for sp, at, raw in vals:
        by_key[(at, sp)].append(raw)
    for key, raws in by_key.items():
        owl = WORK / f"cand_{key[0]}_{key[1] if key[0] == 'breed' else 'all'}.owl"
        if not owl.exists():
            b4.obo_to_owl(cand[key], owl)
        t0 = time.time()
        res = b4.run_mapper(raws, owl, B4C["mapper"])
        for raw in raws:
            pid, sc = res[raw]
            out[json.dumps([key[1], key[0], raw])] = {"b4_id": pid if pid is not None and sc >= B4C["min_score"] else None, "b4_score": sc}
        print(f"B4 {key} {len(raws)} nilai {time.time()-t0:.1f}s", flush=True)
    # ---- B5
    import requests
    sess = requests.Session()
    stats = {"cache": 0, "jaringan": 0, "non200": 0}
    for n, (sp, at, raw) in enumerate(vals, 1):
        d = b5.query(raw, at, B5C["filter_ontologi"], ZCACHE, sess)
        stats["cache" if d["from_cache"] else "jaringan"] += 1
        if d.get("status") != 200:
            stats["non200"] += 1
        ci = cand_ids[(at, sp)] if B5C["batasi_ke_kandidat"] else None
        full = b5.predict(d, at, B5C["min_confidence"], ci)
        clean = b5.predict(d, at, B5C["min_confidence"], ci, exclude_sources=("faang",))
        out[json.dumps([sp, at, raw])].update({"b5_full": list(full), "b5_clean": list(clean), "zooma_status": d.get("status")})
        if n % 100 == 0:
            print(f"B5 {n}/{len(vals)} {stats}", flush=True)
    Path(sys.argv[2]).write_text(json.dumps({"preds": out, "zooma_stats": stats, "versions": b4.versions(),
                                              "frozen_sha_note": "config/baselines_frozen.yaml"}, ensure_ascii=False), encoding="utf-8")
    print("selesai", stats, flush=True)


if __name__ == "__main__":
    main()
