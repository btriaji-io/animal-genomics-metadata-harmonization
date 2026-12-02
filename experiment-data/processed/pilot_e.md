# Pilot (e): pemilihan LLM

Status pilot: **LOLOS** (snapshot katalog 2026-12-01, exp:pilot-e-llm)

## Metode

- Katalog: snapshot `/api/v1/models` (gzip) dan `/api/v1/models/<id>/endpoints`; lisensi dari HF API; sha256 di `raw/openrouter/manifest.json`.
- Probe: 12 butir sintetis tulisan tangan (6 ras VBO, 6 jaringan UBERON), tiap butir 4 kandidat + NONE; ID dan label diverifikasi lewat OLS4 (`raw/openrouter/probe_candidates.json`). Tidak memakai data ENA/BioSamples.
- Panggilan: `POST /chat/completions`, temperature 0, max_tokens 100, `response_format` json_schema strict (enum ID kandidat + NONE), provider pin `{"order": ["DeepInfra"], "allow_fallbacks": false, "quantizations": ["fp8"]}`, `usage.include=true`; 3 ulangan x 12 butir x 2 model = 72 panggilan.
- Parameter reasoning yang diterima API: reasoning.enabled=false.
- Gerbang: JSON valid, parsed_id dalam kandidat+NONE, provider respons DeepInfra, reasoning_tokens=0 (semua 36/36), endpoint DeepInfra fp8 ada, lisensi mengizinkan penelitian. Akurasi dan konsistensi hanya informasi.

## Katalog

| Model | HF id | canonical_slug | konteks | harga prompt/completion per 1M (USD) | structured_outputs | response_format | reasoning | lisensi |
|---|---|---|---|---|---|---|---|---|
| qwen/qwen3-32b | Qwen/Qwen3-32B | qwen/qwen3-32b-04-28 | 131072 | 0.08 / 0.28 | True | True | True | apache-2.0 |
| qwen/qwen3-14b | Qwen/Qwen3-14B | qwen/qwen3-14b-04-28 | 40960 | 0.12 / 0.24 | True | True | True | apache-2.0 |

Endpoint DeepInfra fp8 (harga bervariasi menurut service tier; pin tidak memilih tier):

| Model | tag | tier | uptime 1d % | uptime 30m % | prompt/completion per 1M | structured_outputs | response_format |
|---|---|---|---|---|---|---|---|
| qwen/qwen3-32b | deepinfra/fp8 | None | 99.22644163150493 | 100 | 0.08 / 0.28 | True | True |
| qwen/qwen3-32b | deepinfra/fp8/flex | flex | 90.9090909090909 | None | 0.064 / 0.224 | True | True |
| qwen/qwen3-32b | deepinfra/fp8/priority | priority | 100 | 100 | 0.12 / 0.42 | True | True |
| qwen/qwen3-14b | deepinfra/fp8 | None | 94.66221851542952 | 100 | 0.12 / 0.24 | True | True |
| qwen/qwen3-14b | deepinfra/fp8/flex | flex | None | None | 0.096 / 0.192 | True | True |
| qwen/qwen3-14b | deepinfra/fp8/priority | priority | 97.95134443021767 | 100 | 0.18 / 0.36 | True | True |

## Smoke test

| Model | n | JSON valid | id dalam kandidat | provider DeepInfra | reasoning_tokens=0 | latensi median/p95/maks (s) | biaya USD | retry | akurasi probe (info) | konsisten (info) |
|---|---|---|---|---|---|---|---|---|---|---|
| qwen/qwen3-32b | 36 | 36/36 | 36/36 | 36/36 | 36/36 | 1.426 / 2.504 / 2.812 | 0.00061128 | 0 | 36/36 | 12/12 |
| qwen/qwen3-14b | 36 | 36/36 | 36/36 | 36/36 | 36/36 | 1.218 / 9.241 / 11.178 | 0.00081966 | 0 | 33/36 | 12/12 |

## Status kriteria

| Model | kriteria | nilai | status |
|---|---|---|---|
| qwen/qwen3-32b | json_valid_semua | 36/36 | LOLOS |
| qwen/qwen3-32b | parsed_id_dalam_kandidat_atau_NONE | 36/36 | LOLOS |
| qwen/qwen3-32b | provider_respons_DeepInfra | 36/36 | LOLOS |
| qwen/qwen3-32b | reasoning_tokens_nol | 36/36 | LOLOS |
| qwen/qwen3-32b | endpoint_DeepInfra_fp8_ada | True | LOLOS |
| qwen/qwen3-32b | lisensi_izinkan_penelitian | apache-2.0 | LOLOS |
| qwen/qwen3-14b | json_valid_semua | 36/36 | LOLOS |
| qwen/qwen3-14b | parsed_id_dalam_kandidat_atau_NONE | 36/36 | LOLOS |
| qwen/qwen3-14b | provider_respons_DeepInfra | 36/36 | LOLOS |
| qwen/qwen3-14b | reasoning_tokens_nol | 36/36 | LOLOS |
| qwen/qwen3-14b | endpoint_DeepInfra_fp8_ada | True | LOLOS |
| qwen/qwen3-14b | lisensi_izinkan_penelitian | apache-2.0 | LOLOS |

Kesalahan probe (informasi):

- qwen/qwen3-32b: tidak ada
- qwen/qwen3-14b: jar5#1 gold=UBERON:0002106 pred=NONE, jar5#2 gold=UBERON:0002106 pred=NONE, jar5#3 gold=UBERON:0002106 pred=NONE

## Slot terisi (03 8.3(e))

- MODEL_UTAMA: `qwen/qwen3-32b`
- MODEL_KECIL: `qwen/qwen3-14b`
- PROVIDER: DeepInfra (fp8, pin tanpa fallback)
- VERSI MODEL_UTAMA: qwen/qwen3-32b-04-28 | Qwen/Qwen3-32B | snapshot 2026-12-01
- VERSI MODEL_KECIL: qwen/qwen3-14b-04-28 | Qwen/Qwen3-14B | snapshot 2026-12-01

Biaya total: $0.00143094
