# Pilot (g1): persiapan data (split Silver, sampel Gold, paket anotasi)

Dibangkitkan oleh `experiment-data/src/pilot/pilot_g1_split_gold.py` (`--offline` membaca `raw/` dan cache OLS4). Provenans: `experiment-data/config/versions_pilot_g1.yaml`. Laporan ini hanya memuat ukuran dan statistik pool; tidak ada metrik akurasi, tidak ada LLM, tidak ada penyetelan `T_fuzzy`/`M_margin`, test dan Gold tidak dievaluasi.

Seed: split Silver 42; Gold 7; audit Exact 7 (RNG terpisah). Dev:test = 30:70 pada nilai unik `raw_text`, strata atribut x spesies.

## Ontologi dan kandidat

- VBO `releases/2026-11-17` sha256 `c0fbdec745c7b1c405348e326931a2f6266543866125a5fbd5b6e5af79014d97`; kandidat ras per spesies (turunan kelas ras, tanpa instans per negara): {'sapi': 926, 'babi': 174, 'ayam': 246, 'domba': 579, 'kambing': 207, 'kuda': 405}.
- UBERON `uberon/releases/2026-11-05/uberon-basic.owl` (`http://purl.obolibrary.org/obo/uberon/releases/2026-11-05/uberon-basic.obo`), sha256 `1f119822dc2dfd7acf973fa1534e692d971064caecae6b7701d3221f1810a397`; kandidat jaringan 14987 dari 16143 term UBERON (pembatas cabang sederhana: turunan `anatomical entity`, non-obsolete, minus term present_in_taxon hanya fungi/tumbuhan; tidak ada penyaringan taksonomi vertebrata yang lebih ketat).

## Silver jaringan (FAANG specimen `specimenFromOrganism.organismPart`)

URL `https://api.faang.org/data/specimen/_search/?size=100000&_source=biosampleId,standardMet,organism,specimenFromOrganism.organismPart`, 77573 specimen, sha256 `e9dfd755c683cddc6ca0859b7573d310c0b418387b4496acf7721d2dcb9b4c6a`. Spesies dari `organism.organism.ontologyTerms` (NCBITaxon). Catatan lain: {'total_specimen_api': 77573, 'prefiks_lain:http://purl.obolibrary.org/obo/CL_#': 2060, 'prefiks_lain:http://purl.obolibrary.org/obo/NCIT_C#': 6, 'prefiks_lain:http://www.ebi.ac.uk/efo/EFO_#': 41, 'prefiks_lain:http://purl.obolibrary.org/obo/GO_#': 12, 'prefiks_lain:http://purl.obolibrary.org/obo/FMA_#': 46, 'prefiks_lain:http://purl.obolibrary.org/obo/PO_#': 6, 'spesies_lain_atau_kosong': 3037, 'prefiks_lain:http://purl.obolibrary.org/obo/OMIT_#': 2}.

| Spesies | specimen | organismPart terisi | pasangan unik sebelum buang BTO | pasangan BTO | sesudah (UBERON) | % BTO pasangan | % BTO rekaman berontologi | raw unik UBERON | ID UBERON di luar kandidat |
|---|---|---|---|---|---|---|---|---|---|
| sapi | 22160 | 14372 | 250 | 39 | 211 | 15.6 | 18.24 | 188 | 0 |
| babi | 19758 | 16052 | 184 | 39 | 145 | 21.2 | 11.66 | 143 | 0 |
| ayam | 15394 | 9663 | 108 | 27 | 81 | 25.0 | 6.21 | 81 | 0 |
| domba | 8350 | 6848 | 217 | 2 | 215 | 0.92 | 0.32 | 214 | 0 |
| kambing | 4903 | 3716 | 81 | 33 | 48 | 40.74 | 44.15 | 48 | 0 |
| kuda | 3971 | 2099 | 135 | 4 | 131 | 2.96 | 1.97 | 130 | 0 |
| TOTAL | 74536 | 52750 | 975 | 144 | 831 | | | | |

Kolom rekaman lain (UBERON/BTO saja/prefiks lain/tanpa ontologyTerms) per spesies: lihat `pilot_g1.json` kunci `silver.jaringan_per_spesies`.

## Silver ras (pendukung)

Definisi pilot (b) tanpa perluasan: 40 pasangan (raw, LBO), dibuang tanpa xref 0; pasangan (raw, VBO) 40; ID VBO di luar himpunan kandidat spesies: 2.

## Ukuran split Silver (12 strata)

Total pasangan 871 = dev 254 + test 617; raw_text unik 449 (dev 137, test 312). Test DISEGEL: `processed/silver/silver_TEST_SEALED_do_not_open_before_config_frozen.csv` (sha256 `6f17c799c46f4df09bd8a67d1c088aa63d852c8ce930fafe997c57db9af60679`); dev: `processed/silver/silver_dev.csv` (sha256 `8dfc082d5e75f74fd897a16e5a88558feed361a1bd04b3a1db661cef2f05a7da`), berisi dev gabungan breed+jaringan untuk penyetelan ambang global di g2.

| Strata (atribut/spesies) | dev pasangan | test pasangan | dev raw unik | test raw unik |
|---|---|---|---|---|
| breed/sapi | 2 | 4 | 2 | 4 |
| breed/babi | 5 | 10 | 5 | 10 |
| breed/ayam | 2 | 4 | 2 | 4 |
| breed/domba | 3 | 7 | 3 | 7 |
| breed/kambing | 1 | 1 | 1 | 1 |
| breed/kuda | 0 | 1 | 0 | 1 |
| tissue/sapi | 148 | 388 | 56 | 129 |
| tissue/babi | 31 | 69 | 17 | 41 |
| tissue/ayam | 7 | 21 | 6 | 13 |
| tissue/domba | 38 | 79 | 30 | 70 |
| tissue/kambing | 1 | 2 | 1 | 1 |
| tissue/kuda | 16 | 31 | 14 | 31 |

Hitungan di atas mengikuti strata penugasan (raw_text yang dipakai >1 spesies ditempatkan pada spesies dengan pasangan terbanyak). Hitungan menurut spesies sebenarnya setiap pasangan (semua pasangan, tanpa memandang strata penugasan):

| atribut/spesies | dev pasangan | test pasangan |
|---|---|---|
| breed/sapi | 2 | 4 |
| breed/babi | 5 | 10 |
| breed/ayam | 2 | 4 |
| breed/domba | 3 | 7 |
| breed/kambing | 1 | 1 |
| breed/kuda | 0 | 1 |
| tissue/sapi | 64 | 147 |
| tissue/babi | 44 | 101 |
| tissue/ayam | 23 | 58 |
| tissue/domba | 64 | 151 |
| tissue/kambing | 12 | 36 |
| tissue/kuda | 34 | 97 |

- Strata dengan pasangan tetapi tanpa dev: ['breed|kuda']; strata kosong: [].
- raw_text yang muncul di >1 strata: 172 (diberi strata dengan pasangan terbanyak; semua pasangannya di sisi split yang sama); raw_text dengan >1 ID: 27.
- **Cek kebocoran:** overlap `raw_text` dev-test = 0 (assert lolos).

## Pool ENA non-FAANG dan tingkat Exact (statistik pool, bukan evaluasi)

Pool (breed ATAU tissue bermakna) = 243,137 rekaman (pilot f: 243.137). Rekaman breed multinilai (dipecah per nilai): 151. Unit = (atribut, spesies, raw_text unik, trim+lowercase). Exact = cocok unik ke label atau sinonim EXACT setelah normalisasi; ambigu = >1 ID (tidak dihitung lolos); Exact murni = string identik tanpa normalisasi; sensitivitas = semua lingkup sinonim.

| Strata | unik | rekaman | unik Exact | % unik | rekaman Exact | % rekaman | ambigu (unik) | Exact murni (unik) | sensitivitas semua sinonim (unik) | gagal Exact (unik) |
|---|---|---|---|---|---|---|---|---|---|---|
| breed/sapi | 1,691 | 25,970 | 105 | 6.2 | 6,253 | 24.1 | 7 | 0 | 105 | 1,586 |
| breed/babi | 1,237 | 33,309 | 88 | 7.1 | 13,936 | 41.8 | 2 | 0 | 88 | 1,149 |
| breed/ayam | 1,992 | 46,508 | 72 | 3.6 | 12,376 | 26.6 | 2 | 1 | 72 | 1,920 |
| breed/domba | 611 | 19,526 | 114 | 18.7 | 7,790 | 39.9 | 6 | 0 | 114 | 497 |
| breed/kambing | 1,016 | 9,934 | 40 | 3.9 | 2,016 | 20.3 | 0 | 0 | 40 | 976 |
| breed/kuda | 219 | 4,237 | 94 | 42.9 | 2,901 | 68.5 | 1 | 0 | 94 | 125 |
| tissue/sapi | 1,510 | 38,583 | 257 | 17.0 | 22,779 | 59.0 | 1 | 229 | 246 | 1,253 |
| tissue/babi | 2,454 | 71,552 | 319 | 13.0 | 56,893 | 79.5 | 1 | 261 | 318 | 2,135 |
| tissue/ayam | 1,639 | 68,364 | 218 | 13.3 | 52,004 | 76.1 | 1 | 182 | 204 | 1,421 |
| tissue/domba | 880 | 37,184 | 182 | 20.7 | 25,413 | 68.3 | 1 | 159 | 170 | 698 |
| tissue/kambing | 554 | 15,626 | 161 | 29.1 | 11,404 | 73.0 | 1 | 138 | 156 | 393 |
| tissue/kuda | 346 | 5,948 | 147 | 42.5 | 4,158 | 69.9 | 0 | 129 | 138 | 199 |
| TOTAL breed | 6,766 | 139,484 | 513 | 7.6 | 45,272 | 32.5 | 18 | 1 | 513 | 6,253 |
| TOTAL tissue | 7,383 | 237,257 | 1,284 | 17.4 | 172,651 | 72.8 | 5 | 1,098 | 1,232 | 6,099 |
| TOTAL semua | 14,149 | 376,741 | 1,797 | 12.7 | 217,923 | 57.8 | 23 | 1,099 | 1,745 | 12,352 |

## Gold (sampel istilah gagal Exact)

Seed 7; total 288 istilah unik; target 24 per strata; strata dengan pool gagal-Exact < 20 digabung. Frekuensi rekaman dicatat, sampling pada istilah unik.

| Strata | pool gagal Exact (unik) | rekaman pool | istilah terpilih | rekaman istilah terpilih |
|---|---|---|---|---|
| breed/sapi | 1,586 | 19,717 | 24 | 405 |
| breed/babi | 1,149 | 19,373 | 24 | 198 |
| breed/ayam | 1,920 | 34,132 | 24 | 1,705 |
| breed/domba | 497 | 11,736 | 24 | 421 |
| breed/kambing | 976 | 7,918 | 24 | 259 |
| breed/kuda | 125 | 1,336 | 24 | 139 |
| tissue/sapi | 1,253 | 15,804 | 24 | 120 |
| tissue/babi | 2,135 | 14,659 | 24 | 75 |
| tissue/ayam | 1,421 | 16,360 | 24 | 155 |
| tissue/domba | 698 | 11,771 | 24 | 95 |
| tissue/kambing | 393 | 4,222 | 24 | 152 |
| tissue/kuda | 199 | 1,790 | 24 | 200 |

Ukuran per strata sampling: {'breed|ayam': 24, 'breed|babi': 24, 'breed|domba': 24, 'breed|kambing': 24, 'breed|kuda': 24, 'breed|sapi': 24, 'tissue|ayam': 24, 'tissue|babi': 24, 'tissue|domba': 24, 'tissue|kambing': 24, 'tissue|kuda': 24, 'tissue|sapi': 24}.
Penggabungan strata: tidak ada.
Istilah terpilih yang ambigu pada Exact: 1; normalisasi kosong: 1; istilah dengan kandidat OLS4 < 3 (setelah penyaringan ke kandidat spesies/cabang): 122.

Audit Exact: {'breed': 50, 'tissue': 50} (50 hasil Exact acak per atribut, istilah unik, seed 7) -> `processed/gold/exact_audit_template.csv`.

## Berkas keluaran

- `processed/silver/silver_dev.csv`, `processed/silver/silver_TEST_SEALED_do_not_open_before_config_frozen.csv` (DISEGEL)
- `processed/gold/gold_annotation_template.csv`, `gold_annotation_annotatorA.csv`, `gold_annotation_annotatorB.csv`, `gold_annotation_guideline.md`, `gold_sample_manifest.csv` (jangan diberikan ke anotator), `exact_audit_template.csv`

## Batasan

- Silver jaringan hanya dari organism part berontologi UBERON; pasangan BTO dibuang (proporsi di atas). Kandidat UBERON = cabang anatomi luas (bukan hanya vertebrata); ID Silver di luar himpunan kandidat tetap disimpan dan ditandai `in_candidate_set=False`.
- Tabel singkatan Exact kosong (dibekukan); sinonim Exact = lingkup EXACT saja. Gold bergantung pada definisi ini; perubahan setelah ini mengubah populasi Gold.
- Kandidat anotasi = top-3 OLS4 yang disaring ke himpunan kandidat spesies/cabang (anotator boleh mengisi ID lain). Peringkat OLS4 dapat membiaskan pilihan anotator (Bagian 11 butir bias kandidat).
- "Exact murni" dihitung pada raw_text yang sudah trim+lowercase (konvensi pool pilot f; huruf besar asli tidak tersimpan), sehingga hampir selalu 0 untuk ras (label VBO berhuruf kapital) dan merupakan batas bawah.
- Kandidat OLS4 dicari bertingkat (teks mentah, ternormalisasi, token terpanjang) karena pencarian OLS4 memakai AND antar token; istilah tanpa kandidat tetap masuk template (anotator mencari sendiri atau UNMAPPABLE).
- Anotator belum ditentukan; Gold belum dianotasi. Tidak ada angka akurasi pada laporan ini.
