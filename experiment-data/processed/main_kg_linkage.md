# Langkah 5: KG LadybugDB, audit Cypher, dan linkage RQ3 (`exp:main-kg-linkage`)

Dibangkitkan oleh `experiment-data/src/main/run_main_kg_linkage.py`. Cascade BEKU (T=98, M=0, k=5, P1, qwen3-32b DeepInfra fp8), tanpa penyetelan.

## 1. Harmonisasi

- Nilai unik pool ENA non-FAANG: 14,149 (breed 6,766; tissue 7,383); nilai unik breed QTL: 276 (133 juga ada di pool); gabungan: 14,292.
- Sampel pool: 243,137 (non-FAANG 499,714); QTL: 265,967.
- Tahap: Exact 1,915, Fuzzy 29, ke LLM 12,318, tanpa kandidat 30. Per atribut/tahap: {'breed|exact': 631, 'breed|fuzzy': 24, 'breed|llm': 2161, 'breed|llm_none': 4070, 'breed|tanpa_kandidat': 23, 'tissue|exact': 1284, 'tissue|fuzzy': 5, 'tissue|llm': 4245, 'tissue|llm_none': 1842, 'tissue|tanpa_kandidat': 7}.
- Panggilan LLM: 12,318; token 2,376,532/148,125; biaya USD 0.234642; latensi p50/p95 1.76/2.8031499999999996 s; retry 90; provider {'DeepInfra': 12318}.

## 2. Materialisasi KG (LadybugDB 0.23.1)

| Tabel | Baris sumber | Baris dimuat | Cocok |
|---|---|---|---|
| Sample | 243,137 | 243,137 | True |
| Species | 6 | 6 | True |
| StandardBreed | 2,537 | 2,537 | True |
| Tissue | 14,987 | 14,987 | True |
| Trait | 873 | 873 | True |
| QTL | 265,967 | 265,967 | True |
| HAS_BREED | 80,095 | 80,095 | True |
| HAS_TISSUE | 211,980 | 211,980 | True |
| OF_SPECIES | 243,137 | 243,137 | True |
| BREED_OF | 2,537 | 2,537 | True |
| IN_SPECIES | 265,967 | 265,967 | True |
| REPORTED_IN_BREED | 422,934 | 422,934 | True |
| ASSOCIATED_WITH | 336,007 | 336,007 | True |

Waktu muat 7.4 s; puncak RSS fase kg 4215.1 MiB.

## 3. Audit Cypher

**Kelengkapan**

| Kueri | Cypher | Python | Cocok |
|---|---|---|---|
| Q1_sampel_tanpa_HAS_BREED | 163,059 | 163,059 | True |
| Q1b_sampel_tanpa_HAS_TISSUE | 31,157 | 31,157 | True |
| sampel_tanpa_keduanya | 18,525 | 18,525 | True |

Rincian: `{'n_sampel': 243137, 'dengan_HAS_BREED': 80078, 'dengan_HAS_TISSUE': 211980, 'breed_mentah_valid': 139455, 'breed_mentah_valid_tanpa_HAS_BREED': 59377, 'tissue_mentah_valid': 237257, 'tissue_mentah_valid_tanpa_HAS_TISSUE': 25277, 'tanpa_breed_mentah_valid': 103682, 'tanpa_tissue_mentah_valid': 5880, 'pct_HAS_BREED_dari_breed_valid': 57.42210748987129, 'pct_HAS_TISSUE_dari_tissue_valid': 89.34615206295283}`

Per spesies (python): {'sapi': {'n': 41116, 'breed_valid': 25961, 'HAS_BREED': 17475, 'tissue_valid': 38583, 'HAS_TISSUE': 28083}, 'babi': {'n': 72486, 'breed_valid': 33303, 'HAS_BREED': 20559, 'tissue_valid': 71552, 'HAS_TISSUE': 66163}, 'ayam': {'n': 69717, 'breed_valid': 46494, 'HAS_BREED': 20882, 'tissue_valid': 68364, 'HAS_TISSUE': 64842}, 'domba': {'n': 37668, 'breed_valid': 19526, 'HAS_BREED': 12762, 'tissue_valid': 37184, 'HAS_TISSUE': 34922}, 'kambing': {'n': 15690, 'breed_valid': 9934, 'HAS_BREED': 4783, 'tissue_valid': 15626, 'HAS_TISSUE': 13135}, 'kuda': {'n': 6460, 'breed_valid': 4237, 'HAS_BREED': 3617, 'tissue_valid': 5948, 'HAS_TISSUE': 4835}}

**Simpul yatim**

| Label / info | Hasil |
|---|---|
| Sample | 0 |
| StandardBreed | 0 |
| Tissue | 14293 |
| Species | 0 |
| QTL | 0 |
| Trait | 0 |
| info_StandardBreed_tanpa_HAS_BREED_dan_REPORTED_IN_BREED | 1812 |
| info_StandardBreed_tanpa_HAS_BREED | 1900 |
| info_Tissue_tanpa_HAS_TISSUE | 14293 |
| info_QTL_tanpa_REPORTED_IN_BREED | 31074 |
| info_Trait_tanpa_ASSOCIATED_WITH | 0 |
| python_StandardBreed_tanpa_HAS_BREED_dan_REPORTED_IN_BREED | 1812 |
| python_Tissue_tanpa_HAS_TISSUE | 14293 |
| python_QTL_tanpa_REPORTED_IN_BREED | 31074 |

**Konsistensi spesies**

| Kueri | Hasil |
|---|---|
| Q3_verbatim_03 | 0 |
| Q3_koreksi_tanpa_BREED_OF_ke_spesies_sampel | 0 |
| QTL_REPORTED_IN_BREED_tanpa_BREED_OF_ke_spesies_QTL | 0 |
| python_sampel_inkonsisten | 0 |
| python_VBO_id_pada_lebih_dari_satu_spesies | 0 |
| python_sampel_dengan_breed_multi_spesies_id | 0 |

**Linkage Cypher (dekomposisi 2 tahap, skala penuh) vs Python**

| Jalur/skema | Cypher 2 tahap | Python | Cocok | EXISTS subsampel | 2 tahap subsampel | Setara |
|---|---|---|---|---|---|---|
| ras|total | 49501 | 49501 | True | 411 | 411 | True |
| ras|VT | 49107 | 49107 | True | 407 | 407 | True |
| ras|LPT | 39860 | 39860 | True | 334 | 334 | True |
| ras|AQTL | 42629 | 42629 | True | 348 | 348 | True |
| spesies|total | 243137 | 243137 | True | galat | 2000 | None |
| spesies|VT | 243137 | 243137 | True | galat | 2000 | None |
| spesies|LPT | 243137 | 243137 | True | 2000 | 2000 | True |
| spesies|AQTL | 243137 | 243137 | True | 2000 | 2000 | True |

Deviasi dari 03: EXISTS naif melebihi buffer pool 3 GiB pada skala penuh; verifikasi skala penuh memakai dekomposisi 2 tahap yang setara logis, kesetaraan diuji pada subsampel 2.000 sampel (seed 2026).


Q4 verbatim 03: hasil 411 (python 411), 8.36 s, galat None.

## 4. Linkage RQ3 (jalur ras, utama; denominator = semua sampel pool dengan spesies terpetakan)

| Kelompok | N | Tertaut mentah (L_raw) | Tertaut harmonisasi (L_harm) | Gain pp | Gain abs | CI95 gain pp | Diskordan mentah/harm | McNemar p | Kriteria H3 |
|---|---|---|---|---|---|---|---|---|---|
| ras total | 243,137 | 25,501 (10.49%) | 49,501 (20.36%) | +9.87 | +24,000 | [+9.75, +9.99] | 0/24,000 | 0 (chi2) | tidak |
| ras VT | 243,137 | 25,463 (10.47%) | 49,107 (20.20%) | +9.72 | +23,644 | [+9.61, +9.84] | 0/23,644 | 0 (chi2) | tidak |
| ras LPT | 243,137 | 23,392 (9.62%) | 39,860 (16.39%) | +6.77 | +16,468 | [+6.67, +6.87] | 0/16,468 | 0 (chi2) | tidak |
| ras AQTL | 243,137 | 22,768 (9.36%) | 42,629 (17.53%) | +8.17 | +19,861 | [+8.06, +8.28] | 0/19,861 | 0 (chi2) | tidak |

Per spesies (jalur ras):

| Kelompok | N | Tertaut mentah (L_raw) | Tertaut harmonisasi (L_harm) | Gain pp | Gain abs | CI95 gain pp | Diskordan mentah/harm | McNemar p | Kriteria H3 |
|---|---|---|---|---|---|---|---|---|---|
| sapi total | 41,116 | 8,759 (21.30%) | 13,079 (31.81%) | +10.51 | +4,320 | [+10.21, +10.81] | 0/4,320 | 0 (chi2) | YA |
| sapi VT | 41,116 | 8,759 (21.30%) | 13,055 (31.75%) | +10.45 | +4,296 | [+10.15, +10.75] | 0/4,296 | 0 (chi2) | YA |
| sapi LPT | 41,116 | 8,601 (20.92%) | 12,605 (30.66%) | +9.74 | +4,004 | [+9.45, +10.03] | 0/4,004 | 0 (chi2) | tidak |
| sapi AQTL | 41,116 | 8,597 (20.91%) | 12,749 (31.01%) | +10.10 | +4,152 | [+9.80, +10.40] | 0/4,152 | 0 (chi2) | YA |
| babi total | 72,486 | 9,786 (13.50%) | 15,954 (22.01%) | +8.51 | +6,168 | [+8.31, +8.71] | 0/6,168 | 0 (chi2) | tidak |
| babi VT | 72,486 | 9,786 (13.50%) | 15,954 (22.01%) | +8.51 | +6,168 | [+8.31, +8.71] | 0/6,168 | 0 (chi2) | tidak |
| babi LPT | 72,486 | 9,539 (13.16%) | 14,729 (20.32%) | +7.16 | +5,190 | [+6.98, +7.34] | 0/5,190 | 0 (chi2) | tidak |
| babi AQTL | 72,486 | 8,117 (11.20%) | 13,221 (18.24%) | +7.04 | +5,104 | [+6.86, +7.23] | 0/5,104 | 0 (chi2) | tidak |
| ayam total | 69,717 | 3,934 (5.64%) | 6,146 (8.82%) | +3.17 | +2,212 | [+3.04, +3.30] | 0/2,212 | 0 (chi2) | tidak |
| ayam VT | 69,717 | 3,918 (5.62%) | 5,886 (8.44%) | +2.82 | +1,968 | [+2.70, +2.94] | 0/1,968 | 0 (chi2) | tidak |
| ayam LPT | 69,717 | 3,825 (5.49%) | 4,672 (6.70%) | +1.21 | +847 | [+1.14, +1.30] | 0/847 | 8.88e-186 (chi2) | tidak |
| ayam AQTL | 69,717 | 3,815 (5.47%) | 4,731 (6.79%) | +1.31 | +916 | [+1.23, +1.40] | 0/916 | 8.88e-201 (chi2) | tidak |
| domba total | 37,668 | 938 (2.49%) | 9,353 (24.83%) | +22.34 | +8,415 | [+21.93, +22.75] | 0/8,415 | 0 (chi2) | YA |
| domba VT | 37,668 | 924 (2.45%) | 9,320 (24.74%) | +22.29 | +8,396 | [+21.88, +22.71] | 0/8,396 | 0 (chi2) | YA |
| domba LPT | 37,668 | 603 (1.60%) | 6,339 (16.83%) | +15.23 | +5,736 | [+14.87, +15.58] | 0/5,736 | 0 (chi2) | YA |
| domba AQTL | 37,668 | 618 (1.64%) | 8,772 (23.29%) | +21.65 | +8,154 | [+21.24, +22.07] | 0/8,154 | 0 (chi2) | YA |
| kambing total | 15,690 | 824 (5.25%) | 2,710 (17.27%) | +12.02 | +1,886 | [+11.52, +12.54] | 0/1,886 | 0 (chi2) | YA |
| kambing VT | 15,690 | 824 (5.25%) | 2,710 (17.27%) | +12.02 | +1,886 | [+11.52, +12.53] | 0/1,886 | 0 (chi2) | YA |
| kambing LPT | 15,690 | 824 (5.25%) | 1,503 (9.58%) | +4.33 | +679 | [+4.02, +4.65] | 0/679 | 3e-149 (chi2) | tidak |
| kambing AQTL | 15,690 | 400 (2.55%) | 1,084 (6.91%) | +4.36 | +684 | [+4.04, +4.68] | 0/684 | 2.45e-150 (chi2) | tidak |
| kuda total | 6,460 | 1,260 (19.50%) | 2,259 (34.97%) | +15.46 | +999 | [+14.60, +16.35] | 0/999 | 8.06e-219 (chi2) | YA |
| kuda VT | 6,460 | 1,252 (19.38%) | 2,182 (33.78%) | +14.40 | +930 | [+13.56, +15.28] | 0/930 | 8.03e-204 (chi2) | YA |
| kuda LPT | 6,460 | 0 (0.00%) | 12 (0.19%) | +0.19 | +12 | [+0.09, +0.29] | 0/12 | 0.000488 (eksak) | tidak |
| kuda AQTL | 6,460 | 1,221 (18.90%) | 2,072 (32.07%) | +13.17 | +851 | [+12.35, +14.01] | 0/851 | 1.2e-186 (chi2) | YA |

Sensitivitas: hanya sampel dengan breed valid (denominator lebih kecil):

| Kelompok | N | Tertaut mentah (L_raw) | Tertaut harmonisasi (L_harm) | Gain pp | Gain abs | CI95 gain pp | Diskordan mentah/harm | McNemar p | Kriteria H3 |
|---|---|---|---|---|---|---|---|---|---|
| breed-valid total | 139,455 | 25,501 (18.29%) | 49,501 (35.50%) | +17.21 | +24,000 | [+17.02, +17.40] | 0/24,000 | 0 (chi2) | YA |
| breed-valid VT | 139,455 | 25,463 (18.26%) | 49,107 (35.21%) | +16.95 | +23,644 | [+16.76, +17.15] | 0/23,644 | 0 (chi2) | YA |
| breed-valid LPT | 139,455 | 23,392 (16.77%) | 39,860 (28.58%) | +11.81 | +16,468 | [+11.64, +11.98] | 0/16,468 | 0 (chi2) | YA |
| breed-valid AQTL | 139,455 | 22,768 (16.33%) | 42,629 (30.57%) | +14.24 | +19,861 | [+14.06, +14.42] | 0/19,861 | 0 (chi2) | YA |

Sensitivitas: L_raw memakai seluruh field breed QTL (tanpa dipecah):

| Kelompok | N | Tertaut mentah (L_raw) | Tertaut harmonisasi (L_harm) | Gain pp | Gain abs | CI95 gain pp | Diskordan mentah/harm | McNemar p | Kriteria H3 |
|---|---|---|---|---|---|---|---|---|---|
| raw-whole total | 243,137 | 24,311 (10.00%) | 49,501 (20.36%) | +10.36 | +25,190 | [+10.24, +10.48] | 0/25,190 | 0 (chi2) | YA |
| raw-whole VT | 243,137 | 24,220 (9.96%) | 49,107 (20.20%) | +10.24 | +24,887 | [+10.12, +10.35] | 0/24,887 | 0 (chi2) | YA |
| raw-whole LPT | 243,137 | 21,663 (8.91%) | 39,860 (16.39%) | +7.48 | +18,197 | [+7.38, +7.59] | 0/18,197 | 0 (chi2) | tidak |
| raw-whole AQTL | 243,137 | 21,958 (9.03%) | 42,629 (17.53%) | +8.50 | +20,671 | [+8.39, +8.61] | 0/20,671 | 0 (chi2) | tidak |

## 5. Jalur spesies (sekunder, tanpa keputusan H3)

| Kelompok | N | Tertaut mentah (L_raw) | Tertaut harmonisasi (L_harm) | Gain pp | Gain abs | CI95 gain pp | Diskordan mentah/harm | McNemar p | Kriteria H3 |
|---|---|---|---|---|---|---|---|---|---|
| spesies total | 243,137 | 234,061 (96.27%) | 243,137 (100.00%) | +3.73 | +9,076 | [+3.66, +3.81] | 0/9,076 | 0 (chi2) | tidak |
| spesies VT | 243,137 | 234,061 (96.27%) | 243,137 (100.00%) | +3.73 | +9,076 | [+3.66, +3.81] | 0/9,076 | 0 (chi2) | tidak |
| spesies LPT | 243,137 | 234,061 (96.27%) | 243,137 (100.00%) | +3.73 | +9,076 | [+3.66, +3.81] | 0/9,076 | 0 (chi2) | tidak |
| spesies AQTL | 243,137 | 234,061 (96.27%) | 243,137 (100.00%) | +3.73 | +9,076 | [+3.66, +3.81] | 0/9,076 | 0 (chi2) | tidak |
| spesies sapi total | 41,116 | 41,116 (100.00%) | 41,116 (100.00%) | +0.00 | +0 | [+0.00, +0.00] | 0/0 | 1 (eksak) | tidak |
| spesies babi total | 72,486 | 66,456 (91.68%) | 72,486 (100.00%) | +8.32 | +6,030 | [+8.12, +8.52] | 0/6,030 | 0 (chi2) | tidak |
| spesies ayam total | 69,717 | 66,745 (95.74%) | 69,717 (100.00%) | +4.26 | +2,972 | [+4.11, +4.41] | 0/2,972 | 0 (chi2) | tidak |
| spesies domba total | 37,668 | 37,594 (99.80%) | 37,668 (100.00%) | +0.20 | +74 | [+0.15, +0.24] | 0/74 | 2.14e-17 (chi2) | tidak |
| spesies kambing total | 15,690 | 15,690 (100.00%) | 15,690 (100.00%) | +0.00 | +0 | [+0.00, +0.00] | 0/0 | 1 (eksak) | tidak |
| spesies kuda total | 6,460 | 6,460 (100.00%) | 6,460 (100.00%) | +0.00 | +0 | [+0.00, +0.00] | 0/0 | 1 (eksak) | tidak |

## 6. Keputusan H3

- Jalur ras total: gain +9.87 pp, CI95 [+9.75, +9.99], McNemar p=0 (chi2); kriteria {'mcnemar_p_lt_0.05': True, 'gain_ge_10pp': False, 'ci_lower_gt_0': True}.
- **H3 TIDAK TERPENUHI**.

## 7. Diagnostik

```json
{
 "pool_n": 243137,
 "sampel_breed_valid": 139455,
 "sampel_HAS_BREED": 80078,
 "sampel_raw_cocok_QTL_breed": 25501,
 "QTL_dengan_breed_terpetakan": 234893,
 "QTL_total": 265967,
 "QTL_dengan_breed_tidak_kosong": 234904,
 "distribusi_skema_QTL": {
  "VT": 212030,
  "LPT": 98440,
  "AQTL": 25537
 },
 "edge_HAS_BREED": 80095,
 "edge_HAS_TISSUE": 211980,
 "edge_REPORTED_IN_BREED": 422934,
 "edge_ASSOCIATED_WITH": 336007,
 "node_Trait_per_skema": {
  "VT": 361,
  "LPT": 219,
  "AQTL": 293
 },
 "sampel_tertaut_hanya_harmonisasi_per_tahap_breed_penghubung": {
  "exact": 10298,
  "llm": 13246,
  "fuzzy": 456
 }
}
```
