# Eksperimen utama Silver test (exp:main-silver)

Silver test 617 pasangan (599 nilai unik); non-Exact 75 pasangan (72 nilai unik). Config beku T=98, M=0, k=5, P1, qwen/qwen3-32b (DeepInfra fp8). Bootstrap 10000 resample, seed 2026. sha256 test `6f17c799c46f4df09bd8a67d1c088aa63d852c8ce930fafe997c57db9af60679`.

Semua kolom: micro P/R/F1 (6.1); cakupan = proporsi pasangan yang diberi ID. B5-penuh sirkular terhadap Silver (pelengkap).

## Jaringan, semua item (UTAMA)

n=590; gold ada di himpunan kandidat: 1.000

| Sistem | Cakupan | P | R | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| B1 | 0.885 | 0.966 | 0.854 | 0.906 | 504 | 18 | 86 |
| B2 | 0.893 | 0.966 | 0.863 | 0.911 | 509 | 18 | 81 |
| B3 | 0.988 | 0.949 | 0.937 | 0.943 | 553 | 30 | 37 |
| B4 | 0.919 | 0.965 | 0.886 | 0.924 | 523 | 19 | 67 |
| B5bersih | 1.000 | 0.875 | 0.875 | 0.875 | 516 | 74 | 74 |
| B5penuh | 1.000 | 0.886 | 0.886 | 0.886 | 523 | 67 | 67 |
| B6 | 0.980 | 0.938 | 0.919 | 0.928 | 542 | 36 | 48 |

## Jaringan, subset non-Exact (UTAMA, uji keras)

n=68; gold ada di himpunan kandidat: 1.000

| Sistem | Cakupan | P | R | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| B1 | 0.000 | n/a | 0.000 | 0.000 | 0 | 0 | 68 |
| B2 | 0.074 | 1.000 | 0.074 | 0.137 | 5 | 0 | 63 |
| B3 | 0.897 | 0.803 | 0.721 | 0.760 | 49 | 12 | 19 |
| B4 | 0.368 | 0.920 | 0.338 | 0.495 | 23 | 2 | 45 |
| B5bersih | 1.000 | 0.353 | 0.353 | 0.353 | 24 | 44 | 44 |
| B5penuh | 1.000 | 0.926 | 0.926 | 0.926 | 63 | 5 | 5 |
| B6 | 0.897 | 0.803 | 0.721 | 0.760 | 49 | 12 | 19 |

## Ras, semua item (deskriptif, n<30 untuk non-Exact)

n=27; gold ada di himpunan kandidat: 0.963

| Sistem | Cakupan | P | R | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| B1 | 0.741 | 1.000 | 0.741 | 0.851 | 20 | 0 | 7 |
| B2 | 0.778 | 0.952 | 0.741 | 0.833 | 20 | 1 | 7 |
| B3 | 0.815 | 0.909 | 0.741 | 0.816 | 20 | 2 | 7 |
| B4 | 0.778 | 0.952 | 0.741 | 0.833 | 20 | 1 | 7 |
| B5bersih | 0.815 | 0.909 | 0.741 | 0.816 | 20 | 2 | 7 |
| B5penuh | 0.815 | 0.909 | 0.741 | 0.816 | 20 | 2 | 7 |
| B6 | 0.815 | 0.955 | 0.778 | 0.857 | 21 | 1 | 6 |

## Ras, non-Exact (deskriptif)

n=7; gold ada di himpunan kandidat: 0.857

| Sistem | Cakupan | P | R | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| B1 | 0.000 | n/a | 0.000 | 0.000 | 0 | 0 | 7 |
| B2 | 0.143 | 0.000 | 0.000 | 0.000 | 0 | 1 | 7 |
| B3 | 0.286 | 0.000 | 0.000 | 0.000 | 0 | 2 | 7 |
| B4 | 0.143 | 0.000 | 0.000 | 0.000 | 0 | 1 | 7 |
| B5bersih | 0.286 | 0.000 | 0.000 | 0.000 | 0 | 2 | 7 |
| B5penuh | 0.286 | 0.000 | 0.000 | 0.000 | 0 | 2 | 7 |
| B6 | 0.286 | 0.500 | 0.143 | 0.222 | 1 | 1 | 6 |

## Gabungan 617 (deskriptif)

n=617; gold ada di himpunan kandidat: 0.998

| Sistem | Cakupan | P | R | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| B1 | 0.878 | 0.967 | 0.849 | 0.904 | 524 | 18 | 93 |
| B2 | 0.888 | 0.965 | 0.857 | 0.908 | 529 | 19 | 88 |
| B3 | 0.981 | 0.947 | 0.929 | 0.938 | 573 | 32 | 44 |
| B4 | 0.912 | 0.964 | 0.880 | 0.920 | 543 | 20 | 74 |
| B5bersih | 0.992 | 0.876 | 0.869 | 0.872 | 536 | 76 | 81 |
| B5penuh | 0.992 | 0.887 | 0.880 | 0.884 | 543 | 69 | 74 |
| B6 | 0.972 | 0.938 | 0.912 | 0.925 | 563 | 37 | 54 |

## Gabungan non-Exact (deskriptif)

n=75; gold ada di himpunan kandidat: 0.987

| Sistem | Cakupan | P | R | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| B1 | 0.000 | n/a | 0.000 | 0.000 | 0 | 0 | 75 |
| B2 | 0.080 | 0.833 | 0.067 | 0.123 | 5 | 1 | 70 |
| B3 | 0.840 | 0.778 | 0.653 | 0.710 | 49 | 14 | 26 |
| B4 | 0.347 | 0.885 | 0.307 | 0.455 | 23 | 3 | 52 |
| B5bersih | 0.933 | 0.343 | 0.320 | 0.331 | 24 | 46 | 51 |
| B5penuh | 0.933 | 0.900 | 0.840 | 0.869 | 63 | 7 | 12 |
| B6 | 0.840 | 0.794 | 0.667 | 0.725 | 50 | 13 | 25 |

## Perbandingan berpasangan (dF1 = A - B)

Keputusan memakai batas bawah CI 95% persentil (superior: > 0; non-inferior: > -0,03). Holm per himpunan atas 5 perbandingan utama.

| Himpunan | A-B | jenis | dF1 | CI95 | lolos | b/c McNemar | p McNemar (Holm) | p boot (Holm) |
|---|---|---|---|---|---|---|---|---|
| jaringan_semua (n=590; utama) | B3-B1 | superior | +0.036 | [+0.023, +0.051] | ya | 49/0 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| jaringan_semua (n=590; utama) | B3-B2 | superior | +0.032 | [+0.019, +0.045] | ya | 44/0 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| jaringan_semua (n=590; utama) | B3-B4 | noninferior | +0.019 | [+0.007, +0.031] | ya | 32/2 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| jaringan_semua (n=590; utama) | B3-B5bersih | noninferior | +0.068 | [+0.047, +0.091] | ya | 42/5 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| jaringan_semua (n=590; utama) | B3-B6 | noninferior | +0.015 | [+0.006, +0.025] | ya | 11/0 (eksak) | 0.0010 (0.0010) | 0.0001 (0.0005) |
| jaringan_semua (n=590; utama) | B3-B5penuh | info_sirkular | +0.056 | [+0.024, +0.088] | info | 64/34 (chi2) | 0.0034 (-) | n/a (-) |
| jaringan_nonExact (n=68; utama) | B3-B1 | superior | +0.760 | [+0.656, +0.855] | ya | 49/0 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| jaringan_nonExact (n=68; utama) | B3-B2 | superior | +0.623 | [+0.486, +0.752] | ya | 44/0 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| jaringan_nonExact (n=68; utama) | B3-B4 | noninferior | +0.265 | [+0.140, +0.403] | ya | 28/2 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| jaringan_nonExact (n=68; utama) | B3-B5bersih | noninferior | +0.407 | [+0.260, +0.546] | ya | 30/5 (chi2) | 0.0000 (0.0001) | 0.0001 (0.0005) |
| jaringan_nonExact (n=68; utama) | B3-B6 | noninferior | +0.000 | [+0.000, +0.000] | ya | 0/0 (eksak) | 1.0000 (1.0000) | 0.0001 (0.0005) |
| jaringan_nonExact (n=68; utama) | B3-B5penuh | info_sirkular | -0.167 | [-0.274, -0.066] | info | 2/16 (eksak) | 0.0013 (-) | n/a (-) |
| gabungan_semua (n=617; sensitivitas (bukan dasar keputusan)) | B3-B1 | superior | +0.034 | [+0.020, +0.048] | ya | 49/0 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| gabungan_semua (n=617; sensitivitas (bukan dasar keputusan)) | B3-B2 | superior | +0.030 | [+0.017, +0.043] | ya | 44/0 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| gabungan_semua (n=617; sensitivitas (bukan dasar keputusan)) | B3-B4 | noninferior | +0.017 | [+0.006, +0.030] | ya | 32/2 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| gabungan_semua (n=617; sensitivitas (bukan dasar keputusan)) | B3-B5bersih | noninferior | +0.066 | [+0.045, +0.087] | ya | 42/5 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| gabungan_semua (n=617; sensitivitas (bukan dasar keputusan)) | B3-B6 | noninferior | +0.013 | [+0.004, +0.022] | ya | 11/1 (eksak) | 0.0063 (0.0063) | 0.0001 (0.0005) |
| gabungan_semua (n=617; sensitivitas (bukan dasar keputusan)) | B3-B5penuh | info_sirkular | +0.054 | [+0.023, +0.085] | info | 64/34 (chi2) | 0.0034 (-) | n/a (-) |
| gabungan_nonExact (n=75; sensitivitas (bukan dasar keputusan)) | B3-B1 | superior | +0.710 | [+0.604, +0.806] | ya | 49/0 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| gabungan_nonExact (n=75; sensitivitas (bukan dasar keputusan)) | B3-B2 | superior | +0.587 | [+0.460, +0.708] | ya | 44/0 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| gabungan_nonExact (n=75; sensitivitas (bukan dasar keputusan)) | B3-B4 | noninferior | +0.255 | [+0.134, +0.382] | ya | 28/2 (chi2) | 0.0000 (0.0000) | 0.0001 (0.0005) |
| gabungan_nonExact (n=75; sensitivitas (bukan dasar keputusan)) | B3-B5bersih | noninferior | +0.379 | [+0.245, +0.513] | ya | 30/5 (chi2) | 0.0000 (0.0001) | 0.0001 (0.0005) |
| gabungan_nonExact (n=75; sensitivitas (bukan dasar keputusan)) | B3-B6 | noninferior | -0.014 | [-0.044, +0.000] | tidak | 0/1 (eksak) | 1.0000 (1.0000) | 0.0890 (0.0890) |
| gabungan_nonExact (n=75; sensitivitas (bukan dasar keputusan)) | B3-B5penuh | info_sirkular | -0.159 | [-0.259, -0.063] | info | 2/16 (eksak) | 0.0013 (-) | n/a (-) |

## Biaya dan penurunan panggilan

Panggilan LLM B3 66 vs B6 599 (nilai unik): penurunan 89.0% (kriteria >= 60%: LOLOS); terhadap B6 pada non-Exact saja (72): 8.3%. USD B3 0.00126 vs B6 0.01184 (turun 89.3%).

| Run | panggilan | retry | token prompt | token completion | USD | p50 s | p95 s |
|---|---|---|---|---|---|---|---|
| B3_32b_run1 | 66 | 0 | 12284 | 1001 | 0.00126 | 1.61 | 2.44 |
| B6_32b_run1 | 599 | 0 | 112559 | 9991 | 0.01184 | 1.62 | 2.28 |
| B3_32b_run2 | 66 | 0 | 12284 | 1001 | 0.00127 | 1.66 | 2.09 |
| B6_32b_run2 | 72 | 0 | 13383 | 1102 | 0.00138 | 1.60 | 2.15 |
| B3_32b_run3 | 66 | 0 | 12284 | 1001 | 0.00127 | 1.78 | 2.82 |
| B6_32b_run3 | 72 | 0 | 13383 | 1102 | 0.00138 | 1.74 | 2.27 |
| B3_14b | 66 | 0 | 12284 | 961 | 0.00241 | 1.79 | 66.09 |
| B6_14b | 72 | 0 | 13383 | 1062 | 0.00279 | 1.84 | 2.36 |
| total | 1079 | 0 | 201844 | 17221 | 0.02361 | 1.65 | 2.43 |

Latensi diukur dengan 6 utas paralel; nilai absolut dapat sedikit lebih tinggi daripada panggilan tunggal.

## Replikasi 3x (32B, subset non-Exact) dan model kecil 14B

| Sistem | himpunan | F1 run1/2/3 | median | rentang |
|---|---|---|---|---|
| B3 | jaringan_nonExact | 0.760/0.760/0.760 | 0.760 | 0.760-0.760 |
| B3 | gabungan_nonExact | 0.710/0.710/0.710 | 0.710 | 0.710-0.710 |
| B6 | jaringan_nonExact | 0.760/0.760/0.760 | 0.760 | 0.760-0.760 |
| B6 | gabungan_nonExact | 0.725/0.725/0.725 | 0.725 | 0.725-0.725 |

Nilai dengan prediksi berbeda antar run: B3 0, B6 0

| Sistem (14B) | himpunan | n | cakupan | P | R | F1 |
|---|---|---|---|---|---|---|
| B3 | jaringan_nonExact | 68 | 0.838 | 0.842 | 0.706 | 0.768 |
| B3 | gabungan_nonExact | 75 | 0.787 | 0.814 | 0.640 | 0.716 |
| B3 | ras_nonExact | 7 | 0.286 | 0.000 | 0.000 | 0.000 |
| B6 | jaringan_nonExact | 68 | 0.838 | 0.842 | 0.706 | 0.768 |
| B6 | gabungan_nonExact | 75 | 0.787 | 0.831 | 0.653 | 0.731 |
| B6 | ras_nonExact | 7 | 0.286 | 0.500 | 0.143 | 0.222 |

## Tahap B3

{"jaringan_semua": {"n_per_tahap": {"fuzzy": 5, "exact": 522, "llm": 63}, "presisi_tahap": {"exact": {"n_prediksi": 522, "benar": 504}, "fuzzy": {"n_prediksi": 5, "benar": 5}, "llm": {"n_prediksi": 56, "benar": 44}}}, "gabungan_semua": {"n_per_tahap": {"llm": 69, "exact": 542, "fuzzy": 6}, "presisi_tahap": {"exact": {"n_prediksi": 542, "benar": 524}, "fuzzy": {"n_prediksi": 6, "benar": 5}, "llm": {"n_prediksi": 57, "benar": 44}}}}

Sumber prediksi B5-penuh (nilai unik): {'vbo|GOOD': 2, 'vbo|HIGH': 20, 'uberon|HIGH': 442, 'faang|HIGH': 101, 'hca|HIGH': 8, 'atlas|HIGH': 10, 'uberon|GOOD': 11}; prediksi bersumber faang: 101.
ZOOMA: {'cache': 287, 'jaringan': 312, 'non200': 0}. Provider/model: {'DeepInfra | qwen/qwen3-32b': 941, 'DeepInfra | qwen/qwen3-14b': 138}.

## Per spesies (jaringan; n<30 deskriptif)

| Spesies | n | B1 | B2 | B3 | B4 | B5bersih | B5penuh | B6 |
|---|---|---|---|---|---|---|---|---|
| ayam | 58 | 0.955 | 0.964 | 1.000 | 0.964 | 0.914 | 0.879 | 0.991 |
| babi | 101 | 0.910 | 0.916 | 0.950 | 0.928 | 0.871 | 0.911 | 0.935 |
| domba | 151 | 0.962 | 0.966 | 0.997 | 0.983 | 0.947 | 0.901 | 0.977 |
| kambing | 36 | 0.941 | 0.957 | 0.986 | 0.971 | 0.917 | 0.806 | 0.986 |
| kuda | 97 | 0.979 | 0.979 | 1.000 | 0.984 | 0.969 | 0.907 | 0.974 |
| sapi | 147 | 0.760 | 0.765 | 0.811 | 0.784 | 0.714 | 0.864 | 0.804 |
