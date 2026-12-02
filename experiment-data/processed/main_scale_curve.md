# Kurva skala (langkah 6)

Regresi linear waktu total tahap 1-4 vs rekaman: R² = 0.9492 (semua 12 run), R² rata-rata per ukuran = 0.9581; kemiringan 21.831 ms/rekaman, intersep 274.5 s.

Peak RAM 50,000 rekaman: 908 MiB (0.89 GiB), batas 8 GiB.

Kriteria 03: R² ≥ 0.95 -> False; Peak RAM ≤ 8 GiB -> True; komponen kurva skala H2: **TIDAK TERPENUHI**.

| Rekaman | Ulangan | Waktu total mean (s) | SD | Tahap 1 | Tahap 2 | Tahap 3 | Tahap 4 | Peak RSS maks (MiB) | Linkage cocok | Replay miss |
|---|---|---|---|---|---|---|---|---|---|---|
| 5,000 | 3 | 283.84 | 11.67 | 2.48 | 272.85 | 0.0 | 8.51 | 857.2 | True | 0 |
| 10,000 | 3 | 519.59 | 54.72 | 3.56 | 507.86 | 0.01 | 8.17 | 870.0 | True | 0 |
| 20,000 | 3 | 825.27 | 16.21 | 2.88 | 814.05 | 0.01 | 8.33 | 873.2 | True | 0 |
| 50,000 | 3 | 1325.07 | 71.43 | 2.71 | 1313.14 | 0.01 | 9.2 | 907.9 | True | 0 |

Catatan:
- LLM mode replay (tanpa latensi jaringan); latensi LLM dilaporkan dari Gold
- tiap run di subproses baru: Peak RAM = RSS puncak proses termasuk interpreter, pool termuat, ontologi, QTL, DB LadybugDB (buffer 3 GiB, 2 thread)
- sisi QTL (265.967 QTL) dimuat penuh di semua ukuran: komponen waktu/RAM konstan (masuk intersep)
- ingest pool dari parquet fase 1 tidak dihitung dalam waktu tahap 1-4
- dijalankan di laptop dengan batas CPU/RAM (bukan Colab); angka waktu absolut tidak dapat dibandingkan lintas mesin
