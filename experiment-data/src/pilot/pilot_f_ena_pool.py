"""Pilot (f): hitung pool ENA non-FAANG (03 Bagian 8.3f).
Pakai:  python pilot_f_ena_pool.py --offline     (baca raw/ tanpa jaringan)
Tanpa --offline: jalankan pilot_f_download.py lebih dulu (jaringan).
Keputusan peneliti 2026-12-01: pool = non-FAANG dengan breed ATAU tissue_type terisi (setelah trim).
FAANG = ID FAANG Data Portal API ATAU datahub=dcc_faang (keputusan peneliti 2026-12-01).
Placeholder dihitung terpisah. CATATAN: field `breed` tidak ada di ENA Portal API (result=sample);
proxy breed = sub_species|strain|cultivar|variety dilaporkan sebagai analisis sensitivitas.
Tidak ada pengacakan; keluaran JSON deterministik (tanpa timestamp)."""
import argparse, gzip, hashlib, json, platform, subprocess, sys
from pathlib import Path
import duckdb

SEED = 42  # tidak dipakai (tanpa pengacakan); dicatat agar konsisten dengan file konfigurasi
ROOT = Path(__file__).resolve().parents[2]
RAW, OUT, CFG = ROOT / "raw", ROOT / "processed", ROOT / "config"
TAXA = {9913: "sapi", 9823: "babi", 9031: "ayam", 9940: "domba", 9925: "kambing", 9796: "kuda"}
EXPECT = {9913: "Bos taurus", 9823: "Sus scrofa", 9031: "Gallus gallus", 9940: "Ovis aries", 9925: "Capra hircus", 9796: "Equus caballus"}
PLACEHOLDERS = ["missing", "not collected", "not applicable", "na", "n/a", "n.a.", "unknown", "-", "--", "not provided",
                "not available", "not determined", "not specified", "none", "null", "nd", "unspecified", "?",
                "restricted access", "not known", "unk"]
GATE = 50000
PROXY = ["sub_species", "strain", "cultivar", "variety"]
CSV_OPTS = "delim='\\t', header=true, quote='', escape='', all_varchar=true, compression='gzip', strict_mode=false"


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    if not a.offline:
        subprocess.check_call([sys.executable, str(Path(__file__).with_name("pilot_f_download.py"))])
    con = duckdb.connect(":memory:")
    con.execute("SET threads=1")
    con.execute("CREATE TABLE ena(taxid INT, acc VARCHAR, sec VARCHAR, sci VARCHAR, tissue VARCHAR, sub_species VARCHAR, strain VARCHAR, cultivar VARCHAR, variety VARCHAR, checklist VARCHAR, datahub VARCHAR)")
    files = {}
    for t in TAXA:
        p = RAW / "ena" / f"{t}.tsv.gz"
        files[str(p.relative_to(ROOT)).replace("\\", "/")] = p
        con.execute(f"""INSERT INTO ena SELECT {t}, sample_accession, secondary_sample_accession, scientific_name, tissue_type,
            sub_species, strain, cultivar, variety, checklist, datahub
            FROM read_csv('{p.as_posix()}', {CSV_OPTS})""")
    po, ps = RAW / "faang" / "organism.ids.tsv.gz", RAW / "faang" / "specimen.ids.tsv.gz"
    for p in (po, ps):
        files[str(p.relative_to(ROOT)).replace("\\", "/")] = p
    con.execute(f"""CREATE TABLE faang AS
        SELECT biosample_id id, 'organism' src FROM read_csv('{po.as_posix()}', {CSV_OPTS})
        UNION ALL SELECT biosample_id, 'specimen' FROM read_csv('{ps.as_posix()}', {CSV_OPTS})""")
    ph = ",".join("'%s'" % x for x in PLACEHOLDERS)
    bsfiles = sorted((RAW / "biosamples").glob("breed_*.jsonl.gz"))
    if not bsfiles:
        sys.exit("raw/biosamples/breed_*.jsonl.gz tidak ada; jalankan pilot_f_biosamples_breed.py")
    for p in bsfiles:
        files[str(p.relative_to(ROOT)).replace("\\", "/")] = p
    con.execute("CREATE TABLE bsraw(accession VARCHAR, key VARCHAR, breed_raw VARCHAR[], organism_raw VARCHAR[], query_organism VARCHAR)")
    for p in bsfiles:
        con.execute(f"INSERT INTO bsraw SELECT accession, key, breed_raw, organism_raw, query_organism FROM read_json('{p.as_posix()}', format='newline_delimited', compression='gzip', columns={{accession:'VARCHAR', taxId:'BIGINT', key:'VARCHAR', query_organism:'VARCHAR', breed_raw:'VARCHAR[]', organism_raw:'VARCHAR[]'}})")
    # per (accession,key): gabungan nilai mentah distinct (trim), urut; per accession: kunci 'breed' diutamakan, lalu 'Breed'
    con.execute("""CREATE TABLE bs AS SELECT accession, list_sort(list_distinct(flatten(list(breed_raw)))) arr, key FROM bsraw GROUP BY accession, key""")
    con.execute("""CREATE TABLE bsa AS SELECT accession,
        any_value(lower(trim(array_to_string(list_sort(list_distinct(list_transform(list_filter(arr, lambda x: x IS NOT NULL), lambda x: trim(x)))), ' | ')))) FILTER (WHERE key='breed') b1,
        any_value(lower(trim(array_to_string(list_sort(list_distinct(list_transform(list_filter(arr, lambda x: x IS NOT NULL), lambda x: trim(x)))), ' | ')))) FILTER (WHERE key='Breed') b2,
        count(*) nkey FROM bs GROUP BY accession""")
    con.execute("CREATE TABLE bsb AS SELECT accession, coalesce(nullif(b1,''), b2) breed, (b1 IS NOT NULL) has_breed_key, (b2 IS NOT NULL) has_Breed_key FROM bsa")
    # satu rekaman = satu sample_accession; normalisasi trim + lowercase
    con.execute("""CREATE TABLE e AS SELECT taxid, acc, any_value(sec) sec, any_value(sci) sci,
        any_value(lower(trim(tissue))) tissue, any_value(lower(trim(sub_species))) sub_species, any_value(lower(trim(strain))) strain,
        any_value(lower(trim(cultivar))) cultivar, any_value(lower(trim(variety))) variety, any_value(datahub) datahub, any_value(checklist) checklist
        FROM ena WHERE acc IS NOT NULL AND acc<>'' GROUP BY taxid, acc""")
    con.execute("CREATE TABLE fid AS SELECT DISTINCT id FROM faang")
    con.execute("CREATE TABLE f AS SELECT e.*, bsb.breed, (fid.id IS NOT NULL) AS is_faang_api, (fid.id IS NOT NULL OR coalesce(e.datahub,'')='dcc_faang') AS is_faang FROM e LEFT JOIN fid ON e.acc=fid.id LEFT JOIN bsb ON e.acc=bsb.accession")
    t_f = "coalesce(tissue,'')<>''"
    t_p = f"coalesce(tissue,'') IN ({ph})"
    t_m = f"(coalesce(tissue,'')<>'' AND tissue NOT IN ({ph}))"
    b_f = "coalesce(breed,'')<>''"
    b_p = f"coalesce(breed,'') IN ({ph})"
    b_m = f"(coalesce(breed,'')<>'' AND breed NOT IN ({ph}))"
    prox_f = " OR ".join(f"coalesce({c},'')<>''" for c in PROXY)
    prox_m = " OR ".join(f"(coalesce({c},'')<>'' AND {c} NOT IN ({ph}))" for c in PROXY)
    prox_p = " OR ".join(f"coalesce({c},'') IN ({ph})" for c in PROXY)
    con.execute(f"CREATE TABLE nf AS SELECT *, ({t_f}) tf, ({t_p}) tp, ({t_m}) tm, ({b_f}) bf, ({b_p}) bp, ({b_m}) bm, ({prox_f}) pf, ({prox_m}) pm, ({prox_p}) pp FROM f WHERE NOT is_faang")
    res = {}
    for scope, cond in [(None, "1=1")] + [(t, f"taxid={t}") for t in TAXA]:
        k = "TOTAL" if scope is None else str(scope)
        r = {}
        one = lambda sql: con.execute(sql).fetchone()[0]
        r["semua_ena"] = one(f"SELECT count(*) FROM f WHERE {cond}")
        r["faang_terbuang"] = one(f"SELECT count(*) FROM f WHERE is_faang AND {cond}")
        r["datahub_dcc_faang_total"] = one(f"SELECT count(*) FROM f WHERE datahub='dcc_faang' AND {cond}")
        r["faang_via_datahub_saja_dikeluarkan"] = one(f"SELECT count(*) FROM f WHERE NOT is_faang_api AND coalesce(datahub,'')='dcc_faang' AND {cond}")
        r["non_faang"] = one(f"SELECT count(*) FROM nf WHERE {cond}")
        Q = lambda w: one(f"SELECT count(*) FROM nf WHERE {cond} AND ({w})")
        r["breed_terisi_termasuk_placeholder"] = Q("bf")
        r["breed_placeholder"] = Q("bp")
        r["breed_bermakna_tanpa_placeholder"] = Q("bm")
        r["tissue_terisi_termasuk_placeholder"] = Q("tf")
        r["tissue_placeholder"] = Q("tp")
        r["tissue_bermakna_tanpa_placeholder"] = Q("tm")
        r["proxy_breed_terisi_termasuk_placeholder"] = Q("pf")
        r["proxy_breed_placeholder_any"] = Q("pp")
        r["proxy_breed_bermakna"] = Q("pm")
        r["POOL_breed_atau_tissue_dengan_placeholder"] = Q("bf OR tf")
        r["POOL_breed_atau_tissue_tanpa_placeholder"] = Q("bm OR tm")
        r["pool_breed_saja_tanpa_placeholder"] = Q("bm AND NOT tm")
        r["pool_tissue_saja_tanpa_placeholder"] = Q("tm AND NOT bm")
        r["pool_breed_dan_tissue_tanpa_placeholder"] = Q("bm AND tm")
        r["pool_tissue_saja_dengan_placeholder_total_tissue"] = Q("tf")
        r["info_proxy_tambahan_tanpa_placeholder"] = Q("(bm OR tm OR pm) AND NOT (bm OR tm)")
        r["placeholder_per_nilai_breed"] = dict(con.execute(f"SELECT breed, count(*) FROM nf WHERE {cond} AND bp GROUP BY 1 ORDER BY 2 DESC, 1").fetchall())
        r["unik_breed_norm_bermakna"] = one(f"SELECT count(DISTINCT breed) FROM nf WHERE {cond} AND bm")
        r["top10_breed"] = [[v, c] for v, c in con.execute(f"SELECT breed, count(*) c FROM nf WHERE {cond} AND bm GROUP BY 1 ORDER BY c DESC, 1 LIMIT 10").fetchall()]
        # FAANG (informasi pilot b): cakupan breed BioSamples pada sampel FAANG
        r["faang_breed_terisi_bermakna"] = one(f"SELECT count(*) FROM f WHERE is_faang_api AND {cond} AND coalesce(breed,'')<>'' AND breed NOT IN ({ph})")
        r["faang_breed_placeholder"] = one(f"SELECT count(*) FROM f WHERE is_faang_api AND {cond} AND breed IN ({ph})")
        r["placeholder_per_nilai_tissue"] = dict(con.execute(f"SELECT tissue, count(*) FROM nf WHERE {cond} AND tp GROUP BY 1 ORDER BY 2 DESC, 1").fetchall())
        r["unik_tissue_norm_bermakna"] = one(f"SELECT count(DISTINCT tissue) FROM nf WHERE {cond} AND tm")
        r["top10_tissue"] = [[v, c] for v, c in con.execute(f"SELECT tissue, count(*) c FROM nf WHERE {cond} AND tm GROUP BY 1 ORDER BY c DESC, 1 LIMIT 10").fetchall()]
        for c in PROXY:
            r[f"terisi_bermakna_{c}"] = Q(f"coalesce({c},'')<>'' AND {c} NOT IN ({ph})")
        case = lambda c: f"CASE WHEN coalesce({c},'')<>'' AND {c} NOT IN ({ph}) THEN {c} END"
        r["top10_proxy_breed"] = [[v, c] for v, c in con.execute(
            f"SELECT v, count(*) c FROM (SELECT coalesce({case('strain')},{case('sub_species')},{case('cultivar')},{case('variety')}) v FROM nf WHERE {cond}) WHERE v IS NOT NULL GROUP BY 1 ORDER BY c DESC, 1 LIMIT 10").fetchall()]
        r["unik_proxy_breed_gabungan"] = one(
            f"SELECT count(DISTINCT v) FROM (SELECT unnest([sub_species,strain,cultivar,variety]) v FROM nf WHERE {cond}) WHERE v IS NOT NULL AND v<>'' AND v NOT IN ({ph})")
        r["scientific_name_ena_top5"] = dict(con.execute(f"SELECT sci, count(*) FROM f WHERE {cond} GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 5").fetchall()) if scope else None
        res[k] = r
    one = lambda sql: con.execute(sql).fetchone()[0]
    fa = {
        "id_organism_unik": one("SELECT count(DISTINCT id) FROM faang WHERE src='organism'"),
        "id_specimen_unik": one("SELECT count(DISTINCT id) FROM faang WHERE src='specimen'"),
        "id_faang_unik_gabungan": one("SELECT count(*) FROM fid"),
        "cocok_ke_ena_enam_spesies": one("SELECT count(*) FROM f WHERE is_faang_api"),
        "cocok_organism": one("SELECT count(DISTINCT e.acc) FROM e JOIN faang ON e.acc=faang.id AND faang.src='organism'"),
        "cocok_specimen": one("SELECT count(DISTINCT e.acc) FROM e JOIN faang ON e.acc=faang.id AND faang.src='specimen'"),
        "cocok_via_secondary_accession_tambahan_diagnostik": one("SELECT count(*) FROM f JOIN fid ON f.sec=fid.id WHERE NOT f.is_faang_api"),
        "catatan": "anti-join pada sample_accession; cocok_via_secondary hanya diagnostik, TIDAK dikeluarkan dari pool",
    }
    fa["biosamples_accession_unik_total"] = one("SELECT count(*) FROM bsb")
    fa_bs = {
        "biosamples_accession_unik_total": fa.pop("biosamples_accession_unik_total"),
        "biosamples_cocok_ke_ena_enam_spesies": one("SELECT count(*) FROM bsb JOIN e ON e.acc=bsb.accession"),
        "biosamples_tidak_cocok_ke_ena": one("SELECT count(*) FROM bsb WHERE accession NOT IN (SELECT acc FROM e)"),
        "biosamples_tidak_cocok_organism_mentah_top10": [list(x) for x in con.execute("""SELECT list_sort(list_distinct(organism_raw))::VARCHAR o, count(DISTINCT accession) c FROM bsraw WHERE accession NOT IN (SELECT acc FROM e) GROUP BY 1 ORDER BY c DESC, 1 LIMIT 10""").fetchall()],
        "akun_kunci_breed_huruf_kecil": one("SELECT count(DISTINCT accession) FROM bs WHERE key='breed'"),
        "akun_kunci_Breed_kapital": one("SELECT count(DISTINCT accession) FROM bs WHERE key='Breed'"),
        "akun_kedua_kunci": one("SELECT count(*) FROM (SELECT accession FROM bs GROUP BY 1 HAVING count(DISTINCT key)=2)"),
        "akun_hanya_Breed_kapital": one("SELECT count(*) FROM (SELECT accession FROM bs GROUP BY 1 HAVING count(DISTINCT key)=1 AND max(key)='Breed')"),
        "baris_mentah_tanpa_dedup": one("SELECT count(*) FROM bsraw"),
        "pasangan_accession_kunci_unik": one("SELECT count(*) FROM bs"),
        "duplikat_baris_dibuang": one("SELECT count(*) FROM bsraw") - one("SELECT count(*) FROM bs"),
        "faang_cocok_ena_total": fa["cocok_ke_ena_enam_spesies"],
    }
    tot = res["TOTAL"]
    g = lambda n: "LOLOS: total pool >= 50.000 -> kurva skala sesuai rencana" if n >= GATE else f"KURANG: kurva memakai maksimum {n}"
    P = lambda k: [tot[k], g(tot[k])]
    gerbang = {
        "ambang": GATE,
        "RESMI_breed_atau_tissue_tanpa_placeholder": P("POOL_breed_atau_tissue_tanpa_placeholder"),
        "RESMI_breed_atau_tissue_dengan_placeholder": P("POOL_breed_atau_tissue_dengan_placeholder"),
        "non_faang_tanpa_filter_atribut": tot["non_faang"],
        "per_spesies_ge_50000_tanpa_placeholder": {TAXA[t]: res[str(t)]["POOL_breed_atau_tissue_tanpa_placeholder"] >= GATE for t in TAXA},
        "per_spesies_ge_50000_dengan_placeholder": {TAXA[t]: res[str(t)]["POOL_breed_atau_tissue_dengan_placeholder"] >= GATE for t in TAXA},
    }
    out = {"pilot": "f", "seed": SEED, "placeholder_list": PLACEHOLDERS, "spesies": {str(t): TAXA[t] for t in TAXA},
           "faang": fa, "biosamples": fa_bs, "angka": res, "gerbang": gerbang}
    OUT.mkdir(parents=True, exist_ok=True)
    CFG.mkdir(parents=True, exist_ok=True)
    (OUT / "pilot_f.json").write_text(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    dl = json.loads((RAW / "download_log.json").read_text(encoding="utf-8"))
    ver = {"python": platform.python_version(), "duckdb": duckdb.__version__}
    try:
        import requests
        ver["requests"] = requests.__version__
    except Exception:
        pass
    L = ["# Provenans pilot (f), dibangkitkan oleh pilot_f_ena_pool.py", f'tanggal_unduh: "{dl["tanggal"]}"', "versi:"]
    L += [f'  {k}: "{v}"' for k, v in ver.items()]
    L += ["kueri_ena:"]
    for t, d in dl["ena"].items():
        L += [f'  "{t}":', f'    url: "{d["url"]}"', f'    count_api: {d["count_api"]}']
    L += ["kueri_faang:"]
    for t, d in dl["faang"].items():
        L += [f"  {t}:", f'    url: "{d["url"]}"', f'    metode: "{d["method"]}"', f'    total_api: {d["total_api"]}', f'    id_unik: {d["unique_ids"]}']
    pl = json.loads((RAW / "biosamples" / "pull_log.json").read_text(encoding="utf-8"))
    L += ["kueri_biosamples:", '  endpoint: "https://www.ebi.ac.uk/biosamples/samples"', '  header: "Accept: application/hal+json"',
          f'  pola_url: "?filter=attr:<kunci>&filter=attr:organism:<nama>&applyCurations=false&size={pl["size"]}&cursor=<token|*>"',
          f'  kunci_atribut: ["breed", "Breed"]', f"  throttle_detik: {pl['throttle_detik']}", "  aliran:"]
    for sid, st in sorted(pl["aliran"].items()):
        L += [f'    - id: "{sid}"', f"      halaman: {st['pages']}", f"      rekaman: {st['records']}", f"      selesai: {str(st['done']).lower()}"]
    L += ["berkas_raw:"]
    for rel, p in sorted(files.items()):
        if p.name.endswith(".jsonl.gz"):
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                n = sum(1 for _ in fh)
        else:
            n = one(f"SELECT count(*) FROM read_csv('{p.as_posix()}', {CSV_OPTS})")
        L += [f'  - path: "{rel}"', f'    sha256: "{sha256(p)}"', f"    ukuran_byte: {p.stat().st_size}", f"    baris_data: {n}"]
    (CFG / "versions_pilot_f.yaml").write_text("\n".join(L) + "\n", encoding="utf-8")

    md = ["# Pilot (f): ketersediaan pool ENA non-FAANG", "",
          f"Tanggal unduh: {dl['tanggal']}. Dibangkitkan oleh `experiment-data/src/pilot/pilot_f_ena_pool.py` (`--offline` membaca `raw/`). Provenans: `experiment-data/config/versions_pilot_f.yaml`.", "",
          "## Metode",
          "- Snapshot ENA Portal API `result=sample`, `tax_tree(<taxid>)`, enam spesies (taxid diverifikasi lewat ENA Taxonomy REST).",
          "- FAANG dikeluarkan dengan anti-join DuckDB (ENA - FAANG) pada `sample_accession` terhadap BioSample ID dari FAANG Data Portal API (indeks `organism` dan `specimen`).",
          "- Normalisasi: trim + lowercase. Placeholder (daftar di JSON) dihitung terpisah, tidak dibuang diam-diam.",
          "- Field `breed` TIDAK ada di ENA Portal API (`returnFields?result=sample`; `fields=breed` ditolak). Sumber `breed` = BioSamples API massal (keputusan peneliti 2026-12-01): `https://www.ebi.ac.uk/biosamples/samples`, `applyCurations=false` (teks mentah pengirim), `size=200` (maks; 1000 ditolak HTTP 400), paginasi cursor, kunci atribut `breed` dan `Breed` (filter `attr:` case-sensitive; `BREED`, `breed name` tidak ada hasil), nama organisme = 21 nilai `scientific_name` pada snapshot ENA. Spesies final ditentukan oleh JOIN `sample_accession` ke snapshot ENA, bukan nama organisme.",
          "- `applyCurations=false` diverifikasi dihormati: pada 200 sampel sapi yang sama, 17 sampel berbeda antara mode curated dan raw (kurasi menambah `ontologyTerms` LBO dan kunci duplikat berhuruf kecil/bawah-garis); teks breed identik.",
          "- Pool resmi = non-FAANG dengan `breed` (BioSamples) ATAU `tissue_type` (ENA) terisi setelah trim. Proxy `sub_species|strain|cultivar|variety` hanya kolom informasi.", "",
          "## Gerbang", ""]
    for k, v in gerbang.items():
        if isinstance(v, list):
            md.append(f"- {k}: {v[0]:,} -> {v[1]}")
    md.append(f"- non_faang_tanpa_filter_atribut: {gerbang['non_faang_tanpa_filter_atribut']:,}")
    md += ["", f"Per spesies >= 50.000 (informasi) tanpa placeholder: {gerbang['per_spesies_ge_50000_tanpa_placeholder']}; dengan placeholder: {gerbang['per_spesies_ge_50000_dengan_placeholder']}.", "",
           "## Tabel per spesies", "", "| Metrik | " + " | ".join(TAXA[t] for t in TAXA) + " | TOTAL |", "|---|" + "---|" * 7]
    keys = ["semua_ena", "faang_terbuang", "non_faang", "datahub_dcc_faang_total", "faang_via_datahub_saja_dikeluarkan",
            "tissue_terisi_termasuk_placeholder", "tissue_placeholder", "tissue_bermakna_tanpa_placeholder",
            "proxy_breed_terisi_termasuk_placeholder", "proxy_breed_placeholder_any", "proxy_breed_bermakna",
            "breed_terisi_termasuk_placeholder", "breed_placeholder", "breed_bermakna_tanpa_placeholder",
            "POOL_breed_atau_tissue_dengan_placeholder", "POOL_breed_atau_tissue_tanpa_placeholder",
            "pool_breed_saja_tanpa_placeholder", "pool_tissue_saja_tanpa_placeholder", "pool_breed_dan_tissue_tanpa_placeholder",
            "info_proxy_tambahan_tanpa_placeholder", "unik_breed_norm_bermakna",
            "faang_breed_terisi_bermakna", "faang_breed_placeholder",
            "terisi_bermakna_sub_species", "terisi_bermakna_strain", "terisi_bermakna_cultivar", "terisi_bermakna_variety",
            "unik_tissue_norm_bermakna", "unik_proxy_breed_gabungan"]
    for k in keys:
        md.append(f"| {k} | " + " | ".join(f"{res[str(t)][k]:,}" for t in TAXA) + f" | {res['TOTAL'][k]:,} |")
    md += ["", "## FAANG", ""] + [f"- {k}: {v}" for k, v in fa.items()]
    md += ["", "## BioSamples breed", ""] + [f"- {k}: {v}" for k, v in fa_bs.items()]
    md += ["", "## Top 10 breed BioSamples (TOTAL)", ""] + [f"- {v}: {c:,}" for v, c in tot["top10_breed"]]
    md += ["", "## Top 10 tissue bermakna (TOTAL)", ""] + [f"- {v}: {c:,}" for v, c in tot["top10_tissue"]]
    md += ["", "## Top 10 proxy breed (TOTAL)", ""] + [f"- {v}: {c:,}" for v, c in tot["top10_proxy_breed"]]
    md += ["", "Top 10 per spesies dan placeholder per nilai: lihat `pilot_f.json`.", "",
           "## Batasan",
           "- Breed berasal dari teks bebas pengirim BioSamples; kunci selain `breed`/`Breed` tidak ditarik. Cakupan breed pada sampel FAANG adalah informasi untuk pilot (b), bukan keputusan gerbang (b).",
           "- Proxy sub_species/strain/cultivar/variety bukan breed; hanya informasi.",
           "- Penanda FAANG utama = BioSample ID dari FAANG Data Portal; sampel `datahub=dcc_faang` yang tidak ada di daftar FAANG dilaporkan terpisah dan tetap di pool.",
           "- `tax_tree` mencakup subtakson; hitungan ENA berubah seiring waktu (snapshot 2026-12-01).",
           "- Placeholder dikenali lewat daftar tetap (exact match setelah trim+lowercase); varian lain terhitung nilai bermakna."]
    (OUT / "pilot_f.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(gerbang, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
