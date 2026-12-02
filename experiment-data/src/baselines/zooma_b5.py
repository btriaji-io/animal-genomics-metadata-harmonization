"""Baseline B5: ZOOMA via REST EBI + cache (03 Bagian 5, 10). Tanpa paper evaluasi 2021-2026; rujukan = dokumentasi EBI (non-paper).
Endpoint: https://www.ebi.ac.uk/spot/zooma/v2/api/services/annotate?propertyValue=<teks>&propertyType=<atribut>[&filter=ontologies:[vbo]]
Semua respons di-cache ke raw/zooma_cache/<sha256(url)>.json; kunci = hash URL ternormalisasi.
Bila ZOOMA gagal atau tidak mengembalikan ID VBO/UBERON, hasil dicatat apa adanya (tidak ada penggantian diam-diam)."""
import hashlib
import json
import time
import urllib.parse
from pathlib import Path

import requests

BASE = "https://www.ebi.ac.uk/spot/zooma/v2/api/services/annotate"
RANK = {"HIGH": 3, "GOOD": 2, "MEDIUM": 1, "LOW": 0}
ONTO = {"breed": "vbo", "tissue": "uberon"}
MIN_INTERVAL = 0.4          # detik antar permintaan non-cache (hormati rate limit)
_last = [0.0]


def build_url(raw, attribute, onto_filter):
    q = [("propertyValue", raw.strip()), ("propertyType", attribute)]
    if onto_filter:
        q.append(("filter", f"ontologies:[{ONTO[attribute]}]"))
    return BASE + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)


def query(raw, attribute, onto_filter, cache_dir, session=None):
    """-> dict {url,status,body,error?,from_cache}. 2xx/4xx dicache; 429/5xx/jaringan di-retry lalu dilaporkan (tidak dicache)."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    url = build_url(raw, attribute, onto_filter)
    f = cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")
    if f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        d["from_cache"] = True
        return d
    s = session or requests.Session()
    last_err = None
    for attempt in range(4):
        wait = MIN_INTERVAL - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            r = s.get(url, timeout=60, headers={"Accept": "application/json"})
            _last[0] = time.time()
            if r.status_code == 429 or r.status_code >= 500:
                last_err = f"HTTP {r.status_code}"
                time.sleep(2 ** (attempt + 1) * (3 if r.status_code == 429 else 1))
                continue
            try:
                body = r.json()
            except Exception:
                body = None
            d = {"url": url, "status": r.status_code, "body": body, "text_head": None if body is not None else r.text[:300],
                 "fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            d["from_cache"] = False
            return d
        except requests.RequestException as e:
            last_err = type(e).__name__ + ": " + str(e)[:150]
            _last[0] = time.time()
            time.sleep(2 ** (attempt + 1))
    return {"url": url, "status": None, "body": None, "error": last_err, "from_cache": False}


def _curie(tag):
    return tag.rsplit("/", 1)[-1].replace("_", ":", 1)


def annotations(resp, attribute):
    """-> [(curie, confidence, source)] urut respons, hanya ID ontologi target (VBO untuk breed, UBERON untuk tissue)."""
    out = []
    body = resp.get("body")
    if not isinstance(body, list):
        return out
    pref = "VBO:" if attribute == "breed" else "UBERON:"
    for a in body:
        conf = a.get("confidence", "LOW")
        src = ((a.get("derivedFrom") or {}).get("provenance") or {}).get("source", {}).get("name") or \
              (a.get("provenance") or {}).get("source", {}).get("name")
        for tag in a.get("semanticTags") or []:
            c = _curie(tag)
            if c.startswith(pref):
                out.append((c, conf, src))
    return out


def predict(resp, attribute, min_conf, cand_ids=None, exclude_sources=()):
    """Anotasi ID target pertama dengan keyakinan >= min_conf (dan di himpunan kandidat bila diberikan). -> (id|None, conf, source)"""
    for c, conf, src in annotations(resp, attribute):
        if RANK.get(conf, 0) >= RANK[min_conf] and (cand_ids is None or c in cand_ids) and src not in exclude_sources:
            return c, conf, src
    return None, None, None
