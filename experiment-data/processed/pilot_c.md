# Pilot (c): hasil uji teknis LadybugDB (otomatis dari `pilot_c_ladybug.py`)

Versi: {"python": "3.13.14", "platform": "Windows-11-10.0.26300-SP0", "ladybug": "0.23.1", "duckdb": "2.0.1", "pyarrow": "26.0.1", "psutil": "7.2.2"}. Sampel sintetis: 50. Peak RSS (sampling): 165.1 MiB; peak working set: 165.9 MiB. Digest hasil deterministik: `25310da7f2064614e348880320f8a91217c5f28850576c47c6fbdd38014d22a2`.

## Status repo dan paket (dikutip, 2026-12-01)

```json
{
  "diambil": "2026-12-01",
  "repo": "https://github.com/LadybugDB/ladybug",
  "archived": false,
  "default_branch": "main",
  "created_at": "2025-10-07T18:33:08Z",
  "pushed_at": "2026-11-30T22:52:39Z",
  "commit_terakhir": "be0fd37 2026-11-30T17:42:58Z",
  "rilis_terbaru": "v0.23.1 2026-11-29T22:58:15Z",
  "rilis_sebelumnya": [
    "v0.23.0 2026-11-25",
    "v0.22.3 2026-11-07"
  ],
  "lisensi": "MIT",
  "bintang": 1966,
  "forks": 181,
  "open_issues": 173,
  "readme_kuzu": "README: 'The database was formerly known as Kuzu (https://github.com/kuzudb/kuzu).'; install Python: `pip install ladybug`",
  "kuzu_repo": {
    "url": "https://github.com/kuzudb/kuzu",
    "archived": true,
    "pushed_at": "2025-10-10T15:34:00Z"
  },
  "python_repo": "https://github.com/LadybugDB/ladybug-python (archived=false, pushed 2026-11-28)",
  "pypi": {
    "nama": "ladybug",
    "versi": "0.23.1",
    "upload": "2026-11-29",
    "wheel_cp312_colab": "ladybug-0.23.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl (ada; juga musllinux_1_2_x86_64)",
    "wheel_cp313_lokal": "ladybug-0.23.1-cp313-cp313-win_amd64.whl (ada)"
  }
}
```

## Gerbang

```json
{
  "repo_aktif_tidak_archived": true,
  "wheel_cp312_manylinux_x86_64_ada": true,
  "copy_csv_dan_parquet_jalan": true,
  "empat_kueri_hasil_benar": true,
  "empat_kueri_varian_asli_semua": true,
  "catatan": "Wheel win_amd64 cp313 gagal diimpor di Python python.org/MS Store tanpa libssl-3-x64.dll/libcrypto-3-x64.dll (lihat batasan); diatasi dengan DLL OpenSSL dari Anaconda lokal. Wheel Colab (Linux) tidak diuji."
}
```

Kueri Q2 (yatim) tidak ada teks resmi di `03` Bagian 7; sintaks `NOT (n)-[]-()` ditulis peneliti-agen dan berjalan.

## COPY CSV (waktu muat total 0.8832 s)

| Tabel | OK | Baris dimuat | Detik / Galat |
|---|---|---|---|
| Sample | True | 50 | 0.1496 |
| Species | True | 4 | 0.0616 |
| StandardBreed | True | 6 | 0.082 |
| Tissue | True | 3 | 0.0717 |
| Trait | True | 5 | 0.0537 |
| QTL | True | 9 | 0.0467 |
| HAS_BREED | True | 39 | 0.057 |
| HAS_TISSUE | True | 38 | 0.0538 |
| OF_SPECIES | True | 49 | 0.0501 |
| BREED_OF | True | 5 | 0.0556 |
| IN_SPECIES | True | 8 | 0.0662 |
| REPORTED_IN_BREED | True | 5 | 0.0664 |
| ASSOCIATED_WITH | True | 7 | 0.0676 |

## Kueri (CSV)

| Kunci | Harapan | Hasil | Cocok | Varian dipakai |
|---|---|---|---|---|
| Q1_sampel_tanpa_HAS_BREED | 11 | 11 | True | asli |
| Q1b_sampel_tanpa_HAS_TISSUE | 12 | 12 | True | asli |
| Q2_yatim_Sample | 1 | 1 | True | tak_berarah |
| Q2_yatim_StandardBreed | 1 | 1 | True | tak_berarah |
| Q2_yatim_Tissue | 1 | 1 | True | tak_berarah |
| Q2_yatim_Species | 1 | 1 | True | tak_berarah |
| Q2_yatim_QTL | 1 | 1 | True | tak_berarah |
| Q2_yatim_Trait | 1 | 1 | True | tak_berarah |
| Q3_inkonsistensi_spesies | 1 | 1 | True | asli |
| Q4_linkage_sampel_distinct | 26 | 26 | True | asli |

Galat persis varian yang gagal:

- (tidak ada)

## COPY PARQUET (waktu muat total 1.7003 s)

| Tabel | OK | Baris dimuat | Detik / Galat |
|---|---|---|---|
| Sample | True | 50 | 0.0662 |
| Species | True | 4 | 0.0513 |
| StandardBreed | True | 6 | 0.078 |
| Tissue | True | 3 | 0.0787 |
| Trait | True | 5 | 0.0802 |
| QTL | True | 9 | 0.123 |
| HAS_BREED | True | 39 | 0.1523 |
| HAS_TISSUE | True | 38 | 0.1349 |
| OF_SPECIES | True | 49 | 0.1407 |
| BREED_OF | True | 5 | 0.1554 |
| IN_SPECIES | True | 8 | 0.1735 |
| REPORTED_IN_BREED | True | 5 | 0.1805 |
| ASSOCIATED_WITH | True | 7 | 0.2832 |

## Kueri (PARQUET)

| Kunci | Harapan | Hasil | Cocok | Varian dipakai |
|---|---|---|---|---|
| Q1_sampel_tanpa_HAS_BREED | 11 | 11 | True | asli |
| Q1b_sampel_tanpa_HAS_TISSUE | 12 | 12 | True | asli |
| Q2_yatim_Sample | 1 | 1 | True | tak_berarah |
| Q2_yatim_StandardBreed | 1 | 1 | True | tak_berarah |
| Q2_yatim_Tissue | 1 | 1 | True | tak_berarah |
| Q2_yatim_Species | 1 | 1 | True | tak_berarah |
| Q2_yatim_QTL | 1 | 1 | True | tak_berarah |
| Q2_yatim_Trait | 1 | 1 | True | tak_berarah |
| Q3_inkonsistensi_spesies | 1 | 1 | True | asli |
| Q4_linkage_sampel_distinct | 26 | 26 | True | asli |

Galat persis varian yang gagal:

- (tidak ada)
