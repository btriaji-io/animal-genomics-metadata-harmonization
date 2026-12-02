"""Tahap LLM-residual (03 Bagian 2 butir 3): prompt P1/P2, skema keluaran, panggilan OpenRouter.
Model dan provider mengikuti 03 Bagian 14 butir 9 (DeepInfra fp8 dipin, tanpa fallback, reasoning off, temperature 0).
Kunci API dibaca dari .env di root proyek; tidak pernah dicetak atau ditulis."""
import json
import os
import random
import time
from pathlib import Path

MODEL_UTAMA = "qwen/qwen3-32b"
PROVIDER_PIN = {"order": ["DeepInfra"], "allow_fallbacks": False, "quantizations": ["fp8"]}
OR_URL = "https://openrouter.ai/api/v1/chat/completions"
SEED = 42
SPECIES_EN = {"sapi": "cattle", "babi": "pig", "ayam": "chicken", "domba": "sheep", "kambing": "goat", "kuda": "horse"}
ATTR_EN = {"breed": "livestock breed", "tissue": "tissue / organism part"}

SYSTEM_P1 = ("You map a messy ontology label to ONE term ID from a candidate list. "
             "Answer with the ID of the candidate that denotes the same concept as the label. "
             "If no candidate is the same concept, answer NONE. Reply as JSON: {\"id\": \"<ID or NONE>\"}.")
SYSTEM_P2 = (SYSTEM_P1 + " Match the exact level of granularity: a specific structure (for example a lobe, layer, "
             "or sub-part) must not be mapped to its parent or to a different part, and a crossbreed or line "
             "label must not be mapped to only one of its parent breeds. If the label is more specific or more "
             "general than every candidate, answer NONE.")
SYSTEMS = {"P1": SYSTEM_P1, "P2": SYSTEM_P2}


def load_dotenv(proj):
    p = Path(proj) / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def build_messages(item_id, species, attribute, raw, cands, k, prompt):
    """cands = [(id, label), ...] sudah top-k; urutan diacak deterministik per (item, k)."""
    c = list(cands)
    random.Random(f"{SEED}-{item_id}-{k}").shuffle(c)
    lines = "\n".join(f"- {i}: {lab}" for i, lab in c)
    user = (f"Species: {SPECIES_EN.get(species, species)}\nAttribute: {ATTR_EN[attribute]}\nLabel: {raw}\n"
            f"Candidates:\n{lines}\n- NONE: no candidate matches")
    return [{"role": "system", "content": SYSTEMS[prompt]}, {"role": "user", "content": user}]


def schema_for(ids):
    return {"type": "json_schema", "json_schema": {"name": "pick", "strict": True, "schema": {
        "type": "object", "properties": {"id": {"type": "string", "enum": list(ids) + ["NONE"]}},
        "required": ["id"], "additionalProperties": False}}}


def call_llm(messages, ids, key, model=MODEL_UTAMA):
    """-> (resp|None, latensi_s, retry, error|None). Error 4xx berhenti langsung."""
    import requests
    body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": 100,
            "response_format": schema_for(ids), "provider": PROVIDER_PIN, "usage": {"include": True},
            "reasoning": {"enabled": False}}
    retry, err = 0, None
    while True:
        t0 = time.perf_counter()
        try:
            r = requests.post(OR_URL, json=body, timeout=(30, 120),
                              headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            lat = time.perf_counter() - t0
            if r.status_code == 200 and "error" not in r.json():
                return r.json(), lat, retry, None
            err = f"HTTP {r.status_code}: {r.text[:600]}"
            if r.status_code in (400, 401, 402, 403, 404):
                return None, lat, retry, err
        except Exception as e:
            lat = time.perf_counter() - t0
            err = f"{type(e).__name__}: {str(e)[:300]}"
        retry += 1
        if retry > 3:
            return None, lat, retry - 1, err
        time.sleep(2 * retry)
