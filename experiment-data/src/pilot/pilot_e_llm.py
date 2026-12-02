"""Pilot (e): pemilihan LLM (MODEL_UTAMA, MODEL_KECIL) via OpenRouter + provider DeepInfra fp8.
Tahap: (1) katalog OpenRouter + lisensi HF, (2) probe kandidat sintetis diverifikasi OLS4,
(3) smoke test 12 butir x 3 ulangan x 2 model, (4) laporan pilot_e.json/md + versions_pilot_e.yaml.
Perlu jaringan + OPENROUTER_API_KEY (.env di root proyek; nilainya tidak pernah dicetak/ditulis).
`--offline` membangun ulang laporan hanya dari raw/ dan processed/pilot_e_calls.jsonl.
Keluaran: raw/openrouter/*, processed/pilot_e_calls.jsonl, processed/pilot_e.{json,md}, config/versions_pilot_e.yaml"""
import argparse, datetime, gzip, hashlib, json, os, platform, random, statistics, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # experiment-data
PROJ = ROOT.parent
RAW = ROOT / "raw" / "openrouter"
PROC = ROOT / "processed"
CONF = ROOT / "config"
CALLS = PROC / "pilot_e_calls.jsonl"
MANIFEST = RAW / "manifest.json"
PROBES_JSON = RAW / "probe_candidates.json"
SEED = 42
REPEATS = 3
MODELS = {"MODEL_UTAMA": "qwen/qwen3-32b", "MODEL_KECIL": "qwen/qwen3-14b"}
HF = {"qwen/qwen3-32b": "Qwen/Qwen3-32B", "qwen/qwen3-14b": "Qwen/Qwen3-14B"}
PROVIDER_PIN = {"order": ["DeepInfra"], "allow_fallbacks": False, "quantizations": ["fp8"]}
OR = "https://openrouter.ai/api/v1"
OLS = "https://www.ebi.ac.uk/ols4/api/search"
MAX_COST_STOP = 0.50

# Probe SINTETIS tulisan tangan: (item_id, ontologi, label_ber-typo, id_benar, [(id, label), ...])
# id_benar None -> jawaban benar NONE. Label kandidat diverifikasi ke OLS4.
PROBES = [
    ("ras1", "vbo", "lrg white pig", "VBO:0001163", [("VBO:0001163", "Large White (Pig)"), ("VBO:0001189", "Pietrain (Pig)"), ("VBO:0001114", "Berkshire (Pig)"), ("VBO:0001130", "Estonian Large White (Pig)")]),
    ("ras2", "vbo", "Rhode Isl. Red", "VBO:0000599", [("VBO:0000599", "Rhode Island Red (Chicken)"), ("VBO:0000600", "Rhode Island Red Bantam (Chicken)"), ("VBO:0000576", "New Hampshire (Chicken)"), ("VBO:0000536", "Hampshire (Chicken)")]),
    ("ras3", "vbo", "Holstien cattle", "VBO:0000237", [("VBO:0000237", "Holstein (black and white) (Cattle)"), ("VBO:0000250", "Jersey (Cattle)"), ("VBO:0000104", "Angus (Cattle)"), ("VBO:0000159", "Brahman (Cattle)")]),
    ("ras4", "vbo", "texal sheep", "VBO:0001641", [("VBO:0001641", "Texel (Sheep)"), ("VBO:0001508", "Merino (Sheep)"), ("VBO:0001431", "Hampshire Down (Sheep)"), ("VBO:0001343", "Blue Texel (Sheep)")]),
    ("ras5", "vbo", "Sanen goat", "VBO:0000827", [("VBO:0000827", "Saanen (Goat)"), ("VBO:0018232", "Miniature Saanen (Goat)"), ("VBO:0000250", "Jersey (Cattle)"), ("VBO:0001508", "Merino (Sheep)")]),
    ("ras6", "vbo", "Pietrian", "VBO:0001189", [("VBO:0001189", "Pietrain (Pig)"), ("VBO:0001163", "Large White (Pig)"), ("VBO:0001114", "Berkshire (Pig)"), ("VBO:0001133", "Finnish Landrace (Pig)")]),
    ("jar1", "uberon", "liver tissue", "UBERON:0002107", [("UBERON:0002107", "liver"), ("UBERON:0001117", "caudate lobe of liver"), ("UBERON:0001281", "hepatic sinusoid"), ("UBERON:0003894", "liver primordium")]),
    ("jar2", "uberon", "skeletal musle", "UBERON:0001134", [("UBERON:0001134", "skeletal muscle tissue"), ("UBERON:0001133", "cardiac muscle tissue"), ("UBERON:0004857", "skeletal muscle connective tissue"), ("UBERON:0004239", "small intestine smooth muscle")]),
    ("jar3", "uberon", "hart", "UBERON:0000948", [("UBERON:0000948", "heart"), ("UBERON:0001133", "cardiac muscle tissue"), ("UBERON:0004784", "heart ventricle wall"), ("UBERON:0001081", "endocardium of ventricle")]),
    ("jar4", "uberon", "kidnee", "UBERON:0002113", [("UBERON:0002113", "kidney"), ("UBERON:0004819", "kidney epithelium"), ("UBERON:0004788", "kidney pelvis urothelium"), ("UBERON:0005215", "kidney interstitium")]),
    ("jar5", "uberon", "spleen tisue", "UBERON:0002106", [("UBERON:0002106", "spleen"), ("UBERON:0004641", "spleen capsule"), ("UBERON:0001249", "spleen lymphoid follicle"), ("UBERON:0002107", "liver")]),
    ("jar6", "uberon", "pancrease", None, [("UBERON:0002107", "liver"), ("UBERON:0002106", "spleen"), ("UBERON:0002113", "kidney"), ("UBERON:0002108", "small intestine")]),
]
SYSTEM = ("You map a messy ontology label to ONE term ID from a candidate list. "
          "Answer with the ID of the candidate that denotes the same concept as the label. "
          "If no candidate is the same concept, answer NONE. Reply as JSON: {\"id\": \"<ID or NONE>\"}.")


# ---------- util ----------
def sha(b): return hashlib.sha256(b).hexdigest()

def load_dotenv():
    p = PROJ / ".env"
    if not p.exists(): return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line: continue
        k, v = line.split("=", 1)
        k = k.strip(); v = v.strip().strip('"').strip("'")
        if k and k not in os.environ: os.environ[k] = v

def get(url, **kw):
    import requests
    for i in range(4):
        try:
            r = requests.get(url, timeout=(30, 120), **kw); r.raise_for_status(); return r
        except Exception as e:
            print("retry", i, type(e).__name__, str(e)[:150], file=sys.stderr); time.sleep(3 * (i + 1))
    raise SystemExit("gagal: " + url)

def load_manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}

def save_raw(name, content, url, manifest, gz=False):
    RAW.mkdir(parents=True, exist_ok=True)
    fn = name + (".gz" if gz else "")
    if gz:
        with open(RAW / fn, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=6) as g:
            g.write(content)
    else:
        (RAW / fn).write_bytes(content)
    manifest[name] = {"file": fn, "url": url, "tanggal": datetime.date.today().isoformat(),
                      "sha256_isi": sha(content), "ukuran_byte_isi": len(content)}

def read_raw(name, manifest):
    fn = manifest[name]["file"]
    b = (RAW / fn).read_bytes()
    return json.loads((gzip.decompress(b) if fn.endswith(".gz") else b).decode("utf-8"))


# ---------- tahap 1+2: unduh katalog, lisensi, kandidat probe ----------
def fetch_catalog(manifest):
    u = f"{OR}/models"
    save_raw("models_list", get(u).content, u, manifest, gz=True)
    for mid in MODELS.values():
        u = f"{OR}/models/{mid}/endpoints"
        save_raw("endpoints_" + mid.replace("/", "__"), get(u).content, u, manifest)
        u = f"https://huggingface.co/api/models/{HF[mid]}"
        save_raw("hf_" + HF[mid].replace("/", "__"), get(u).content, u, manifest)

def verify_probes(manifest):
    out = {"tanggal": datetime.date.today().isoformat(), "sumber": OLS, "butir": []}
    cache = {}
    for iid, onto, label, gold, cands in PROBES:
        rec = {"item_id": iid, "ontologi": onto, "label": label, "gold_id": gold or "NONE", "kandidat": []}
        for cid, clabel in cands:
            key = (onto, clabel)
            if key not in cache:
                r = get(OLS, params={"q": clabel, "ontology": onto, "exact": "true", "rows": 10,
                                     "fieldList": "label,obo_id,ontology_name"}).json()
                cache[key] = [(d["obo_id"], d["label"]) for d in r["response"]["docs"]]
            ok = (cid, clabel) in cache[key]
            if not ok:
                # kandidat lintas ontologi (mis. kandidat uberon dipakai di butir uberon saja); coba ontologi asal ID
                alt = cid.split(":")[0].lower()
                r = get(OLS, params={"q": clabel, "ontology": alt, "exact": "true", "rows": 10,
                                     "fieldList": "label,obo_id,ontology_name"}).json()
                ok = (cid, clabel) in [(d["obo_id"], d["label"]) for d in r["response"]["docs"]]
                cache[key] = cache[key] + [(cid, clabel)] if ok else cache[key]
            rec["kandidat"].append({"id": cid, "label": clabel, "ols_terverifikasi": ok, "ols_hasil_exact": cache[key]})
        if not all(k["ols_terverifikasi"] for k in rec["kandidat"]):
            raise SystemExit(f"kandidat tidak terverifikasi OLS4 pada {iid}")
        if gold and gold not in [c[0] for c in cands]:
            raise SystemExit(f"gold tak ada di kandidat {iid}")
        out["butir"].append(rec)
    PROBES_JSON.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    return out

def build_messages(item):
    rng = random.Random(f"{SEED}-{item['item_id']}")
    c = list(item["kandidat"]); rng.shuffle(c)   # urutan kandidat tetap (deterministik)
    lines = "\n".join(f"- {k['id']}: {k['label']}" for k in c)
    user = f"Label: {item['label']}\nCandidates:\n{lines}\n- NONE: no candidate matches"
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]

def schema_for(item):
    ids = [k["id"] for k in item["kandidat"]] + ["NONE"]
    return {"type": "json_schema", "json_schema": {"name": "pick", "strict": True, "schema": {
        "type": "object", "properties": {"id": {"type": "string", "enum": ids}},
        "required": ["id"], "additionalProperties": False}}}


# ---------- tahap 3: panggilan ----------
REASONING_VARIANTS = [("reasoning.enabled=false", {"reasoning": {"enabled": False}}),
                      ("reasoning.effort=none", {"reasoning": {"effort": "none"}}),
                      ("/no_think di prompt sistem", {"__nothink__": True})]

def call_llm(model, item, rvariant, key):
    import requests
    msgs = build_messages(item)
    body = {"model": model, "messages": msgs, "temperature": 0, "max_tokens": 100,
            "response_format": schema_for(item), "provider": PROVIDER_PIN, "usage": {"include": True}}
    extra = dict(rvariant[1])
    if extra.pop("__nothink__", False):
        body["messages"] = [{"role": "system", "content": SYSTEM + " /no_think"}, msgs[1]]
    body.update(extra)
    phash = sha(json.dumps(body["messages"], sort_keys=True, ensure_ascii=False).encode())
    retry = 0; err = None
    while True:
        t0 = time.perf_counter()
        try:
            r = requests.post(f"{OR}/chat/completions", json=body, timeout=(30, 120),
                              headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            lat = time.perf_counter() - t0
            if r.status_code == 200 and "error" not in r.json():
                return r.json(), lat, retry, phash, None
            err = f"HTTP {r.status_code}: {r.text[:600]}"
            if r.status_code in (400, 401, 402, 403, 404):
                return None, lat, retry, phash, err
        except Exception as e:
            lat = time.perf_counter() - t0
            err = f"{type(e).__name__}: {str(e)[:300]}"
        retry += 1
        if retry > 3: return None, lat, retry - 1, phash, err
        time.sleep(2 * retry)

def run_calls():
    load_dotenv()
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key: raise SystemExit("OPENROUTER_API_KEY tidak ada di .env/environment")
    probes = json.loads(PROBES_JSON.read_text(encoding="utf-8"))["butir"]
    PROC.mkdir(parents=True, exist_ok=True)
    rvariant = None; total = 0.0
    with open(CALLS, "w", encoding="utf-8") as f:
        for slot, model in MODELS.items():
            for item in probes:
                for rep in range(1, REPEATS + 1):
                    cands = REASONING_VARIANTS if rvariant is None else [rvariant]
                    for rv in cands:
                        resp, lat, retry, phash, err = call_llm(model, item, rv, key)
                        if resp is not None or rvariant is not None: break
                        print(f"varian reasoning ditolak [{rv[0]}]: {err}", file=sys.stderr)
                    if resp is None:
                        raise SystemExit(f"HTTP error berulang model={model} item={item['item_id']} varian={rv[0]}: {err}")
                    rvariant = rv
                    raw = (resp["choices"][0]["message"].get("content") or "")
                    u = resp.get("usage") or {}
                    det = u.get("completion_tokens_details") or {}
                    try: parsed = json.loads(raw).get("id"); jvalid = True
                    except Exception: parsed = None; jvalid = False
                    cost = u.get("cost") or 0.0; total += cost
                    rec = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                           "model": model, "slot": slot, "provider": resp.get("provider"),
                           "quantization": resp.get("quantization") or (resp.get("provider_details") or {}).get("quantization"),
                           "model_resp": resp.get("model"), "prompt_hash": phash, "term": item["label"],
                           "item_id": item["item_id"], "gold_id": item["gold_id"], "repeat": rep,
                           "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                           "reasoning_tokens": det.get("reasoning_tokens"), "latency_s": round(lat, 3),
                           "raw_response": raw, "json_valid": jvalid, "parsed_id": parsed, "retry": retry,
                           "cost_usd": cost, "reasoning_param": rvariant[0],
                           "finish_reason": resp["choices"][0].get("finish_reason")}
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
                    print(model, item["item_id"], rep, parsed, rec["provider"], f"{lat:.2f}s", cost)
                    if total > MAX_COST_STOP: raise SystemExit(f"biaya > ${MAX_COST_STOP}: berhenti")
                    time.sleep(0.3)


# ---------- tahap 4: laporan (offline-murni dari raw + jsonl) ----------
def pct(xs, p):
    xs = sorted(xs); k = (len(xs) - 1) * p; lo = int(k); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)

def per1m(x): return None if x is None else round(float(x) * 1e6, 6)

def build_report():
    man = load_manifest()
    models = read_raw("models_list", man)["data"]
    byid = {m["id"]: m for m in models}
    probes = json.loads(PROBES_JSON.read_text(encoding="utf-8"))
    calls = [json.loads(l) for l in CALLS.read_text(encoding="utf-8").splitlines() if l.strip()]
    ids_ok = {p["item_id"]: {k["id"] for k in p["kandidat"]} | {"NONE"} for p in probes["butir"]}
    katalog = {}; hasil = {}; slots = {}
    snap_date = man["models_list"]["tanggal"]
    for slot, mid in MODELS.items():
        m = byid[mid]
        ep = read_raw("endpoints_" + mid.replace("/", "__"), man)["data"]["endpoints"]
        di = [e for e in ep if e["provider_name"] == "DeepInfra" and e.get("quantization") == "fp8"]
        hf = read_raw("hf_" + HF[mid].replace("/", "__"), man)
        lic_card = (hf.get("cardData") or {}).get("license")
        lic_tag = [t for t in hf.get("tags", []) if t.startswith("license:")]
        sp = m.get("supported_parameters", [])
        katalog[mid] = {
            "slot": slot, "hugging_face_id": m.get("hugging_face_id"), "canonical_slug": m.get("canonical_slug"),
            "context_length": m.get("context_length"),
            "harga_usd_per_1M_token": {"prompt": per1m(m["pricing"]["prompt"]), "completion": per1m(m["pricing"]["completion"])},
            "supported_parameters_relevan": {k: (k in sp) for k in ("structured_outputs", "response_format", "reasoning", "include_reasoning")},
            "endpoint_deepinfra_fp8": {"ada": bool(di), "jumlah": len(di), "endpoint": [
                {"tag": e["tag"], "service_tier": e.get("service_tier"), "uptime_1d_pct": e.get("uptime_last_1d"),
                 "uptime_30m_pct": e.get("uptime_last_30m"), "context_length": e.get("context_length"),
                 "harga_usd_per_1M_token": {"prompt": per1m(e["pricing"]["prompt"]), "completion": per1m(e["pricing"]["completion"])},
                 "supports_structured_outputs": "structured_outputs" in e["supported_parameters"],
                 "supports_response_format": "response_format" in e["supported_parameters"],
                 "supports_reasoning": "reasoning" in e["supported_parameters"]} for e in sorted(di, key=lambda e: e["tag"])]},
            "lisensi": {"hf_cardData_license": lic_card, "hf_tags": lic_tag, "hf_license_link": (hf.get("cardData") or {}).get("license_link")},
        }
        cs = [c for c in calls if c["model"] == mid]
        n = len(cs)
        lat = [c["latency_s"] for c in cs]
        rt = [c.get("reasoning_tokens") or 0 for c in cs]
        acc = sum(1 for c in cs if c["parsed_id"] == c["gold_id"])
        cons = 0
        for it in ids_ok:
            ps = {c["parsed_id"] for c in cs if c["item_id"] == it}
            cons += 1 if len(ps) == 1 else 0
        crit = {
            "json_valid_semua": {"nilai": f"{sum(c['json_valid'] for c in cs)}/{n}", "lolos": n == 36 and all(c["json_valid"] for c in cs)},
            "parsed_id_dalam_kandidat_atau_NONE": {"nilai": f"{sum(1 for c in cs if c['parsed_id'] in ids_ok[c['item_id']])}/{n}", "lolos": n == 36 and all(c["parsed_id"] in ids_ok[c["item_id"]] for c in cs)},
            "provider_respons_DeepInfra": {"nilai": f"{sum(1 for c in cs if c['provider'] == 'DeepInfra')}/{n}", "lolos": n == 36 and all(c["provider"] == "DeepInfra" for c in cs)},
            "reasoning_tokens_nol": {"nilai": f"{sum(1 for r in rt if r == 0)}/{n}", "lolos": n == 36 and all(r == 0 for r in rt)},
            "endpoint_DeepInfra_fp8_ada": {"nilai": str(bool(di)), "lolos": bool(di)},
            "lisensi_izinkan_penelitian": {"nilai": str(lic_card), "lolos": lic_card in ("apache-2.0", "mit")},
        }
        hasil[mid] = {
            "slot": slot, "n_panggilan": n, "kriteria": crit,
            "lolos_semua": all(v["lolos"] for v in crit.values()),
            "latensi_s": {"median": round(statistics.median(lat), 3), "p95": round(pct(lat, 0.95), 3), "maks": max(lat)} if lat else None,
            "biaya_total_usd": round(sum(c["cost_usd"] or 0 for c in cs), 8),
            "token": {"prompt": sum(c["prompt_tokens"] or 0 for c in cs), "completion": sum(c["completion_tokens"] or 0 for c in cs)},
            "retry_total": sum(c["retry"] for c in cs),
            "provider_respons": sorted({str(c["provider"]) for c in cs}),
            "quantization_respons": sorted({str(c.get("quantization")) for c in cs}),
            "model_respons": sorted({str(c.get("model_resp")) for c in cs}),
            "reasoning_param_dipakai": sorted({c["reasoning_param"] for c in cs}),
            "akurasi_probe_info": {"benar": acc, "dari": n, "item_konsisten_3_ulangan": f"{cons}/{len(ids_ok)}",
                                    "salah": [{"item": c["item_id"], "rep": c["repeat"], "gold": c["gold_id"], "pred": c["parsed_id"]} for c in cs if c["parsed_id"] != c["gold_id"]]},
        }
        slots[slot] = {"model": mid, "canonical_slug": m.get("canonical_slug"), "hugging_face_id": m.get("hugging_face_id")}
    semua = all(h["lolos_semua"] for h in hasil.values())
    versi = {s: f"{v['canonical_slug']} | {v['hugging_face_id']} | snapshot {snap_date}" for s, v in slots.items()}
    rep = {
        "experiment_id": "exp:pilot-e-llm", "random_seed": SEED, "tanggal_snapshot": snap_date,
        "parameter": {"temperature": 0, "max_tokens": 100, "response_format": "json_schema strict (enum ID kandidat + NONE)",
                      "provider_pin": PROVIDER_PIN, "ulangan": REPEATS, "butir": len(PROBES), "usage_include": True},
        "manifest_raw": man, "katalog": katalog, "hasil": hasil, "status_pilot": "LOLOS" if semua else "GAGAL",
        "slot": {"MODEL_UTAMA": MODELS["MODEL_UTAMA"], "MODEL_KECIL": MODELS["MODEL_KECIL"], "PROVIDER": "DeepInfra (fp8, pin tanpa fallback)", "VERSI": versi},
        "biaya_total_usd": round(sum(h["biaya_total_usd"] for h in hasil.values()), 8),
    }
    return rep

def write_outputs(rep):
    PROC.mkdir(parents=True, exist_ok=True); CONF.mkdir(parents=True, exist_ok=True)
    (PROC / "pilot_e.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    L = ["# Pilot (e): pemilihan LLM", "",
         f"Status pilot: **{rep['status_pilot']}** (snapshot katalog {rep['tanggal_snapshot']}, exp:pilot-e-llm)", "",
         "## Metode", "",
         "- Katalog: snapshot `/api/v1/models` (gzip) dan `/api/v1/models/<id>/endpoints`; lisensi dari HF API; sha256 di `raw/openrouter/manifest.json`.",
         "- Probe: 12 butir sintetis tulisan tangan (6 ras VBO, 6 jaringan UBERON), tiap butir 4 kandidat + NONE; ID dan label diverifikasi lewat OLS4 (`raw/openrouter/probe_candidates.json`). Tidak memakai data ENA/BioSamples.",
         "- Panggilan: `POST /chat/completions`, temperature 0, max_tokens 100, `response_format` json_schema strict (enum ID kandidat + NONE), "
         f"provider pin `{json.dumps(rep['parameter']['provider_pin'])}`, `usage.include=true`; 3 ulangan x 12 butir x 2 model = 72 panggilan.",
         "- Parameter reasoning yang diterima API: " + ", ".join(sorted({v for h in rep['hasil'].values() for v in h['reasoning_param_dipakai']})) + ".",
         "- Gerbang: JSON valid, parsed_id dalam kandidat+NONE, provider respons DeepInfra, reasoning_tokens=0 (semua 36/36), endpoint DeepInfra fp8 ada, lisensi mengizinkan penelitian. Akurasi dan konsistensi hanya informasi.", "",
         "## Katalog", "",
         "| Model | HF id | canonical_slug | konteks | harga prompt/completion per 1M (USD) | structured_outputs | response_format | reasoning | lisensi |", "|---|---|---|---|---|---|---|---|---|"]
    for mid, k in rep["katalog"].items():
        sp = k["supported_parameters_relevan"]
        L.append(f"| {mid} | {k['hugging_face_id']} | {k['canonical_slug']} | {k['context_length']} | {k['harga_usd_per_1M_token']['prompt']} / {k['harga_usd_per_1M_token']['completion']} | {sp['structured_outputs']} | {sp['response_format']} | {sp['reasoning']} | {k['lisensi']['hf_cardData_license']} |")
    L += ["", "Endpoint DeepInfra fp8 (harga bervariasi menurut service tier; pin tidak memilih tier):", "",
          "| Model | tag | tier | uptime 1d % | uptime 30m % | prompt/completion per 1M | structured_outputs | response_format |", "|---|---|---|---|---|---|---|---|"]
    for mid, k in rep["katalog"].items():
        for e in k["endpoint_deepinfra_fp8"]["endpoint"]:
            L.append(f"| {mid} | {e['tag']} | {e['service_tier']} | {e['uptime_1d_pct']} | {e['uptime_30m_pct']} | {e['harga_usd_per_1M_token']['prompt']} / {e['harga_usd_per_1M_token']['completion']} | {e['supports_structured_outputs']} | {e['supports_response_format']} |")
    L += ["", "## Smoke test", "",
          "| Model | n | JSON valid | id dalam kandidat | provider DeepInfra | reasoning_tokens=0 | latensi median/p95/maks (s) | biaya USD | retry | akurasi probe (info) | konsisten (info) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for mid, h in rep["hasil"].items():
        c = h["kriteria"]; la = h["latensi_s"]; a = h["akurasi_probe_info"]
        L.append(f"| {mid} | {h['n_panggilan']} | {c['json_valid_semua']['nilai']} | {c['parsed_id_dalam_kandidat_atau_NONE']['nilai']} | {c['provider_respons_DeepInfra']['nilai']} | {c['reasoning_tokens_nol']['nilai']} | {la['median']} / {la['p95']} / {la['maks']} | {h['biaya_total_usd']} | {h['retry_total']} | {a['benar']}/{a['dari']} | {a['item_konsisten_3_ulangan']} |")
    L += ["", "## Status kriteria", "", "| Model | kriteria | nilai | status |", "|---|---|---|---|"]
    for mid, h in rep["hasil"].items():
        for kn, kv in h["kriteria"].items():
            L.append(f"| {mid} | {kn} | {kv['nilai']} | {'LOLOS' if kv['lolos'] else 'GAGAL'} |")
    L += ["", "Kesalahan probe (informasi):", ""]
    for mid, h in rep["hasil"].items():
        L.append(f"- {mid}: " + (", ".join(f"{s['item']}#{s['rep']} gold={s['gold']} pred={s['pred']}" for s in h["akurasi_probe_info"]["salah"]) or "tidak ada"))
    L += ["", "## Slot terisi (03 8.3(e))", "", f"- MODEL_UTAMA: `{rep['slot']['MODEL_UTAMA']}`", f"- MODEL_KECIL: `{rep['slot']['MODEL_KECIL']}`",
          f"- PROVIDER: {rep['slot']['PROVIDER']}"]
    for s, v in rep["slot"]["VERSI"].items(): L.append(f"- VERSI {s}: {v}")
    L += ["", f"Biaya total: ${rep['biaya_total_usd']}", ""]
    (PROC / "pilot_e.md").write_text("\n".join(L), encoding="utf-8")
    y = ["# Provenans pilot (e) pemilihan LLM", "experiment_id: exp:pilot-e-llm", "script: experiment-data/src/pilot/pilot_e_llm.py",
         f"random_seed: {SEED}", f"tanggal_snapshot: {rep['tanggal_snapshot']}", f"python: \"{platform.python_version()}\"",
         "paket: \"requests (versi tercatat di bawah), stdlib\"", f"requests: \"{_reqver()}\"", f"status_pilot: {rep['status_pilot']}",
         "provider_pin: " + json.dumps(PROVIDER_PIN), "slot:", f"  MODEL_UTAMA: {MODELS['MODEL_UTAMA']}", f"  MODEL_KECIL: {MODELS['MODEL_KECIL']}",
         "  PROVIDER: DeepInfra", "  VERSI:"]
    for s, v in rep["slot"]["VERSI"].items(): y.append(f"    {s}: \"{v}\"")
    y.append("bukti_raw:")
    for n, m in rep["manifest_raw"].items():
        y += [f"  - file: experiment-data/raw/openrouter/{m['file']}", f"    sha256_isi: {m['sha256_isi']}", f"    tanggal: {m['tanggal']}"]
    (CONF / "versions_pilot_e.yaml").write_text("\n".join(y) + "\n", encoding="utf-8")

def _reqver():
    try:
        import requests; return requests.__version__
    except Exception: return "n/a"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--offline", action="store_true", help="bangun ulang laporan dari raw/ + pilot_e_calls.jsonl")
    a = ap.parse_args()
    if not a.offline:
        man = load_manifest(); fetch_catalog(man)
        MANIFEST.write_text(json.dumps(man, indent=1, sort_keys=True), encoding="utf-8")
        verify_probes(man)
        run_calls()
    rep = build_report(); write_outputs(rep)
    print("status:", rep["status_pilot"], "biaya:", rep["biaya_total_usd"])

if __name__ == "__main__":
    main()
