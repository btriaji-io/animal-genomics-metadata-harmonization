"""Pilot (f): tarik atribut breed MENTAH dari BioSamples API massal (perlu jaringan, resumable).
Endpoint: https://www.ebi.ac.uk/biosamples/samples  (Accept: application/hal+json)
Filter: attr:<kunci> (kunci 'breed' dan 'Breed'; filter case-sensitive) + attr:organism:<nama ilmiah>,
applyCurations=false (teks mentah pengirim), size=200 (maksimum yang diterima API), cursor dari _links.next
(link next TIDAK membawa applyCurations=false, jadi URL dirakit ulang dari token cursor).
Nama organisme = semua nilai distinct scientific_name pada snapshot ENA (21 nama); spesies final ditentukan JOIN ke ENA.
Keluaran: raw/biosamples/breed_<spesies>.jsonl.gz (dilampiri per halaman), raw/biosamples/state.json, raw/biosamples/pull_log.json
Opsi: --max-requests N (anggaran; berhenti dan simpan state bila terlampaui), --dry-list (cetak aliran)."""
import argparse, gzip, json, sys, time, datetime, urllib.parse
from pathlib import Path
import requests
import duckdb

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "raw"
OUT = RAW / "biosamples"
TAXA = {9913: "sapi", 9823: "babi", 9031: "ayam", 9940: "domba", 9925: "kambing", 9796: "kuda"}
KEYS = ["breed", "Breed"]
BASE = "https://www.ebi.ac.uk/biosamples/samples"
HDR = {"Accept": "application/hal+json"}
SIZE = 200
THROTTLE = 0.3


def names_per_species():
    con = duckdb.connect(":memory:")
    res = {}
    for t, sp in TAXA.items():
        rows = con.execute(f"SELECT DISTINCT scientific_name FROM read_csv('{(RAW/'ena'/f'{t}.tsv.gz').as_posix()}', delim='\t', header=true, quote='', escape='', all_varchar=true, compression='gzip') WHERE scientific_name<>'' ORDER BY 1").fetchall()
        res[sp] = [r[0] for r in rows]
    return res


def build_url(key, name, cursor):
    q = [("filter", f"attr:{key}"), ("filter", f"attr:organism:{name}"), ("applyCurations", "false"),
         ("size", str(SIZE)), ("cursor", cursor)]
    return BASE + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)


def fetch(url, stats):
    for i in range(6):
        time.sleep(THROTTLE)
        try:
            stats["requests"] += 1
            r = requests.get(url, headers=HDR, timeout=(30, 180))
            if r.status_code == 200:
                return r.json()
            print("HTTP", r.status_code, url, file=sys.stderr)
        except Exception as e:
            print("retry", i, e, file=sys.stderr)
        time.sleep(min(60, 3 * 2 ** i))
    raise SystemExit("gagal: " + url)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-requests", type=int, default=5000)
    ap.add_argument("--dry-list", action="store_true")
    ap.add_argument("--species", default="", help="batasi ke satu spesies (sapi,babi,ayam,domba,kambing,kuda); state = <out-dir>/state_<sp>.json")
    ap.add_argument("--out-dir", default="", help="default raw/biosamples")
    a = ap.parse_args()
    global OUT
    if a.out_dir:
        OUT = Path(a.out_dir) if Path(a.out_dir).is_absolute() else ROOT / a.out_dir
    OUT.mkdir(parents=True, exist_ok=True)
    plan = [(sp, key, nm) for sp, nms in names_per_species().items() if not a.species or sp == a.species for nm in nms for key in KEYS]
    if a.dry_list:
        for p in plan:
            print(p)
        print(len(plan), "aliran")
        return
    sp_state = OUT / (f"state_{a.species}.json" if a.species else "state.json")
    state = json.loads(sp_state.read_text(encoding="utf-8")) if sp_state.exists() else {}
    stats = {"requests": 0, "t0": time.time()}
    for sp, key, nm in plan:
        sid = f"{sp}|{key}|{nm}"
        st = state.get(sid, {"cursor": "*", "done": False, "pages": 0, "records": 0})
        if st["done"]:
            continue
        while True:
            if stats["requests"] >= a.max_requests:
                sp_state.write_text(json.dumps(state, indent=1), encoding="utf-8")
                print("ANGGARAN HABIS", stats["requests"], "aliran berhenti di", sid)
                raise SystemExit(2)
            d = fetch(build_url(key, nm, st["cursor"]), stats)
            samples = d.get("_embedded", {}).get("samples", [])
            with gzip.open(OUT / f"breed_{sp}.jsonl.gz", "at", encoding="utf-8") as f:
                for s in samples:
                    ch = s.get("characteristics", {})
                    f.write(json.dumps({"accession": s["accession"], "taxId": s.get("taxId"), "key": key,
                                        "query_organism": nm,
                                        "breed_raw": [x.get("text") for x in ch.get(key, [])],
                                        "organism_raw": [x.get("text") for x in ch.get("organism", [])]},
                                       ensure_ascii=False, sort_keys=True) + "\n")
            st["pages"] += 1
            st["records"] += len(samples)
            nxt = d.get("_links", {}).get("next", {}).get("href")
            if not samples or not nxt:
                st["done"] = True
            else:
                st["cursor"] = urllib.parse.parse_qs(urllib.parse.urlparse(nxt).query)["cursor"][0]
            state[sid] = st
            sp_state.write_text(json.dumps(state, indent=1), encoding="utf-8")  # resumable
            if st["done"]:
                break
        print(sid, st["records"], "rekaman", st["pages"], "halaman", "req total", stats["requests"], flush=True)
    log = {"tanggal": datetime.date.today().isoformat(), "request_sesi_terakhir": stats["requests"],
           "durasi_detik_sesi_terakhir": round(time.time() - stats["t0"], 1), "size": SIZE,
           "throttle_detik": THROTTLE, "aliran": state}
    (OUT / (f"pull_log_{a.species}.json" if a.species else "pull_log.json")).write_text(json.dumps(log, indent=1), encoding="utf-8")
    print("SELESAI", log["request_sesi_terakhir"], "request", log["durasi_detik_sesi_terakhir"], "detik")


if __name__ == "__main__":
    main()
