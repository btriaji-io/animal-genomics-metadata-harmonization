# Gold tanpa label (exp:main-gold-unlabeled)

288 istilah (288 nilai unik; 3924 rekaman). Config beku T=98, M=0, k=5, P1, qwen/qwen3-32b (DeepInfra fp8). TANPA label: tidak ada P/R/F1 dan tidak ada klaim akurasi; kesepakatan antar sistem bukan ukuran kebenaran.

## Cakupan prediksi (proporsi istilah diberi ID)

| Kelompok | n | B1 | B2 | B3 | B4 | B5bersih | B5penuh | B6 |
|---|---|---|---|---|---|---|---|---|
| semua | 288 | 0.000 | 0.003 | 0.517 | 0.094 | 0.587 | 0.587 | 0.521 |
| breed | 144 | 0.000 | 0.007 | 0.424 | 0.021 | 0.333 | 0.333 | 0.438 |
| tissue | 144 | 0.000 | 0.000 | 0.611 | 0.167 | 0.840 | 0.840 | 0.604 |
| breed|ayam | 24 | 0.000 | 0.000 | 0.333 | 0.000 | 0.375 | 0.375 | 0.375 |
| breed|babi | 24 | 0.000 | 0.000 | 0.333 | 0.000 | 0.042 | 0.042 | 0.333 |
| breed|domba | 24 | 0.000 | 0.000 | 0.500 | 0.000 | 0.458 | 0.458 | 0.542 |
| breed|kambing | 24 | 0.000 | 0.000 | 0.375 | 0.000 | 0.542 | 0.542 | 0.375 |
| breed|kuda | 24 | 0.000 | 0.042 | 0.583 | 0.125 | 0.458 | 0.458 | 0.583 |
| breed|sapi | 24 | 0.000 | 0.000 | 0.417 | 0.000 | 0.125 | 0.125 | 0.417 |
| tissue|ayam | 24 | 0.000 | 0.000 | 0.625 | 0.167 | 0.958 | 0.958 | 0.625 |
| tissue|babi | 24 | 0.000 | 0.000 | 0.792 | 0.125 | 0.792 | 0.792 | 0.792 |
| tissue|domba | 24 | 0.000 | 0.000 | 0.750 | 0.292 | 0.958 | 0.958 | 0.750 |
| tissue|kambing | 24 | 0.000 | 0.000 | 0.458 | 0.125 | 0.875 | 0.875 | 0.458 |
| tissue|kuda | 24 | 0.000 | 0.000 | 0.542 | 0.250 | 0.917 | 0.917 | 0.500 |
| tissue|sapi | 24 | 0.000 | 0.000 | 0.500 | 0.042 | 0.542 | 0.542 | 0.500 |

## Tahap penyelesaian B3 (jumlah istilah)

| Kelompok | exact | fuzzy | llm | abstain |
|---|---|---|---|---|
| semua | 0 | 1 | 148 | 139 |
| breed | 0 | 1 | 60 | 83 |
| tissue | 0 | 0 | 88 | 56 |
| breed|ayam | 0 | 0 | 8 | 16 |
| breed|babi | 0 | 0 | 8 | 16 |
| breed|domba | 0 | 0 | 12 | 12 |
| breed|kambing | 0 | 0 | 9 | 15 |
| breed|kuda | 0 | 1 | 13 | 10 |
| breed|sapi | 0 | 0 | 10 | 14 |
| tissue|ayam | 0 | 0 | 15 | 9 |
| tissue|babi | 0 | 0 | 19 | 5 |
| tissue|domba | 0 | 0 | 18 | 6 |
| tissue|kambing | 0 | 0 | 11 | 13 |
| tissue|kuda | 0 | 0 | 13 | 11 |
| tissue|sapi | 0 | 0 | 12 | 12 |

## Kesepakatan berpasangan (ID sama)

| Pasangan | sepakat semua item | n keduanya prediksi | sepakat di keduanya prediksi | sepakat pada non-Exact (semua item) |
|---|---|---|---|---|
| B1-B2 | 0.997 | 0 | n/a | 0.997 |
| B1-B3 | 0.483 | 0 | n/a | 0.483 |
| B1-B4 | 0.906 | 0 | n/a | 0.906 |
| B1-B5bersih | 0.413 | 0 | n/a | 0.413 |
| B1-B5penuh | 0.413 | 0 | n/a | 0.413 |
| B1-B6 | 0.479 | 0 | n/a | 0.479 |
| B2-B3 | 0.486 | 1 | 1.000 | 0.486 |
| B2-B4 | 0.906 | 1 | 0.000 | 0.906 |
| B2-B5bersih | 0.413 | 1 | 0.000 | 0.413 |
| B2-B5penuh | 0.413 | 1 | 0.000 | 0.413 |
| B2-B6 | 0.479 | 1 | 0.000 | 0.479 |
| B3-B4 | 0.538 | 25 | 0.720 | 0.538 |
| B3-B5bersih | 0.441 | 109 | 0.440 | 0.441 |
| B3-B5penuh | 0.444 | 109 | 0.450 | 0.444 |
| B3-B6 | 0.976 | 148 | 0.973 | 0.976 |
| B4-B5bersih | 0.462 | 27 | 0.519 | 0.462 |
| B4-B5penuh | 0.462 | 27 | 0.519 | 0.462 |
| B4-B6 | 0.538 | 25 | 0.760 | 0.538 |
| B5bersih-B5penuh | 0.997 | 169 | 0.994 | 0.997 |
| B5bersih-B6 | 0.441 | 109 | 0.450 | 0.441 |
| B5penuh-B6 | 0.444 | 109 | 0.459 | 0.444 |

Istilah dengan ketujuh sistem memberi ID sama: 0. 'Sepakat semua item' menghitung dua abstain sebagai sepakat.

## Panggilan LLM dan biaya

B3 287 vs B6 288 panggilan: penurunan 0.3% (kriteria >= 60%: GAGAL). USD B3 0.00538 vs B6 0.00539.

| Sistem | panggilan | retry | token prompt | token completion | USD | p50 s | p95 s |
|---|---|---|---|---|---|---|---|
| B3 | 287 | 0 | 55097 | 3429 | 0.00538 | 1.65 | 2.41 |
| B6 | 288 | 0 | 55289 | 3453 | 0.00539 | 1.90 | 3.13 |
| total | 575 | 0 | 110386 | 6882 | 0.01077 | 1.75 | 2.78 |

Provider/model: {'DeepInfra | qwen/qwen3-32b': 575}. ZOOMA: {'cache': 5, 'jaringan': 283, 'non200': 0}. B5-penuh prediksi bersumber faang: 1.
