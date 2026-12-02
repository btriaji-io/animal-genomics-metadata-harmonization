# Pilot (b): gerbang Silver ras

Tanggal unduh: 2026-12-01. Dibangkitkan oleh `experiment-data/src/pilot/pilot_b_silver_breed.py` (`--offline` membaca `raw/`). Provenans: `experiment-data/config/versions_pilot_b.yaml`.

## Metode
- Sumber pasangan (keputusan peneliti, definisi terdaftar saja): FAANG Data Portal indeks `organism`, `breed.text` + `breed.ontologyTerms` (LBO). URL: `https://api.faang.org/data/organism/_search/?size=10000&_source=biosampleId,breed,organism,standardMet` (4237 organism, sha256 `b9b410da5f0a449d530f55369b6a7f9de329e5ecb10faf8c39f079969086fdf4`).
- Spesies difilter lewat `organism.ontologyTerms` NCBITaxon (9913 sapi, 9823 babi, 9031 ayam, 9940 domba, 9925 kambing, 9796 kuda); string atau list ditangani. Spesies lain dan organism kosong dihitung terpisah (informasi).
- Kategori breed: `prefiks_LBO` (ontologyTerms memuat LBO_), `not_applicable`, `kosong`, `prefiks_lain`. Normalisasi raw = trim + lowercase.
- VBO `http://purl.obolibrary.org/obo/vbo/releases/2026-11-17/vbo.obo` (data-version header `releases/2026-11-17`, sha256 `c0fbdec745c7b1c405348e326931a2f6266543866125a5fbd5b6e5af79014d97`); OLS4 version `2026-11-17`, loaded `2026-11-27T00:08:03.970467872`. Term obsolete diabaikan; qualifier xref dibuang.
- Gerbang (i): pasangan unik (raw, VBO) gabungan spesies setelah terjemahan LBO->VBO; hasilnya BATAS ATAS split test (test = 70%). Split tidak dibangun di sini (pilot (g), seed 42).
- Gerbang (ii): % ID LBO unik FAANG (enam spesies) dengan xref ke >=1 VBO non-obsolete.

## Gerbang

- (i) pasangan unik (raw, VBO) >= 200: ekspansi 1:n = 40; hanya 1:1 = 40 -> **GAGAL**. Batas atas test (70%): 28 (1:n) / 28 (1:1). Pasangan (raw, LBO) unik 40, dibuang tanpa xref 0.
- (ii) ID LBO unik dengan xref VBO >= 70%: 30/30 = 100.0% -> **LOLOS**. Pelengkap tingkat pasangan: 40/40 = 100.0%.
- Status Silver ras: pendukung; evaluasi ras bersandar pada Gold.

## Cakupan per spesies (organism FAANG)

| Spesies | total | breed.text terisi | prefiks LBO | not applicable | kosong | prefiks lain | ID LBO unik | pasangan unik (raw, LBO) |
|---|---|---|---|---|---|---|---|---|
| sapi | 235 | 235 | 235 | 0 | 0 | 0 | 5 | 6 |
| babi | 1669 | 1573 | 1573 | 0 | 96 | 0 | 10 | 15 |
| ayam | 1404 | 1404 | 1404 | 0 | 0 | 0 | 5 | 6 |
| domba | 92 | 92 | 92 | 0 | 0 | 0 | 7 | 10 |
| kambing | 11 | 11 | 11 | 0 | 0 | 0 | 2 | 2 |
| kuda | 11 | 11 | 11 | 0 | 0 | 0 | 1 | 1 |
| TOTAL | 3422 | 3326 | 3326 | 0 | 96 | 0 | 30 (gabungan) | 40 (gabungan), 40 (per spesies) |

Di luar enam spesies / organism kosong (informasi): {"organism_kosong": 305, "organism_kosong_dengan_lbo": 305, "organism_kosong_pasangan_unik_raw_lbo:LBO_0000378|large white": 60, "organism_kosong_pasangan_unik_raw_lbo:LBO_0001037|chicken crossbreed": 31, "organism_kosong_pasangan_unik_raw_lbo:LBO_0001040|pig crossbreed": 54, "organism_kosong_pasangan_unik_raw_lbo:LBO_0001040|tn60": 50, "organism_kosong_pasangan_unik_raw_lbo:LBO_0001040|tn70": 110, "spesies_lain": 510, "spesies_lain:NCBITaxon_13489": 39, "spesies_lain:NCBITaxon_52904": 38, "spesies_lain:NCBITaxon_630221": 50, "spesies_lain:NCBITaxon_8022": 178, "spesies_lain:NCBITaxon_8030": 50, "spesies_lain:NCBITaxon_8175": 26, "spesies_lain:NCBITaxon_89462": 13, "spesies_lain:NCBITaxon_9870": 35, "spesies_lain:NCBITaxon_9915": 67, "spesies_lain:NCBITaxon_9986": 14}. Total organism: 4237. Organism dengan >1 LBO: 0.

Per standardMet: lihat `processed/pilot_b.json` kunci `per_spesies_per_standardMet`.

## Parse VBO

```
{
 "baris_xref_lbo_non_obsolete": 1118,
 "baris_xref_lbo_total": 1118,
 "lbo_1_ke_n_vbo": 0,
 "lbo_hanya_obsolete": [],
 "lbo_unik_non_obsolete": 1118,
 "term_obsolete": 98,
 "term_total": 20292,
 "term_vbo": 19977,
 "vbo_n_ke_1_lbo": 8,
 "xref_lbo_hanya_di_term_obsolete": 0
}
```

Pemetaan LBO->VBO 1:n pada ID FAANG: []. VBO dengan >1 LBO FAANG (n:1): [].

## ID LBO tanpa xref VBO (0)

| LBO | spesies | teks raw | xref hanya obsolete |
|---|---|---|---|

## Diagnostik deskriptif (TIDAK mengubah gerbang)

- ID FAANG (organism+specimen): 81810
- Sampel FAANG ber-breed di BioSamples (raw, `breed_*.jsonl.gz`): 33839
- Nilai unik (taxId, breed norm): 2104
- Per spesies sampel: {'sapi': 11733, 'babi': 8502, 'ayam': 5860, 'domba': 3676, 'kambing': 2110, 'kuda': 1958}; nilai unik: {'sapi': 283, 'babi': 451, 'ayam': 447, 'domba': 575, 'kambing': 182, 'kuda': 166}
