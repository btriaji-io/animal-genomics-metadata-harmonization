# Uji kering baseline B4/B5 (dev Silver saja)

Dev 254 pasangan; non-Exact 36. Test dan Gold tidak dibuka. Seed 42. Cache B3 hilang: 0.

## Konfigurasi beku (disetel di dev; file `config/baselines_frozen.yaml`)

- B4 text2term 4.1.2: mapper=levenshtein, min_score=0.8, prediksi=peringkat-1; 126 konfigurasi dicoba, 2 dalam 0,005 F1 dari terbaik.
- B5 ZOOMA: filter_ontologi=True, batasi_ke_kandidat=True, min_confidence=GOOD; 16 konfigurasi dicoba, 3 dalam 0,005 F1.

## Metrik dev (micro; 6.1)

| Sistem | Himpunan | n | Cakupan | P | R | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|---|---|---|
| B1 | semua | 254 | 0.858 | 0.959 | 0.823 | 0.886 | 209 | 9 | 45 |
| B1 | non_exact | 36 | 0.000 | n/a | 0.000 | 0.000 | 0 | 0 | 36 |
| B1 | breed | 13 | 0.462 | 1.000 | 0.462 | 0.632 | 6 | 0 | 7 |
| B1 | tissue | 241 | 0.880 | 0.958 | 0.842 | 0.896 | 203 | 9 | 38 |
| B2 | semua | 254 | 0.862 | 0.959 | 0.827 | 0.888 | 210 | 9 | 44 |
| B2 | non_exact | 36 | 0.028 | 1.000 | 0.028 | 0.054 | 1 | 0 | 35 |
| B2 | breed | 13 | 0.538 | 1.000 | 0.538 | 0.700 | 7 | 0 | 6 |
| B2 | tissue | 241 | 0.880 | 0.958 | 0.842 | 0.896 | 203 | 9 | 38 |
| B3 | semua | 254 | 0.969 | 0.939 | 0.909 | 0.924 | 231 | 15 | 23 |
| B3 | non_exact | 36 | 0.778 | 0.786 | 0.611 | 0.688 | 22 | 6 | 14 |
| B3 | breed | 13 | 0.692 | 0.889 | 0.615 | 0.727 | 8 | 1 | 5 |
| B3 | tissue | 241 | 0.983 | 0.941 | 0.925 | 0.933 | 223 | 14 | 18 |
| B4 | semua | 254 | 0.787 | 0.955 | 0.752 | 0.841 | 191 | 9 | 63 |
| B4 | non_exact | 36 | 0.194 | 0.714 | 0.139 | 0.233 | 5 | 2 | 31 |
| B4 | breed | 13 | 0.538 | 1.000 | 0.538 | 0.700 | 7 | 0 | 6 |
| B4 | tissue | 241 | 0.801 | 0.953 | 0.763 | 0.848 | 184 | 9 | 57 |
| B5 | semua | 254 | 0.984 | 0.860 | 0.846 | 0.853 | 215 | 35 | 39 |
| B5 | non_exact | 36 | 0.889 | 0.875 | 0.778 | 0.824 | 28 | 4 | 8 |
| B5 | breed | 13 | 0.692 | 0.889 | 0.615 | 0.727 | 8 | 1 | 5 |
| B5 | tissue | 241 | 1.000 | 0.859 | 0.859 | 0.859 | 207 | 34 | 34 |

B6 (Full-LLM) belum dijalankan. B3 dihitung ulang dari cache panggilan pilot g2 (tanpa panggilan LLM baru).

## B4: 5 konfigurasi terbaik

| mapper | min_score | P | R | F1 | cakupan |
|---|---|---|---|---|---|
| levenshtein | 0.8 | 0.955 | 0.752 | 0.841 | 0.787 |
| levenshtein | 0.85 | 0.964 | 0.740 | 0.837 | 0.768 |
| indel | 0.9 | 0.964 | 0.728 | 0.830 | 0.756 |
| tfidf | 0.9 | 0.954 | 0.732 | 0.829 | 0.768 |
| levenshtein | 0.75 | 0.914 | 0.752 | 0.825 | 0.823 |

## B5: grid

| filter | batasi_kandidat | min_conf | P | R | F1 | cakupan |
|---|---|---|---|---|---|---|
| False | False | HIGH | 0.827 | 0.791 | 0.809 | 0.957 |
| False | False | GOOD | 0.828 | 0.815 | 0.821 | 0.984 |
| False | False | MEDIUM | 0.829 | 0.819 | 0.824 | 0.988 |
| False | False | LOW | 0.823 | 0.823 | 0.823 | 1.000 |
| False | True | HIGH | 0.835 | 0.795 | 0.815 | 0.953 |
| False | True | GOOD | 0.835 | 0.819 | 0.827 | 0.980 |
| False | True | MEDIUM | 0.833 | 0.823 | 0.828 | 0.988 |
| False | True | LOW | 0.827 | 0.827 | 0.827 | 1.000 |
| True | False | HIGH | 0.848 | 0.811 | 0.829 | 0.957 |
| True | False | GOOD | 0.838 | 0.835 | 0.836 | 0.996 |
| True | False | MEDIUM | 0.835 | 0.835 | 0.835 | 1.000 |
| True | False | LOW | 0.835 | 0.835 | 0.835 | 1.000 |
| True | True | HIGH | 0.860 | 0.819 | 0.839 | 0.953 |
| True | True | GOOD | 0.860 | 0.846 | 0.853 | 0.984 |
| True | True | MEDIUM | 0.850 | 0.850 | 0.850 | 1.000 |
| True | True | LOW | 0.850 | 0.850 | 0.850 | 1.000 |

ZOOMA: status HTTP {200: 274}; permintaan {'cache': 274}; item dengan ID target (tanpa filter) 254/254, (filter ontologi) 254/254; sumber/keyakinan prediksi terpilih {'vbo|HIGH': 7, 'vbo|GOOD': 2, 'faang|HIGH': 46, 'uberon|HIGH': 157, 'hca|HIGH': 12, 'atlas|HIGH': 20, 'uberon|GOOD': 6}.

Diagnostik B5 tanpa anotasi sumber `faang` (konfigurasi beku, tidak disetel ulang): semua F1 0.821 (P 0.828, R 0.815, cakupan 0.984); non-Exact F1 0.441 (P 0.469, R 0.417, cakupan 0.889).

Diagnosis non-Exact (36): {'B4': {'non_exact_benar': 5, 'non_exact_salah': 2, 'non_exact_abstain': 29}, 'B5': {'non_exact_benar': 28, 'non_exact_salah': 4, 'non_exact_abstain': 4}}

## Kendala

- text2term 4.1.2 tidak terpasang utuh di Python 3.13: dependensi pin lama dilonggarkan, dua shim kompatibilitas, dan OBO dikonversi ke OWL (lihat docstring `text2term_b4.py`). n-gram TF-IDF tetap trigram (tidak dapat dikonfigurasi).
- Penyetelan B4/B5 memakai metrik yang sama dengan cascade (F1 dev) pada 254 item dengan 86% diselesaikan Exact, sehingga F1 keseluruhan dominan oleh item mudah; lihat himpunan non-Exact.
- ZOOMA memakai sumber kurasi (mis. FAANG/BioSamples) yang dapat memuat pasangan Silver yang sama: risiko sirkularitas terhadap Silver (label FAANG). Periksa sumber anotasi di atas sebelum menafsirkan B5 di test.
- Hasil ZOOMA bergantung pada layanan hidup dan datagenerasinya (`generatedDate` dalam respons); cache menjamin ulang identik, bukan kekekalan layanan.
