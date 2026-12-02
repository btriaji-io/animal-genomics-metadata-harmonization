"""Pilot (g) tahap 1 (g1): persiapan data. Split Silver dev/test, sampel Gold, paket anotasi, audit Exact.
TIDAK memanggil LLM, TIDAK menyetel T_fuzzy/M_margin, TIDAK mengevaluasi apa pun pada test atau Gold.
Pakai (dari root proyek):  python data-eksperimen/src/pilot/pilot_g1_split_gold.py            (unduh yang belum ada + OLS4)
                           python data-eksperimen/src/pilot/pilot_g1_split_gold.py --offline  (hanya raw/ + cache OLS4)
Seed (config/versions_pilot_g1.yaml): split Silver 42, sampling Gold 7, audit Exact 7 (aliran RNG terpisah).
Keluaran: processed/silver/*, processed/gold/*, processed/pilot_g1.{md,json}, config/versions_pilot_g1.yaml.
Laporan hanya memuat UKURAN dan statistik pool; tidak ada metrik akurasi apa pun."""
import argparse, datetime, gzip, hashlib, csv, json, math, platform, random, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path

import duckdb
import requests
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]           # data-eksperimen/
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
from cascade.normalize import normalize, ABBR_PATH           # noqa: E402
from cascade import normalize as _normmod                     # noqa: E402
from cascade.ontology_loader import parse_obo, vbo_candidates, uberon_candidates, VBO_ROOTS, UBERON_ROOT  # noqa: E402
from cascade.exact import ExactMatcher, SCOPES_DEFAULT        # noqa: E402
import pilot_b_silver_ras as pb                               # noqa: E402
from pilot_f_ena_pool import PLACEHOLDERS, TAXA, CSV_OPTS      # noqa: E402

RAW, PROC, CONF = ROOT / "raw", ROOT / "processed", ROOT / "config"
SILVER, GOLD = PROC / "silver", PROC / "gold"
SP = list(TAXA.values())                  # sapi, babi, ayam, domba, kambing, kuda
SPTAX = {v: k for k, v in TAXA.items()}
ATTR = ["breed", "tissue"]
SEED_SPLIT, SEED_GOLD, SEED_AUDIT = 42, 7, 7
DEV_FRAC = 0.30
GOLD_TARGET, GOLD_MIN_STRATUM = 24, 20     # target per strata (usulan 20-25 -> 24 => 288 total bila semua penuh); strata < 20 digabung
AUDIT_N = 50
UBERON_VER = "2026-11-05"
UBERON_URL = f"http://purl.obolibrary.org/obo/uberon/releases/{UBERON_VER}/uberon-basic.obo"
F_UBERON = RAW / "ontology" / f"uberon-{UBERON_VER}-basic.obo"
F_VBO = pb.F_VBO
F_ORG = pb.F_ORG
F_SPEC = RAW / "faang" / "specimen.organismpart.json.gz"
SPEC_URL = "https://api.faang.org/data/specimen/_search/?size=100000&_source=biosampleId,standardMet,organism,specimenFromOrganism.organismPart"
F_DLOG = RAW / "pilot_g1_download_log.json"
OLS = "https://www.ebi.ac.uk/ols4/api/search"
OLS_CACHE = RAW / "ols4_cache"
SPLIT_NAME = {"dev": "silver_dev.csv", "test": "silver_TEST_DISEGEL_jangan_dibuka_sebelum_konfigurasi_beku.csv"}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rel(p):
    return Path(p).relative_to(ROOT).as_posix()


def get(url, **kw):
    for i in range(5):
        try:
            r = requests.get(url, timeout=(30, 600), **kw)
            r.raise_for_status()
            return r
        except Exception as e:
            print("retry", i, e, file=sys.stderr)
            time.sleep(3 * (i + 1))
    raise SystemExit("gagal: " + url)


def _uberon_entry(content, url, today):
    m = re.search(rb"^data-version:\s*(\S+)", content[:5000], re.M)
    o = get("https://www.ebi.ac.uk/ols4/api/ontologies/uberon").json()
    h = hashlib.sha256(content).hexdigest()
    return {"url": url, "tanggal": today, "data_version_header": m.group(1).decode() if m else None, "sha256": h,
            "ukuran_byte": len(content), "ols4_uberon": {"loaded": o.get("loaded"), "numberOfTerms": o.get("numberOfTerms")},
            "catatan": "uberon-basic.obo dari rilis bertanggal purl.obolibrary.org (dialihkan ke GitHub release asset)"}


# ---------------------------------------------------------------- unduhan
def download(offline):
    log = json.loads(F_DLOG.read_text(encoding="utf-8")) if F_DLOG.exists() else {}
    today = datetime.date.today().isoformat()
    if not F_SPEC.exists():
        if offline:
            sys.exit("raw/faang/specimen.organismpart.json.gz tidak ada; jalankan tanpa --offline")
        total = get("https://api.faang.org/data/specimen/_search/?size=0&track_total_hits=true").json()["hits"]["total"]["value"]
        r = get(SPEC_URL)
        d = r.json()
        n = len(d["hits"]["hits"])
        if n != total:
            sys.exit(f"specimen terpotong: {n} != {total}")
        with open(F_SPEC, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=6) as g:
            g.write(r.content)
        log["faang_specimen"] = {"url": SPEC_URL, "tanggal": today, "total_api": total, "hits_diterima": n,
                                 "metode": "GET _search tunggal size=100000 (path berakhiran /_search/)", "sha256": sha256(F_SPEC),
                                 "ukuran_byte": F_SPEC.stat().st_size}
    if F_UBERON.exists() and "uberon_obo" not in log:
        log["uberon_obo"] = _uberon_entry(F_UBERON.read_bytes(), UBERON_URL, today)
    if not F_UBERON.exists():
        if offline:
            sys.exit("raw/ontology/uberon obo tidak ada; jalankan tanpa --offline")
        r = get(UBERON_URL)
        F_UBERON.write_bytes(r.content)
        log["uberon_obo"] = _uberon_entry(r.content, UBERON_URL, today)
    if log:
        F_DLOG.write_text(json.dumps(log, indent=1, sort_keys=True), encoding="utf-8")
    return log


# ---------------------------------------------------------------- Silver
def as_list(x):
    if x is None:
        return []
    return list(x) if isinstance(x, list) else [x]


def silver_breed(vbo_terms, vbo_cand):
    """(raw, VBO) per spesies dari definisi pilot (b). Mengembalikan baris + statistik."""
    d = json.loads(gzip.open(F_ORG, "rt", encoding="utf-8").read())
    hits = d["hits"]["hits"]
    _, _, _, pairs, _, _ = pb.analyse_faang(hits)
    lbo2vbo, _ = pb.parse_obo(F_VBO)
    rows, drop = [], 0
    for sp in SP:
        for raw, lbo in sorted(pairs[sp]):
            vs = sorted(lbo2vbo.get(lbo, ()))
            if not vs:
                drop += 1
            for v in vs:
                rows.append({"attribute": "breed", "species": sp, "raw_text": raw, "gold_id": v, "source_id": lbo,
                             "in_candidate_set": v in {t["id"] for t in vbo_cand[sp]}})
    return rows, {"pasangan_raw_lbo_unik": sum(len(pairs[s]) for s in SP), "pasangan_tanpa_xref_dibuang": drop}


def silver_tissue(uberon_ids_cand):
    d = json.loads(gzip.open(F_SPEC, "rt", encoding="utf-8").read())
    hits = d["hits"]["hits"]
    st = {sp: Counter() for sp in SP}
    pairs_u, pairs_b = {sp: set() for sp in SP}, {sp: set() for sp in SP}
    other = Counter()
    raw_ids = defaultdict(set)
    for h in hits:
        s = h["_source"]
        o = s.get("organism") or {}
        orgs = o.get("organism") if isinstance(o.get("organism"), dict) else o
        tid = None
        for t in as_list((orgs or {}).get("ontologyTerms")):
            m = re.search(r"NCBITaxon_(\d+)", str(t))
            if m and int(m.group(1)) in TAXA:
                tid = int(m.group(1))
                break
        if tid is None:
            other["spesies_lain_atau_kosong"] += 1
            continue
        sp = TAXA[tid]
        st[sp]["specimen_total"] += 1
        op = (s.get("specimenFromOrganism") or {}).get("organismPart")
        if isinstance(op, list):
            other["organismPart_list"] += 1
            op = op[0] if op else None
        if not isinstance(op, dict):
            st[sp]["tanpa_organismPart"] += 1
            continue
        text = pb.norm(op.get("text"))
        terms = [str(t) for t in as_list(op.get("ontologyTerms")) if t]
        if not text:
            st[sp]["organismPart_teks_kosong"] += 1
            continue
        st[sp]["organismPart_terisi"] += 1
        ub = sorted({re.search(r"(UBERON_\d+)", t).group(1).replace("_", ":") for t in terms if re.search(r"UBERON_\d+", t)})
        bt = sorted({re.search(r"(BTO_\d+)", t).group(1).replace("_", ":") for t in terms if re.search(r"BTO_\d+", t)})
        if ub:
            st[sp]["rekaman_UBERON"] += 1
            for u in ub:
                pairs_u[sp].add((text, u))
            if bt:
                st[sp]["rekaman_UBERON_dan_BTO"] += 1
                for b in bt:
                    pairs_b[sp].add((text, b))
        elif bt:
            st[sp]["rekaman_BTO_saja"] += 1
            for b in bt:
                pairs_b[sp].add((text, b))
        elif terms:
            st[sp]["rekaman_prefiks_lain"] += 1
            other["prefiks_lain:" + re.sub(r"\d+", "#", terms[0])[-40:]] += 1
        else:
            st[sp]["rekaman_tanpa_ontologyTerms"] += 1
    rows = []
    for sp in SP:
        for raw, u in sorted(pairs_u[sp]):
            rows.append({"attribute": "tissue", "species": sp, "raw_text": raw, "gold_id": u, "source_id": "",
                         "in_candidate_set": u in uberon_ids_cand})
    stats = {}
    for sp in SP:
        pu, pbb = pairs_u[sp], pairs_b[sp]
        # BTO "saja" = pasangan (raw, BTO) pada rekaman tanpa UBERON; dihitung pada tingkat pasangan unik
        n_b = len(pbb)
        stats[sp] = {**{k: st[sp].get(k, 0) for k in ["specimen_total", "tanpa_organismPart", "organismPart_teks_kosong", "organismPart_terisi",
                                                          "rekaman_UBERON", "rekaman_UBERON_dan_BTO", "rekaman_BTO_saja",
                                                          "rekaman_prefiks_lain", "rekaman_tanpa_ontologyTerms"]},
                     "pasangan_unik_UBERON": len(pu), "pasangan_unik_BTO": n_b,
                     "pasangan_unik_sebelum_buang_BTO": len(pu) + n_b, "pasangan_unik_sesudah_buang_BTO": len(pu),
                     "persen_BTO_pasangan_unik": round(100 * n_b / (len(pu) + n_b), 2) if (len(pu) + n_b) else None,
                     "persen_BTO_rekaman_berontologi": round(100 * (st[sp]["rekaman_BTO_saja"]) /
                                                             max(1, st[sp]["rekaman_UBERON"] + st[sp]["rekaman_BTO_saja"]), 2),
                     "raw_unik_UBERON": len({r for r, _ in pu}),
                     "pasangan_UBERON_id_tidak_di_kandidat": sum(1 for _, u in pu if u not in uberon_ids_cand)}
    return rows, stats, {"total_specimen_api": len(hits), **dict(other)}


def split_silver(rows):
    """Bagi pada nilai unik raw_text; strata = (atribut, spesies dengan pasangan terbanyak untuk raw_text itu)."""
    units = defaultdict(list)
    for r in rows:
        units[r["raw_text"]].append(r)
    strat_units = defaultdict(list)
    for raw, rs in units.items():
        c = Counter((r["attribute"], r["species"]) for r in rs)
        order = {(a, s): i for i, (a, s) in enumerate((a, s) for a in ATTR for s in SP)}
        key = sorted(c, key=lambda k: (-c[k], order[k]))[0]
        strat_units[key].append(raw)
    rng = random.Random(SEED_SPLIT)
    assign = {}
    for a in ATTR:
        for s in SP:
            us = sorted(strat_units.get((a, s), []))
            rng.shuffle(us)
            n_dev = int(DEV_FRAC * len(us) + 0.5)
            for i, u in enumerate(us):
                assign[u] = ("dev" if i < n_dev else "test", (a, s))
    for r in rows:
        r["split"], st = assign[r["raw_text"]]
        r["stratum"] = f"{st[0]}|{st[1]}"
    return units, strat_units


def write_csv(path, rows, cols):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


# ---------------------------------------------------------------- pool ENA
def load_pool():
    con = duckdb.connect(":memory:")
    con.execute("SET threads=1")
    con.execute("CREATE TABLE ena(taxid INT, acc VARCHAR, tissue VARCHAR, datahub VARCHAR)")
    for t in TAXA:
        p = RAW / "ena" / f"{t}.tsv.gz"
        con.execute(f"INSERT INTO ena SELECT {t}, sample_accession, tissue_type, datahub FROM read_csv('{p.as_posix()}', {CSV_OPTS})")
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
    con.execute("""CREATE TABLE e AS SELECT taxid, acc, any_value(lower(trim(tissue))) tissue, any_value(datahub) datahub
        FROM ena WHERE acc IS NOT NULL AND acc<>'' GROUP BY taxid, acc""")
    con.execute("""CREATE TABLE nf AS SELECT e.taxid, e.acc, e.tissue, bsb.breed FROM e LEFT JOIN fid ON e.acc=fid.id LEFT JOIN bsb ON e.acc=bsb.accession
        WHERE fid.id IS NULL AND coalesce(e.datahub,'')<>'dcc_faang'""")
    ph = ",".join("'%s'" % x for x in PLACEHOLDERS)
    one = lambda s: con.execute(s).fetchone()[0]
    pool_n = one(f"""SELECT count(*) FROM nf WHERE (coalesce(breed,'')<>'' AND breed NOT IN ({ph})) OR (coalesce(tissue,'')<>'' AND tissue NOT IN ({ph}))""")
    n_multi = one(f"SELECT count(*) FROM nf WHERE breed LIKE '% | %'")
    terms = []
    q_b = f"""SELECT taxid, v, count(DISTINCT acc) FROM (SELECT taxid, acc, trim(unnest(string_split(breed,' | '))) v FROM nf
              WHERE coalesce(breed,'')<>'') WHERE v<>'' AND v NOT IN ({ph}) GROUP BY 1,2 ORDER BY 1,2"""
    q_t = f"""SELECT taxid, tissue v, count(*) FROM nf WHERE coalesce(tissue,'')<>'' AND tissue NOT IN ({ph}) GROUP BY 1,2 ORDER BY 1,2"""
    for a, q in (("breed", q_b), ("tissue", q_t)):
        for tid, v, n in con.execute(q).fetchall():
            terms.append({"attribute": a, "species": TAXA[tid], "raw_text": v, "n_records": n})
    return terms, {"pool_rekaman_breed_atau_tissue": pool_n, "rekaman_breed_multinilai_dipecah": n_multi}


# ---------------------------------------------------------------- OLS4
def ols_search(onto, q, offline, children=None):
    OLS_CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{onto}	{q}	{children}	100".encode("utf-8")).hexdigest()
    p = OLS_CACHE / f"{onto}_{key}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    if offline:
        sys.exit(f"cache OLS4 tidak ada untuk ({onto}, {q}); jalankan tanpa --offline")
    prm = {"q": q, "ontology": onto, "rows": 100, "type": "class", "obsoletes": "false", "fieldList": "obo_id,label,ontology_name,iri"}
    if children:
        prm["allChildrenOf"] = children
    r = get(OLS, params=prm)
    d = r.json()
    out = {"url": r.url, "tanggal": datetime.date.today().isoformat(), "numFound": d["response"]["numFound"],
           "docs": [{"obo_id": x.get("obo_id"), "label": x.get("label"), "ontology_name": x.get("ontology_name")} for x in d["response"]["docs"]]}
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    time.sleep(0.1)
    return out


def top3(attribute, species, raw, cand_ids, labels, offline):
    """Top-3 kandidat dari OLS4 search (bukan RapidFuzz). Urutan kueri (OLS4 = AND antar token):
    (1) teks mentah; (2) teks ternormalisasi (tanpa tanda baca/token umum); (3) tiap token (>=4 huruf, terpanjang dulu, maks 3).
    Hasil disaring ke himpunan kandidat spesies/cabang; peringkat OLS4 dipertahankan, kueri lebih awal diutamakan."""
    onto = "vbo" if attribute == "breed" else "uberon"
    children = "http://purl.obolibrary.org/obo/" + VBO_ROOTS[species].replace(":", "_") if attribute == "breed" else None
    nm = normalize(raw, attribute, species)
    toks = sorted({t for t in nm.split() if len(t) >= 4}, key=lambda t: (-len(t), t))[:3]
    qs = []
    for q in [raw, nm] + toks:
        if q and q not in qs:
            qs.append(q)
    out, nfound = [], 0
    for q in qs:
        res = ols_search(onto, q, offline, children)
        nfound = max(nfound, res["numFound"])
        for dd in res["docs"]:
            i = dd.get("obo_id")
            if i in cand_ids and i not in [x[0] for x in out]:
                out.append((i, labels[i]))
            if len(out) == 3:
                return out, nfound
    return out, nfound


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    dl = download(a.offline)
    dlog = json.loads(F_DLOG.read_text(encoding="utf-8"))
    blog = json.loads(pb.F_LOG.read_text(encoding="utf-8"))
    for key, p in (("faang_specimen", F_SPEC), ("uberon_obo", F_UBERON)):
        if sha256(p) != dlog[key]["sha256"]:
            sys.exit(f"sha256 tidak cocok: {p}")
    for key, p in (("faang_organism", F_ORG), ("vbo_obo", F_VBO)):
        if sha256(p) != blog[key]["sha256"]:
            sys.exit(f"sha256 tidak cocok: {p}")

    # ---- ontologi
    vbo = parse_obo(F_VBO)
    vcand = vbo_candidates(vbo)
    ub = parse_obo(F_UBERON)
    ucand = uberon_candidates(ub)
    ucand_ids = {t["id"] for t in ucand}
    onto = {"vbo_kandidat_per_spesies": {s: len(vcand[s]) for s in SP},
            "uberon_term_total_UBERON": sum(1 for i in ub if i.startswith("UBERON:")),
            "uberon_kandidat": len(ucand),
            "vbo_akar_kelas_ras": VBO_ROOTS, "uberon_akar": UBERON_ROOT}

    # ---- Silver
    rows_b, st_b = silver_breed(vbo, vcand)
    rows_t, st_t, st_t_other = silver_tissue(ucand_ids)
    rows = rows_b + rows_t
    units, strat_units = split_silver(rows)
    cols = ["pair_id", "attribute", "species", "raw_text", "gold_id", "source_id", "in_candidate_set", "stratum", "split", "silver_status"]
    for i, r in enumerate(sorted(rows, key=lambda r: (r["attribute"], r["species"], r["raw_text"], r["gold_id"]))):
        r["pair_id"] = f"S{i + 1:05d}"
        r["silver_status"] = "PENDUKUNG" if r["attribute"] == "breed" else "UTAMA"
    rows.sort(key=lambda r: r["pair_id"])
    dev = [r for r in rows if r["split"] == "dev"]
    test = [r for r in rows if r["split"] == "test"]
    write_csv(SILVER / SPLIT_NAME["dev"], dev, cols)
    write_csv(SILVER / SPLIT_NAME["test"], test, cols)
    dev_raw, test_raw = {r["raw_text"] for r in dev}, {r["raw_text"] for r in test}
    leak = dev_raw & test_raw
    assert not leak, f"kebocoran raw_text dev-test: {sorted(leak)[:5]}"
    strata_size = {}
    for at in ATTR:
        for s in SP:
            k = f"{at}|{s}"
            d_, t_ = [r for r in dev if r["stratum"] == k], [r for r in test if r["stratum"] == k]
            strata_size[k] = {"dev_pasangan": len(d_), "test_pasangan": len(t_), "dev_raw_unik": len({r["raw_text"] for r in d_}),
                              "test_raw_unik": len({r["raw_text"] for r in t_}), "total_pasangan": len(d_) + len(t_)}
    sil = {"pasangan_total": len(rows), "dev_pasangan": len(dev), "test_pasangan": len(test), "raw_unik_total": len(units),
           "dev_raw_unik": len(dev_raw), "test_raw_unik": len(test_raw), "overlap_raw_dev_test": len(leak),
           "per_strata": strata_size,
           "per_atribut_spesies_sebenarnya": {f"{at}|{s_}": {"dev_pasangan": sum(1 for r in dev if r["attribute"] == at and r["species"] == s_),
                                                              "test_pasangan": sum(1 for r in test if r["attribute"] == at and r["species"] == s_)} for at in ATTR for s_ in SP},
           "raw_text_lintas_atribut_atau_spesies": sum(1 for u, rs in units.items() if len({(r["attribute"], r["species"]) for r in rs}) > 1),
           "raw_text_dengan_lebih_dari_satu_id": sum(1 for u, rs in units.items() if len({r["gold_id"] for r in rs}) > 1),
           "strata_tanpa_dev": sorted(k for k, v in strata_size.items() if v["dev_raw_unik"] == 0 and v["total_pasangan"] > 0),
           "strata_kosong": sorted(k for k, v in strata_size.items() if v["total_pasangan"] == 0),
           "ras_pasangan_dibuang_tanpa_xref": st_b["pasangan_tanpa_xref_dibuang"], "ras_pasangan_raw_lbo_unik": st_b["pasangan_raw_lbo_unik"],
           "ras_pasangan_id_tidak_di_kandidat": sum(1 for r in rows_b if not r["in_candidate_set"]),
           "jaringan_per_spesies": st_t, "jaringan_catatan_lain": st_t_other,
           "sha256_dev": sha256(SILVER / SPLIT_NAME["dev"]), "sha256_test_disegel": sha256(SILVER / SPLIT_NAME["test"])}

    # ---- pool ENA + Exact
    pool, pool_info = load_pool()
    matchers = {}
    for s in SP:
        matchers[("breed", s)] = {"d": ExactMatcher(vcand[s], "breed", s, SCOPES_DEFAULT),
                                  "all": ExactMatcher(vcand[s], "breed", s, ("EXACT", "NARROW", "RELATED", "BROAD"))}
        matchers[("tissue", s)] = {"d": ExactMatcher(ucand, "tissue", s, SCOPES_DEFAULT),
                                   "all": ExactMatcher(ucand, "tissue", s, ("EXACT", "NARROW", "RELATED", "BROAD"))}
    labels = {t["id"]: t["name"] for t in list(vbo.values()) + ucand if t.get("id")}
    for t in pool:
        m = matchers[(t["attribute"], t["species"])]
        t["status"], t["ids"], t["via"] = m["d"].match(t["raw_text"])
        t["pure"] = m["d"].match_pure(t["raw_text"])[0]
        t["status_all"] = m["all"].match(t["raw_text"])[0]
        t["norm_empty"] = not normalize(t["raw_text"], t["attribute"], t["species"])
    ex = {}
    for at in ATTR:
        for s in SP:
            ts = [t for t in pool if t["attribute"] == at and t["species"] == s]
            R = lambda f: sum(t["n_records"] for t in ts if f(t))
            U = lambda f: sum(1 for t in ts if f(t))
            ex[f"{at}|{s}"] = {
                "unik": len(ts), "rekaman": R(lambda t: True),
                "unik_exact_norm": U(lambda t: t["status"] == "match"), "rekaman_exact_norm": R(lambda t: t["status"] == "match"),
                "unik_ambigu": U(lambda t: t["status"] == "ambiguous"), "rekaman_ambigu": R(lambda t: t["status"] == "ambiguous"),
                "unik_exact_murni": U(lambda t: t["pure"] == "match"), "rekaman_exact_murni": R(lambda t: t["pure"] == "match"),
                "unik_sensitivitas_semua_sinonim": U(lambda t: t["status_all"] == "match"),
                "rekaman_sensitivitas_semua_sinonim": R(lambda t: t["status_all"] == "match"),
                "unik_norm_kosong": U(lambda t: t["norm_empty"]),
                "unik_gagal_exact": U(lambda t: t["status"] != "match"), "rekaman_gagal_exact": R(lambda t: t["status"] != "match"),
                "unik_exact_via": dict(Counter(t["via"] for t in ts if t["status"] == "match"))}
    tot_ex = {}
    for at in ATTR + ["semua"]:
        keys = [k for k in ex if at == "semua" or k.startswith(at + "|")]
        tot_ex[at] = {f: sum(ex[k][f] for k in keys) for f in ex[keys[0]] if f != "unik_exact_via"}

    # ---- Gold
    pool_fail = {k: sorted([t for t in pool if f"{t['attribute']}|{t['species']}" == k and t["status"] != "match"],
                           key=lambda t: t["raw_text"]) for k in ex}
    frames = []   # (nama strata, [kunci strata], pool)
    merge_log = []
    for at in ATTR:
        ks = [f"{at}|{s}" for s in SP]
        small = [k for k in ks if len(pool_fail[k]) < GOLD_MIN_STRATUM]
        big = [k for k in ks if k not in small]
        if small and len(small) == 1 and big:
            nxt = min(big, key=lambda k: (len(pool_fail[k]), k))
            small, big = small + [nxt], [k for k in big if k != nxt]
        for k in big:
            frames.append((k, [k], pool_fail[k], GOLD_TARGET))
        if small:
            name = f"{at}|GABUNGAN({'+'.join(k.split('|')[1] for k in small)})"
            merged = sorted([t for k in small for t in pool_fail[k]], key=lambda t: (t["species"], t["raw_text"]))
            frames.append((name, small, merged, min(len(merged), GOLD_TARGET * len(small))))
            merge_log.append({"atribut": at, "strata_digabung": small, "ukuran_pool_per_strata": {k: len(pool_fail[k]) for k in small},
                              "ukuran_pool_gabungan": len(merged), "kuota": min(len(merged), GOLD_TARGET * len(small))})
    rng = random.Random(SEED_GOLD)
    chosen = []
    for name, ks, pl, q in frames:
        samp = rng.sample(pl, min(q, len(pl)))
        for t in samp:
            chosen.append({**t, "stratum_gold": name})
    rng.shuffle(chosen)
    for i, t in enumerate(chosen):
        t["term_id"] = f"G{i + 1:03d}"
    gold_size = Counter(t["stratum_gold"] for t in chosen)

    # kandidat OLS4 top-3
    gcols = ["term_id", "species", "attribute", "raw_text", "n_records", "cand1_id", "cand1_label", "cand2_id", "cand2_label",
             "cand3_id", "cand3_label", "annotator_id_choice", "unmappable", "note"]
    vcid = {s: {t["id"] for t in vcand[s]} for s in SP}
    ucid = ucand_ids
    grows, n_ols_short = [], 0
    for t in chosen:
        if t["attribute"] == "breed":
            tl, nf_ = top3("breed", t["species"], t["raw_text"], vcid[t["species"]], labels, a.offline)
        else:
            tl, nf_ = top3("tissue", t["species"], t["raw_text"], ucid, labels, a.offline)
        if len(tl) < 3:
            n_ols_short += 1
        r = {"term_id": t["term_id"], "species": t["species"], "attribute": t["attribute"], "raw_text": t["raw_text"],
             "n_records": t["n_records"], "annotator_id_choice": "", "unmappable": "", "note": ""}
        for j in range(3):
            r[f"cand{j + 1}_id"], r[f"cand{j + 1}_label"] = tl[j] if j < len(tl) else ("", "")
        grows.append(r)
    write_csv(GOLD / "gold_annotation_template.csv", grows, gcols)
    write_csv(GOLD / "gold_annotation_annotatorA.csv", grows, gcols)
    write_csv(GOLD / "gold_annotation_annotatorB.csv", grows, gcols)
    mcols = ["term_id", "species", "attribute", "raw_text", "n_records", "stratum_gold", "exact_status", "norm_empty"]
    write_csv(GOLD / "gold_sample_manifest.csv",
              [{**{c: t.get(c, "") for c in mcols}, "exact_status": t["status"]} for t in chosen], mcols)

    # ---- audit Exact (aliran RNG terpisah, seed 7)
    acols = ["audit_id", "species", "attribute", "raw_text", "n_records", "exact_id", "exact_label", "matched_via", "judgement", "note"]
    arows = []
    for at in ATTR:
        okp = sorted([t for t in pool if t["attribute"] == at and t["status"] == "match"], key=lambda t: (t["species"], t["raw_text"]))
        samp = random.Random(SEED_AUDIT).sample(okp, min(AUDIT_N, len(okp)))
        for t in samp:
            arows.append({"species": t["species"], "attribute": at, "raw_text": t["raw_text"], "n_records": t["n_records"],
                          "exact_id": t["ids"][0], "exact_label": labels[t["ids"][0]], "matched_via": t["via"], "judgement": "", "note": ""})
    random.Random(SEED_AUDIT).shuffle(arows)
    for i, r in enumerate(arows):
        r["audit_id"] = f"A{i + 1:03d}"
    write_csv(GOLD / "exact_audit_template.csv", arows, acols)

    gold = {"seed": SEED_GOLD, "target_per_strata": GOLD_TARGET, "min_pool_strata_tanpa_gabung": GOLD_MIN_STRATUM, "total_istilah": len(chosen),
            "ukuran_per_strata_gold": dict(sorted(gold_size.items())),
            "pool_gagal_exact_per_strata_12": {k: len(v) for k, v in pool_fail.items()},
            "rekaman_pool_gagal_exact_per_strata_12": {k: sum(t["n_records"] for t in v) for k, v in pool_fail.items()},
            "rekaman_istilah_terpilih_per_strata_12": {k: sum(t["n_records"] for t in chosen if f"{t['attribute']}|{t['species']}" == k) for k in ex},
            "istilah_terpilih_per_strata_12": {k: sum(1 for t in chosen if f"{t['attribute']}|{t['species']}" == k) for k in ex},
            "penggabungan_strata": merge_log, "istilah_ambigu_terpilih": sum(1 for t in chosen if t["status"] == "ambiguous"),
            "istilah_norm_kosong_terpilih": sum(1 for t in chosen if t["norm_empty"]),
            "istilah_kandidat_ols4_kurang_dari_3": n_ols_short, "n_audit": Counter(r["attribute"] for r in arows)}
    gold["n_audit"] = dict(gold["n_audit"])

    out = {"pilot": "g1", "seed": {"split_silver": SEED_SPLIT, "gold": SEED_GOLD, "audit_exact": SEED_AUDIT}, "dev_frac": DEV_FRAC,
           "ontologi": onto, "silver": sil, "pool": {**pool_info, "statistik_exact_per_strata": ex, "total_exact": tot_ex,
                                                       "catatan": "statistik pool (bukan evaluasi): Exact = cocok unik ke label/sinonim EXACT setelah normalisasi"},
           "gold": gold}
    PROC.mkdir(exist_ok=True)
    (PROC / "pilot_g1.json").write_text(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    write_yaml(dlog, blog)
    write_md(out, dlog, blog)
    print(json.dumps({"silver": {k: sil[k] for k in ("pasangan_total", "dev_pasangan", "test_pasangan", "overlap_raw_dev_test")},
                      "gold_total": len(chosen), "pool": pool_info, "gold_strata": gold["ukuran_per_strata_gold"]}, indent=1, ensure_ascii=False))


def write_yaml(dlog, blog):
    import importlib.metadata as im
    files = {}
    for p in [F_VBO, F_UBERON, F_ORG, F_SPEC, ABBR_PATH, Path(_normmod.__file__)] + sorted((RAW / "ena").glob("*.tsv.gz")) + \
             sorted((RAW / "biosamples").glob("breed_*.jsonl.gz")) + [RAW / "faang" / "organism.ids.tsv.gz", RAW / "faang" / "specimen.ids.tsv.gz"]:
        files[rel(p) if str(p).startswith(str(ROOT)) else str(p)] = {"sha256": sha256(p), "ukuran_byte": p.stat().st_size}
    y = {"pilot": "g1", "dibangkitkan_oleh": "src/pilot/pilot_g1_split_gold.py",
         "tanggal_unduh": {"specimen_dan_uberon": dlog["faang_specimen"]["tanggal"], "faang_organism_vbo": blog["tanggal"]},
         "seed": {"split_silver": SEED_SPLIT, "gold": SEED_GOLD, "audit_exact": SEED_AUDIT,
                  "catatan": "audit memakai seed 7 pada instans random.Random terpisah dari Gold"},
         "parameter": {"dev_fraksi": DEV_FRAC, "split_unit": "nilai unik raw_text (trim+lowercase)", "strata_split": "atribut x spesies (12)",
                       "gold_target_per_strata": GOLD_TARGET, "gold_min_pool_strata": GOLD_MIN_STRATUM, "audit_exact_per_atribut": AUDIT_N,
                       "sinonim_exact": list(SCOPES_DEFAULT), "kappa_usulan": 0.61,
                       "normalisasi": "NFKC, lowercase, tanda baca->spasi, hapus token umum atribut dan nama umum spesies yang sama (cascade/normalize.py)",
                       "tabel_singkatan": "kosong, dibekukan (cascade/abbreviations_v1.json)",
                       "kandidat_vbo": "turunan akar kelas ras per spesies, bukan instans per negara (relationship VBO:0300020)",
                       "kandidat_uberon": "turunan is_a anatomical entity UBERON:0001062, non-obsolete, minus term present_in_taxon hanya fungi/tumbuhan (pendekatan sederhana)"},
         "versi": {"python": platform.python_version(), "duckdb": im.version("duckdb"), "requests": im.version("requests"), "pyyaml": im.version("PyYAML")},
         "ontologi": {"vbo": blog["vbo_obo"], "uberon": dlog["uberon_obo"]},
         "sumber_unduhan": {"faang_organism": blog["faang_organism"], "faang_specimen": dlog["faang_specimen"],
                            "ols4_search": {"endpoint": OLS, "parameter": "q=<teks>&ontology=vbo|uberon&rows=100&type=class&obsoletes=false[&allChildrenOf=<IRI akar ras spesies>]; kueri bertingkat: mentah, ternormalisasi, token", "cache": "raw/ols4_cache/"}},
         "berkas": files}
    (CONF / "versions_pilot_g1.yaml").write_text("# Provenans pilot (g1), dibangkitkan oleh pilot_g1_split_gold.py\n" +
                                                 yaml.safe_dump(y, sort_keys=False, allow_unicode=True, width=200), encoding="utf-8")


def write_md(o, dlog, blog):
    s, p, g = o["silver"], o["pool"], o["gold"]
    L = ["# Pilot (g1): persiapan data (split Silver, sampel Gold, paket anotasi)", "",
         "Dibangkitkan oleh `data-eksperimen/src/pilot/pilot_g1_split_gold.py` (`--offline` membaca `raw/` dan cache OLS4). Provenans: `data-eksperimen/config/versions_pilot_g1.yaml`. "
         "Laporan ini hanya memuat ukuran dan statistik pool; tidak ada metrik akurasi, tidak ada LLM, tidak ada penyetelan `T_fuzzy`/`M_margin`, test dan Gold tidak dievaluasi.", "",
         f"Seed: split Silver {SEED_SPLIT}; Gold {SEED_GOLD}; audit Exact {SEED_AUDIT} (RNG terpisah). Dev:test = 30:70 pada nilai unik `raw_text`, strata atribut x spesies.", "",
         "## Ontologi dan kandidat", "",
         f"- VBO `{blog['vbo_obo']['data_version_header']}` sha256 `{blog['vbo_obo']['sha256']}`; kandidat ras per spesies (turunan kelas ras, tanpa instans per negara): {o['ontologi']['vbo_kandidat_per_spesies']}.",
         f"- UBERON `{dlog['uberon_obo']['data_version_header']}` (`{dlog['uberon_obo']['url']}`), sha256 `{dlog['uberon_obo']['sha256']}`; kandidat jaringan {o['ontologi']['uberon_kandidat']} dari {o['ontologi']['uberon_term_total_UBERON']} term UBERON (pembatas cabang sederhana: turunan `anatomical entity`, non-obsolete, minus term present_in_taxon hanya fungi/tumbuhan; tidak ada penyaringan taksonomi vertebrata yang lebih ketat).",
         "", "## Silver jaringan (FAANG specimen `specimenFromOrganism.organismPart`)", "",
         f"URL `{dlog['faang_specimen']['url']}`, {dlog['faang_specimen']['total_api']} specimen, sha256 `{dlog['faang_specimen']['sha256']}`. Spesies dari `organism.organism.ontologyTerms` (NCBITaxon). Catatan lain: {s['jaringan_catatan_lain']}.", "",
         "| Spesies | specimen | organismPart terisi | pasangan unik sebelum buang BTO | pasangan BTO | sesudah (UBERON) | % BTO pasangan | % BTO rekaman berontologi | raw unik UBERON | ID UBERON di luar kandidat |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    tj = Counter()
    for sp in SP:
        r = s["jaringan_per_spesies"][sp]
        L.append(f"| {sp} | {r['specimen_total']} | {r['organismPart_terisi']} | {r['pasangan_unik_sebelum_buang_BTO']} | {r['pasangan_unik_BTO']} | {r['pasangan_unik_sesudah_buang_BTO']} | {r['persen_BTO_pasangan_unik']} | {r['persen_BTO_rekaman_berontologi']} | {r['raw_unik_UBERON']} | {r['pasangan_UBERON_id_tidak_di_kandidat']} |")
        for k in ("specimen_total", "organismPart_terisi", "pasangan_unik_sebelum_buang_BTO", "pasangan_unik_BTO", "pasangan_unik_sesudah_buang_BTO"):
            tj[k] += r[k]
    L.append(f"| TOTAL | {tj['specimen_total']} | {tj['organismPart_terisi']} | {tj['pasangan_unik_sebelum_buang_BTO']} | {tj['pasangan_unik_BTO']} | {tj['pasangan_unik_sesudah_buang_BTO']} | | | | |")
    L += ["", "Kolom rekaman lain (UBERON/BTO saja/prefiks lain/tanpa ontologyTerms) per spesies: lihat `pilot_g1.json` kunci `silver.jaringan_per_spesies`.", "",
          "## Silver ras (pendukung)", "",
          f"Definisi pilot (b) tanpa perluasan: {s['ras_pasangan_raw_lbo_unik']} pasangan (raw, LBO), dibuang tanpa xref {s['ras_pasangan_dibuang_tanpa_xref']}; pasangan (raw, VBO) {sum(v['total_pasangan'] for k, v in s['per_strata'].items() if k.startswith('breed'))}; ID VBO di luar himpunan kandidat spesies: {s['ras_pasangan_id_tidak_di_kandidat']}.", "",
          "## Ukuran split Silver (12 strata)", "",
          f"Total pasangan {s['pasangan_total']} = dev {s['dev_pasangan']} + test {s['test_pasangan']}; raw_text unik {s['raw_unik_total']} (dev {s['dev_raw_unik']}, test {s['test_raw_unik']}). "
          f"Test DISEGEL: `processed/silver/{SPLIT_NAME['test']}` (sha256 `{s['sha256_test_disegel']}`); dev: `processed/silver/{SPLIT_NAME['dev']}` (sha256 `{s['sha256_dev']}`), berisi dev gabungan breed+jaringan untuk penyetelan ambang global di g2.", "",
          "| Strata (atribut/spesies) | dev pasangan | test pasangan | dev raw unik | test raw unik |", "|---|---|---|---|---|"]
    for k, v in s["per_strata"].items():
        L.append(f"| {k.replace('|', '/')} | {v['dev_pasangan']} | {v['test_pasangan']} | {v['dev_raw_unik']} | {v['test_raw_unik']} |")
    L += ["", "Hitungan di atas mengikuti strata penugasan (raw_text yang dipakai >1 spesies ditempatkan pada spesies dengan pasangan terbanyak). Hitungan menurut spesies sebenarnya setiap pasangan (semua pasangan, tanpa memandang strata penugasan):", "",
          "| atribut/spesies | dev pasangan | test pasangan |", "|---|---|---|"]
    for k, v in s["per_atribut_spesies_sebenarnya"].items():
        L.append(f"| {k.replace('|', '/')} | {v['dev_pasangan']} | {v['test_pasangan']} |")
    L += ["", f"- Strata dengan pasangan tetapi tanpa dev: {s['strata_tanpa_dev']}; strata kosong: {s['strata_kosong']}.",
          f"- raw_text yang muncul di >1 strata: {s['raw_text_lintas_atribut_atau_spesies']} (diberi strata dengan pasangan terbanyak; semua pasangannya di sisi split yang sama); raw_text dengan >1 ID: {s['raw_text_dengan_lebih_dari_satu_id']}.",
          f"- **Cek kebocoran:** overlap `raw_text` dev-test = {s['overlap_raw_dev_test']} (assert lolos).", "",
          "## Pool ENA non-FAANG dan tingkat Exact (statistik pool, bukan evaluasi)", "",
          f"Pool (breed ATAU tissue bermakna) = {p['pool_rekaman_breed_atau_tissue']:,} rekaman (pilot f: 243.137). Rekaman breed multinilai (dipecah per nilai): {p['rekaman_breed_multinilai_dipecah']}. "
          "Unit = (atribut, spesies, raw_text unik, trim+lowercase). Exact = cocok unik ke label atau sinonim EXACT setelah normalisasi; ambigu = >1 ID (tidak dihitung lolos); "
          "Exact murni = string identik tanpa normalisasi; sensitivitas = semua lingkup sinonim.", "",
          "| Strata | unik | rekaman | unik Exact | % unik | rekaman Exact | % rekaman | ambigu (unik) | Exact murni (unik) | sensitivitas semua sinonim (unik) | gagal Exact (unik) |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    pc = lambda a, b: f"{100 * a / b:.1f}" if b else "-"
    for k, v in list(p["statistik_exact_per_strata"].items()) + [(f"TOTAL {a}", v) for a, v in p["total_exact"].items()]:
        L.append(f"| {k.replace('|', '/')} | {v['unik']:,} | {v['rekaman']:,} | {v['unik_exact_norm']:,} | {pc(v['unik_exact_norm'], v['unik'])} | {v['rekaman_exact_norm']:,} | {pc(v['rekaman_exact_norm'], v['rekaman'])} | {v['unik_ambigu']:,} | {v['unik_exact_murni']:,} | {v['unik_sensitivitas_semua_sinonim']:,} | {v['unik_gagal_exact']:,} |")
    L += ["", "## Gold (sampel istilah gagal Exact)", "",
          f"Seed {g['seed']}; total {g['total_istilah']} istilah unik; target {g['target_per_strata']} per strata; strata dengan pool gagal-Exact < {g['min_pool_strata_tanpa_gabung']} digabung. Frekuensi rekaman dicatat, sampling pada istilah unik.", "",
          "| Strata | pool gagal Exact (unik) | rekaman pool | istilah terpilih | rekaman istilah terpilih |", "|---|---|---|---|---|"]
    for k in g["pool_gagal_exact_per_strata_12"]:
        L.append(f"| {k.replace('|', '/')} | {g['pool_gagal_exact_per_strata_12'][k]:,} | {g['rekaman_pool_gagal_exact_per_strata_12'][k]:,} | {g['istilah_terpilih_per_strata_12'][k]} | {g['rekaman_istilah_terpilih_per_strata_12'][k]:,} |")
    L += ["", f"Ukuran per strata sampling: {g['ukuran_per_strata_gold']}.", f"Penggabungan strata: {json.dumps(g['penggabungan_strata'], ensure_ascii=False) if g['penggabungan_strata'] else 'tidak ada'}.",
          f"Istilah terpilih yang ambigu pada Exact: {g['istilah_ambigu_terpilih']}; normalisasi kosong: {g['istilah_norm_kosong_terpilih']}; istilah dengan kandidat OLS4 < 3 (setelah penyaringan ke kandidat spesies/cabang): {g['istilah_kandidat_ols4_kurang_dari_3']}.", "",
          f"Audit Exact: {g['n_audit']} (50 hasil Exact acak per atribut, istilah unik, seed {SEED_AUDIT}) -> `processed/gold/exact_audit_template.csv`.", "",
          "## Berkas keluaran", "",
          "- `processed/silver/silver_dev.csv`, `processed/silver/" + SPLIT_NAME["test"] + "` (DISEGEL)",
          "- `processed/gold/gold_annotation_template.csv`, `gold_annotation_annotatorA.csv`, `gold_annotation_annotatorB.csv`, `gold_annotation_guideline.md`, `gold_sample_manifest.csv` (jangan diberikan ke anotator), `exact_audit_template.csv`", "",
          "## Batasan", "",
          "- Silver jaringan hanya dari organism part berontologi UBERON; pasangan BTO dibuang (proporsi di atas). Kandidat UBERON = cabang anatomi luas (bukan hanya vertebrata); ID Silver di luar himpunan kandidat tetap disimpan dan ditandai `in_candidate_set=False`.",
          "- Tabel singkatan Exact kosong (dibekukan); sinonim Exact = lingkup EXACT saja. Gold bergantung pada definisi ini; perubahan setelah ini mengubah populasi Gold.",
          "- Kandidat anotasi = top-3 OLS4 yang disaring ke himpunan kandidat spesies/cabang (anotator boleh mengisi ID lain). Peringkat OLS4 dapat membiaskan pilihan anotator (Bagian 11 butir bias kandidat).",
          "- \"Exact murni\" dihitung pada raw_text yang sudah trim+lowercase (konvensi pool pilot f; huruf besar asli tidak tersimpan), sehingga hampir selalu 0 untuk ras (label VBO berhuruf kapital) dan merupakan batas bawah.",
          "- Kandidat OLS4 dicari bertingkat (teks mentah, ternormalisasi, token terpanjang) karena pencarian OLS4 memakai AND antar token; istilah tanpa kandidat tetap masuk template (anotator mencari sendiri atau UNMAPPABLE).",
          "- Anotator belum ditentukan; Gold belum dianotasi. Tidak ada angka akurasi pada laporan ini."]
    (PROC / "pilot_g1.md").write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
