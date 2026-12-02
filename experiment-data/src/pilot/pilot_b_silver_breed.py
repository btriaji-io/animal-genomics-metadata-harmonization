"""Pilot (b): gerbang Silver ras (03-metode-eksperimen.md Bagian 8.2). Perlu jaringan untuk unduhan (sekali); --offline membaca raw/.
Sumber pasangan = definisi terdaftar: FAANG Data Portal organism breed.text + breed.ontologyTerms (LBO), tanpa perluasan definisi.
Gerbang (i): pasangan unik (raw_text, VBO) gabungan enam spesies >= 200 (batas atas split test). Gerbang (ii): >= 70% ID LBO unik punya xref ke VBO non-obsolete.
Split TIDAK dibangun di sini (dibangun di pilot (g), seed 42). Bagian diagnostik bersifat deskriptif dan tidak mengubah gerbang.
Unduhan: raw/faang/organism.breed.json.gz, raw/ontology/vbo-2026-11-17.obo, raw/pilot_b_download_log.json
Keluaran: processed/pilot_b.json, processed/pilot_b.md, config/versions_pilot_b.yaml"""
import argparse, gzip, json, sys, time, hashlib, datetime, re, glob, platform
from collections import Counter, defaultdict
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "raw"
PROC = ROOT / "processed"
CONF = ROOT / "config"
TAXA = {9913: "sapi", 9823: "babi", 9031: "ayam", 9940: "domba", 9925: "kambing", 9796: "kuda"}
SP_ORDER = list(TAXA.values())
FAANG_URL = "https://api.faang.org/data/organism/_search/?size=10000&_source=biosampleId,breed,organism,standardMet"
VBO_VER = "2026-11-17"
VBO_URLS = [f"http://purl.obolibrary.org/obo/vbo/releases/{VBO_VER}/vbo.obo", "http://purl.obolibrary.org/obo/vbo.obo"]
OLS_URL = "https://www.ebi.ac.uk/ols4/api/ontologies/vbo"
F_ORG = RAW / "faang" / "organism.breed.json.gz"
F_VBO = RAW / "ontology" / f"vbo-{VBO_VER}.obo"
F_LOG = RAW / "pilot_b_download_log.json"
GATE_I, GATE_II = 200, 0.70


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def get(url, **kw):
    for i in range(5):
        try:
            r = requests.get(url, timeout=(30, 600), **kw)
            r.raise_for_status()
            return r
        except Exception as e:
            print("retry", i, e, file=sys.stderr)
            time.sleep(5 * (i + 1))
    raise SystemExit("gagal: " + url)


def download():
    (RAW / "faang").mkdir(parents=True, exist_ok=True)
    (RAW / "ontology").mkdir(parents=True, exist_ok=True)
    today = datetime.date.today().isoformat()
    log = {"tanggal": today}
    r = get(FAANG_URL)
    d = r.json()
    with open(F_ORG, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=6) as g:
        g.write(r.content)
    hits = d["hits"]["hits"]
    log["faang_organism"] = {"url": FAANG_URL, "tanggal": today, "sha256": sha256(F_ORG), "total_api": d["hits"]["total"]["value"],
                             "hits_diterima": len(hits), "ukuran_byte": F_ORG.stat().st_size}
    if len(hits) != d["hits"]["total"]["value"]:
        raise SystemExit("FAANG organism terpotong")
    vbo = None
    for u in VBO_URLS:
        try:
            rr = requests.get(u, timeout=(30, 600))
            rr.raise_for_status()
        except Exception as e:
            print("vbo gagal", u, e, file=sys.stderr)
            continue
        m = re.search(rb"^data-version:\s*(\S+)", rr.content[:5000], re.M)
        ver = m.group(1).decode() if m else None
        print("VBO", u, "data-version:", ver)
        if u == VBO_URLS[0] or (ver and VBO_VER in ver):
            F_VBO.write_bytes(rr.content)
            vbo = {"url": u, "url_final": rr.url, "tanggal": today, "data_version_header": ver, "sha256": sha256(F_VBO),
                   "ukuran_byte": F_VBO.stat().st_size,
                   "catatan": "URL rilis bertanggal" if u == VBO_URLS[0] else "URL rilis gagal; fallback vbo.obo, data-version dicek"}
            break
    if not vbo:
        raise SystemExit("VBO 2026-11-17 tidak terunduh")
    log["vbo_obo"] = vbo
    o = get(OLS_URL).json()
    log["ols4_vbo"] = {"url": OLS_URL, "tanggal": today, "version": o.get("version"), "loaded": o.get("loaded"),
                       "updated": o.get("updated"), "numberOfTerms": o.get("numberOfTerms"), "status": o.get("status")}
    F_LOG.write_text(json.dumps(log, indent=1, sort_keys=True), encoding="utf-8")
    return log


def norm(s):
    return (s or "").strip().lower()


def as_list(x):
    if x is None:
        return []
    return list(x) if isinstance(x, list) else [x]


def parse_obo(path):
    """Kembalikan (lbo2vbo, ringkasan). lbo2vbo hanya dari term VBO non-obsolete."""
    terms, cur = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line == "[Term]":
            cur = {"id": None, "obs": False, "lbo": []}
            terms.append(cur)
        elif line.startswith("["):
            cur = None
        elif cur is not None:
            if line.startswith("id: "):
                cur["id"] = line[4:].strip()
            elif line.startswith("is_obsolete: true"):
                cur["obs"] = True
            elif line.startswith("xref: LBO:"):
                m = re.match(r"xref:\s*(LBO:\d+)", line)
                if m:
                    cur["lbo"].append(m.group(1))
    lbo2vbo, lbo_obs = defaultdict(set), defaultdict(set)
    n_all = n_live = 0
    for t in terms:
        if not (t["id"] or "").startswith("VBO:"):
            continue
        for l in t["lbo"]:
            n_all += 1
            if t["obs"]:
                lbo_obs[l].add(t["id"])
            else:
                n_live += 1
                lbo2vbo[l].add(t["id"])
    only_obs = sorted(set(lbo_obs) - set(lbo2vbo))
    vbo2lbo = defaultdict(set)
    for l, vs in lbo2vbo.items():
        for v in vs:
            vbo2lbo[v].add(l)
    ring = {"term_total": len(terms), "term_vbo": sum(1 for t in terms if (t["id"] or "").startswith("VBO:")),
            "term_obsolete": sum(1 for t in terms if t["obs"]), "baris_xref_lbo_total": n_all,
            "baris_xref_lbo_non_obsolete": n_live, "lbo_unik_non_obsolete": len(lbo2vbo),
            "xref_lbo_hanya_di_term_obsolete": len(only_obs), "lbo_hanya_obsolete": only_obs,
            "lbo_1_ke_n_vbo": sum(1 for v in lbo2vbo.values() if len(v) > 1),
            "vbo_n_ke_1_lbo": sum(1 for v in vbo2lbo.values() if len(v) > 1)}
    return lbo2vbo, ring


def analyse_faang(hits):
    sp_tot = {s: Counter() for s in SP_ORDER}
    sp_met = {s: defaultdict(Counter) for s in SP_ORDER}
    other = Counter()
    pairs = {s: set() for s in SP_ORDER}  # (raw, LBO)
    multi_lbo = 0
    other_prefix = Counter()
    for h in hits:
        src = h["_source"]
        org = src.get("organism") or {}
        taxs = as_list(org.get("ontologyTerms"))
        tid = None
        for t in taxs:
            m = re.search(r"NCBITaxon_(\d+)", str(t), re.I)
            if m and int(m.group(1)) in TAXA:
                tid = int(m.group(1))
                break
        if tid is None:
            if not taxs:
                other["organism_kosong"] += 1
                b0 = src.get("breed") or {}
                lb0 = {re.search(r"(LBO_\d+)", str(t)).group(1) for t in as_list(b0.get("ontologyTerms")) if re.search(r"LBO_\d+", str(t))}
                if lb0:
                    other["organism_kosong_dengan_lbo"] += 1
                    other["organism_kosong_pasangan_unik_raw_lbo:" + "|".join(sorted(lb0)) + "|" + norm(b0.get("text"))] += 1
            else:
                other["spesies_lain"] += 1
                other["spesies_lain:" + ",".join(sorted({re.sub(r"(?i).*NCBITaxon_", "NCBITaxon_", str(t)) for t in taxs}))] += 1
            continue
        sp = TAXA[tid]
        br = src.get("breed") or {}
        text = br.get("text") if isinstance(br, dict) else None
        terms = [str(t).strip() for t in as_list(br.get("ontologyTerms") if isinstance(br, dict) else None) if t is not None]
        met = src.get("standardMet") or "(kosong)"
        sp_tot[sp]["total"] += 1
        if (text or "").strip():
            sp_tot[sp]["breed_text_terisi"] += 1
        lbo = sorted({re.search(r"(LBO_\d+)", t).group(1).replace("_", ":") for t in terms if re.search(r"LBO_\d+", t)})
        if lbo:
            cat = "prefiks_LBO"
        elif any(t.lower().endswith("not applicable") for t in terms):
            cat = "not_applicable"
        elif not any(terms):
            cat = "kosong"
        else:
            cat = "prefiks_lain"
            other_prefix[re.sub(r"\d+", "#", terms[0])[:60]] += 1
        sp_tot[sp][cat] += 1
        sp_met[sp][met][cat] += 1
        sp_met[sp][met]["total"] += 1
        if len(lbo) > 1:
            multi_lbo += 1
        for l in lbo:
            if (text or "").strip():
                pairs[sp].add((norm(text), l))
            else:
                sp_tot[sp]["lbo_tanpa_teks"] += 1
    return sp_tot, sp_met, other, pairs, multi_lbo, other_prefix


def diagnostik():
    faang = set()
    for fn in ("organism", "specimen"):
        p = RAW / "faang" / f"{fn}.ids.tsv.gz"
        with gzip.open(p, "rt", encoding="utf-8") as f:
            next(f)
            for line in f:
                faang.add(line.split("\t")[0].strip())
    seen, vals, per_sp = set(), set(), Counter()
    sp_vals = defaultdict(set)
    for p in sorted(glob.glob(str(RAW / "biosamples" / "breed_*.jsonl.gz"))):
        sp = Path(p).name[len("breed_"):-len(".jsonl.gz")]
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                a = r["accession"]
                if a not in faang or a in seen:
                    continue
                bs = [norm(b) for b in (r.get("breed_raw") or []) if norm(b)]
                if not bs:
                    continue
                seen.add(a)
                per_sp[sp] += 1
                for b in bs:
                    vals.add((r.get("taxId"), b))
                    sp_vals[sp].add((r.get("taxId"), b))
    return {"label": "DIAGNOSTIK DESKRIPTIF, tidak mengubah gerbang", "id_faang_organism_specimen": len(faang),
            "sampel_faang_dengan_breed_biosamples": len(seen), "nilai_unik_taxId_breed_norm": len(vals),
            "per_spesies_sampel": {s: per_sp.get(s, 0) for s in SP_ORDER},
            "per_spesies_nilai_unik": {s: len(sp_vals.get(s, ())) for s in SP_ORDER}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="baca raw/ saja, tanpa unduh")
    a = ap.parse_args()
    if not a.offline:
        if F_ORG.exists() and F_VBO.exists() and F_LOG.exists():
            print("raw sudah ada; unduhan dilewati (hapus berkas untuk mengunduh ulang)")
        else:
            download()
    log = json.loads(F_LOG.read_text(encoding="utf-8"))
    for key, p in (("faang_organism", F_ORG), ("vbo_obo", F_VBO)):
        if sha256(p) != log[key]["sha256"]:
            raise SystemExit(f"sha256 tidak cocok: {p}")
    with gzip.open(F_ORG, "rt", encoding="utf-8") as f:
        d = json.load(f)
    hits = d["hits"]["hits"]
    sp_tot, sp_met, other, pairs, multi_lbo, other_prefix = analyse_faang(hits)
    lbo2vbo, obo = parse_obo(F_VBO)

    cols = ["total", "breed_text_terisi", "prefiks_LBO", "not_applicable", "kosong", "prefiks_lain"]
    per_sp = {}
    for s in SP_ORDER:
        c = sp_tot[s]
        row = {k: c.get(k, 0) for k in cols}
        row["lbo_tanpa_teks"] = c.get("lbo_tanpa_teks", 0)
        row["pasangan_unik_raw_lbo"] = len(pairs[s])
        row["id_lbo_unik"] = len({l for _, l in pairs[s]})
        per_sp[s] = row
    tot = {k: sum(per_sp[s][k] for s in SP_ORDER) for k in cols + ["lbo_tanpa_teks"]}
    all_pairs = set().union(*pairs.values())
    lbo_all = {l for _, l in all_pairs}
    tot["pasangan_unik_raw_lbo_gabungan"] = len(all_pairs)
    tot["pasangan_unik_spesies_raw_lbo"] = sum(len(p) for p in pairs.values())
    tot["id_lbo_unik_gabungan"] = len(lbo_all)
    per_met = {s: {m: dict(sorted(c.items())) for m, c in sorted(sp_met[s].items())} for s in SP_ORDER}

    with_x = sorted(l for l in lbo_all if lbo2vbo.get(l))
    without = sorted(l for l in lbo_all if not lbo2vbo.get(l))
    pct = len(with_x) / len(lbo_all) if lbo_all else 0.0
    labels = defaultdict(set)
    for r, l in all_pairs:
        labels[l].add(r)
    obs_only = set(obo["lbo_hanya_obsolete"])
    no_x = [{"lbo": l, "raw": sorted(labels[l]), "spesies": sorted(s for s in SP_ORDER if any(x == l for _, x in pairs[s])),
             "xref_hanya_obsolete": l in obs_only} for l in without]
    pair_with = [(r, l) for r, l in all_pairs if lbo2vbo.get(l)]
    pair_ratio = len(pair_with) / len(all_pairs) if all_pairs else 0.0
    exp_pairs = {(r, v) for r, l in all_pairs for v in lbo2vbo.get(l, ())}
    one_pairs = {(r, next(iter(lbo2vbo[l]))) for r, l in all_pairs if len(lbo2vbo.get(l, ())) == 1}
    n_dropped = len(all_pairs) - len(pair_with)
    map_1n = sorted(l for l in lbo_all if len(lbo2vbo.get(l, ())) > 1)
    vbo_hit = defaultdict(set)
    for l in lbo_all:
        for v in lbo2vbo.get(l, ()):
            vbo_hit[v].add(l)
    n1 = sorted(v for v, ls in vbo_hit.items() if len(ls) > 1)
    g_i = len(exp_pairs) >= GATE_I
    g_ii = pct >= GATE_II
    res = {
        "id": "exp:pilot-b-silver-ras",
        "parameter": {"taxa": {str(k): v for k, v in TAXA.items()}, "normalisasi": "trim+lowercase", "ambang_i": GATE_I,
                      "ambang_ii": GATE_II, "definisi_pasangan": "FAANG organism breed.text + breed.ontologyTerms (LBO) saja"},
        "sumber": {"faang_organism": log["faang_organism"], "vbo_obo": log["vbo_obo"], "ols4_vbo": log["ols4_vbo"]},
        "faang_total_organism": len(hits),
        "faang_non_enam_spesies": dict(sorted(other.items())),
        "faang_organism_enam_spesies": sum(per_sp[s]["total"] for s in SP_ORDER),
        "faang_prefiks_lain_contoh": dict(sorted(other_prefix.items())),
        "faang_organism_dengan_lbo_ganda": multi_lbo,
        "per_spesies": per_sp, "total_enam_spesies": tot, "per_spesies_per_standardMet": per_met,
        "vbo_parse": obo,
        "gerbang_ii": {"id_lbo_unik": len(lbo_all), "dengan_xref_vbo": len(with_x), "tanpa_xref_vbo": len(without),
                       "persen": round(100 * pct, 2), "ambang_persen": 70, "lolos": g_ii,
                       "pelengkap_pasangan_dengan_xref": len(pair_with), "pelengkap_pasangan_total": len(all_pairs),
                       "pelengkap_rasio_pasangan_persen": round(100 * pair_ratio, 2),
                       "lbo_tanpa_xref": no_x,
                       "lbo_1_ke_n_vbo_di_faang": map_1n, "vbo_n_ke_1_lbo_di_faang": n1},
        "gerbang_i": {"pasangan_raw_lbo_unik_gabungan": len(all_pairs), "pasangan_tanpa_xref_dibuang": n_dropped,
                      "pasangan_raw_vbo_unik_ekspansi_1n": len(exp_pairs), "pasangan_raw_vbo_unik_hanya_1_ke_1": len(one_pairs),
                      "ambang": GATE_I,
                      "batas_atas_test_70persen": {"ekspansi_1n": int(len(exp_pairs) * 0.7), "hanya_1_ke_1": int(len(one_pairs) * 0.7)},
                      "lolos": g_i, "catatan": "split TIDAK dibangun di pilot ini (pilot (g), seed 42)"},
        "status": {"gerbang_i": "LOLOS" if g_i else "GAGAL", "gerbang_ii": "LOLOS" if g_ii else "GAGAL",
                   "silver_ras": "evaluasi utama" if (g_i and g_ii) else "pendukung; evaluasi ras bersandar pada Gold"},
        "diagnostik": diagnostik(),
    }
    PROC.mkdir(exist_ok=True)
    CONF.mkdir(exist_ok=True)
    (PROC / "pilot_b.json").write_text(json.dumps(res, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    write_md(res, log)
    write_yaml(log)
    print(json.dumps(res["status"], ensure_ascii=False), "i:", len(exp_pairs), "ii%:", round(100 * pct, 2))


def write_md(r, log):
    gi, gii, t, dg = r["gerbang_i"], r["gerbang_ii"], r["total_enam_spesies"], r["diagnostik"]
    L = ["# Pilot (b): gerbang Silver ras", "",
         f"Tanggal unduh: {log['tanggal']}. Dibangkitkan oleh `experiment-data/src/pilot/pilot_b_silver_breed.py` (`--offline` membaca `raw/`). Provenans: `experiment-data/config/versions_pilot_b.yaml`.", "",
         "## Metode",
         f"- Sumber pasangan (keputusan peneliti, definisi terdaftar saja): FAANG Data Portal indeks `organism`, `breed.text` + `breed.ontologyTerms` (LBO). URL: `{FAANG_URL}` ({r['faang_total_organism']} organism, sha256 `{log['faang_organism']['sha256']}`).",
         "- Spesies difilter lewat `organism.ontologyTerms` NCBITaxon (9913 sapi, 9823 babi, 9031 ayam, 9940 domba, 9925 kambing, 9796 kuda); string atau list ditangani. Spesies lain dan organism kosong dihitung terpisah (informasi).",
         "- Kategori breed: `prefiks_LBO` (ontologyTerms memuat LBO_), `not_applicable`, `kosong`, `prefiks_lain`. Normalisasi raw = trim + lowercase.",
         f"- VBO `{log['vbo_obo']['url']}` (data-version header `{log['vbo_obo']['data_version_header']}`, sha256 `{log['vbo_obo']['sha256']}`); OLS4 version `{log['ols4_vbo']['version']}`, loaded `{log['ols4_vbo']['loaded']}`. Term obsolete diabaikan; qualifier xref dibuang.",
         "- Gerbang (i): pasangan unik (raw, VBO) gabungan spesies setelah terjemahan LBO->VBO; hasilnya BATAS ATAS split test (test = 70%). Split tidak dibangun di sini (pilot (g), seed 42).",
         "- Gerbang (ii): % ID LBO unik FAANG (enam spesies) dengan xref ke >=1 VBO non-obsolete.", "",
         "## Gerbang", "",
         f"- (i) pasangan unik (raw, VBO) >= {GATE_I}: ekspansi 1:n = {gi['pasangan_raw_vbo_unik_ekspansi_1n']}; hanya 1:1 = {gi['pasangan_raw_vbo_unik_hanya_1_ke_1']} -> **{r['status']['gerbang_i']}**. Batas atas test (70%): {gi['batas_atas_test_70persen']['ekspansi_1n']} (1:n) / {gi['batas_atas_test_70persen']['hanya_1_ke_1']} (1:1). Pasangan (raw, LBO) unik {gi['pasangan_raw_lbo_unik_gabungan']}, dibuang tanpa xref {gi['pasangan_tanpa_xref_dibuang']}.",
         f"- (ii) ID LBO unik dengan xref VBO >= 70%: {gii['dengan_xref_vbo']}/{gii['id_lbo_unik']} = {gii['persen']}% -> **{r['status']['gerbang_ii']}**. Pelengkap tingkat pasangan: {gii['pelengkap_pasangan_dengan_xref']}/{gii['pelengkap_pasangan_total']} = {gii['pelengkap_rasio_pasangan_persen']}%.",
         f"- Status Silver ras: {r['status']['silver_ras']}.", "",
         "## Cakupan per spesies (organism FAANG)", "",
         "| Spesies | total | breed.text terisi | prefiks LBO | not applicable | kosong | prefiks lain | ID LBO unik | pasangan unik (raw, LBO) |",
         "|---|---|---|---|---|---|---|---|---|"]
    for s in SP_ORDER:
        p = r["per_spesies"][s]
        L.append(f"| {s} | {p['total']} | {p['breed_text_terisi']} | {p['prefiks_LBO']} | {p['not_applicable']} | {p['kosong']} | {p['prefiks_lain']} | {p['id_lbo_unik']} | {p['pasangan_unik_raw_lbo']} |")
    L.append(f"| TOTAL | {t['total']} | {t['breed_text_terisi']} | {t['prefiks_LBO']} | {t['not_applicable']} | {t['kosong']} | {t['prefiks_lain']} | {t['id_lbo_unik_gabungan']} (gabungan) | {t['pasangan_unik_raw_lbo_gabungan']} (gabungan), {t['pasangan_unik_spesies_raw_lbo']} (per spesies) |")
    L += ["", f"Di luar enam spesies / organism kosong (informasi): {json.dumps(r['faang_non_enam_spesies'], ensure_ascii=False)}. Total organism: {r['faang_total_organism']}. Organism dengan >1 LBO: {r['faang_organism_dengan_lbo_ganda']}.", "",
          "Per standardMet: lihat `processed/pilot_b.json` kunci `per_spesies_per_standardMet`.", "",
          "## Parse VBO", "", "```", json.dumps(r["vbo_parse"], indent=1, sort_keys=True), "```", "",
          f"Pemetaan LBO->VBO 1:n pada ID FAANG: {gii['lbo_1_ke_n_vbo_di_faang']}. VBO dengan >1 LBO FAANG (n:1): {gii['vbo_n_ke_1_lbo_di_faang']}.", "",
          f"## ID LBO tanpa xref VBO ({gii['tanpa_xref_vbo']})", "", "| LBO | spesies | teks raw | xref hanya obsolete |", "|---|---|---|---|"]
    for x in gii["lbo_tanpa_xref"]:
        L.append(f"| {x['lbo']} | {', '.join(x['spesies'])} | {'; '.join(x['raw'])} | {x['xref_hanya_obsolete']} |")
    L += ["", "## Diagnostik deskriptif (TIDAK mengubah gerbang)", "",
          f"- ID FAANG (organism+specimen): {dg['id_faang_organism_specimen']}",
          f"- Sampel FAANG ber-breed di BioSamples (raw, `breed_*.jsonl.gz`): {dg['sampel_faang_dengan_breed_biosamples']}",
          f"- Nilai unik (taxId, breed norm): {dg['nilai_unik_taxId_breed_norm']}",
          f"- Per spesies sampel: {dg['per_spesies_sampel']}; nilai unik: {dg['per_spesies_nilai_unik']}", ""]
    (PROC / "pilot_b.md").write_text("\n".join(L), encoding="utf-8")


def write_yaml(log):
    import importlib.metadata as im
    q = lambda s: json.dumps(s, ensure_ascii=False)
    Y = ["# Provenans pilot (b), dibangkitkan oleh pilot_b_silver_breed.py", f"tanggal_unduh: {q(log['tanggal'])}", "versi:",
         f"  python: {q(platform.python_version())}", f"  requests: {q(im.version('requests'))}", "parameter:",
         f"  ambang_gerbang_i: {GATE_I}", f"  ambang_gerbang_ii: {GATE_II}", "  normalisasi: \"trim+lowercase\"", "sumber:"]
    for k in ("faang_organism", "vbo_obo", "ols4_vbo"):
        Y.append(f"  {k}:")
        for kk, vv in sorted(log[k].items()):
            Y.append(f"    {kk}: {q(vv)}")
    Y += ["berkas_raw:"]
    for p in (F_ORG, F_VBO):
        Y += [f"  - path: {q(p.relative_to(ROOT).as_posix())}", f"    sha256: {q(sha256(p))}", f"    ukuran_byte: {p.stat().st_size}"]
    (CONF / "versions_pilot_b.yaml").write_text("\n".join(Y) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
