"""Pilot (f): unduh snapshot ENA sample + daftar FAANG. Perlu jaringan.
Keluaran: raw/ena/<taxid>.tsv.gz, raw/faang/{organism,specimen}.ids.tsv.gz, raw/download_log.json
Catatan: field `breed` TIDAK ada di ENA Portal API (result=sample); lihat pilot_f.md."""
import gzip, json, sys, time, hashlib, datetime
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "raw"
TAXA = {9913: "sapi", 9823: "babi", 9031: "ayam", 9940: "domba", 9925: "kambing", 9796: "kuda"}
FIELDS = ("sample_accession,secondary_sample_accession,scientific_name,tissue_type,"
          "sub_species,strain,cultivar,variety,checklist,datahub,collection_date")
ENA = "https://www.ebi.ac.uk/ena/portal/api"
FAANG = "https://api.faang.org/data"

def get(url, **kw):
    for i in range(5):
        try:
            r = requests.get(url, timeout=(30, 600), **kw)
            r.raise_for_status()
            return r
        except Exception as e:
            print("retry", i, e, file=sys.stderr); time.sleep(5 * (i + 1))
    raise SystemExit("gagal: " + url)

def main():
    log = {"tanggal": datetime.date.today().isoformat(), "ena": {}, "faang": {}}
    (RAW / "ena").mkdir(parents=True, exist_ok=True); (RAW / "faang").mkdir(parents=True, exist_ok=True)
    for t in TAXA:
        q = f"tax_tree({t})"
        url = f"{ENA}/search?result=sample&query={q}&fields={FIELDS}&format=tsv&limit=0"
        cnt = int(get(f"{ENA}/count?result=sample&query={q}").text.split()[-1])
        n = 0
        with get(url, stream=True) as r, gzip.open(RAW / "ena" / f"{t}.tsv.gz", "wb", compresslevel=6) as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        log["ena"][str(t)] = {"url": url, "count_api": cnt}
        print(t, cnt)
    for idx in ("organism", "specimen"):
        base = f"{FAANG}/{idx}/_search/"
        total = get(base + "?size=0&track_total_hits=true").json()["hits"]["total"]["value"]
        url = base + "?size=100000&_source=organism"
        hits = get(url).json()["hits"]["hits"]
        ids = {}
        for h in hits:
            o = h["_source"].get("organism") or {}
            ids[h["_id"]] = o.get("text") or (o.get("organism") or {}).get("text") or ""
        if len(ids) != total:
            raise SystemExit(f"{idx}: {len(ids)} != {total}")
        with gzip.open(RAW / "faang" / f"{idx}.ids.tsv.gz", "wt", encoding="utf-8", newline="") as f:
            f.write("biosample_id\tspecies_text\n")
            for k in sorted(ids): f.write(f"{k}\t{ids[k]}\n")
        log["faang"][idx] = {"url": url, "total_api": total, "unique_ids": len(ids), "method": "GET _search tunggal, size=100000 (from= diabaikan oleh API; POST membatasi size=10)"}
        print(idx, total, len(ids))
    (RAW / "download_log.json").write_text(json.dumps(log, indent=1), encoding="utf-8")

if __name__ == "__main__":
    main()
