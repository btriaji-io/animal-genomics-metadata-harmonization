# Pilot (f): ketersediaan pool ENA non-FAANG

Tanggal unduh: 2026-12-01. Dibangkitkan oleh `experiment-data/src/pilot/pilot_f_ena_pool.py` (`--offline` membaca `raw/`). Provenans: `experiment-data/config/versions_pilot_f.yaml`.

## Metode
- Snapshot ENA Portal API `result=sample`, `tax_tree(<taxid>)`, enam spesies (taxid diverifikasi lewat ENA Taxonomy REST).
- FAANG dikeluarkan dengan anti-join DuckDB (ENA - FAANG) pada `sample_accession` terhadap BioSample ID dari FAANG Data Portal API (indeks `organism` dan `specimen`).
- Normalisasi: trim + lowercase. Placeholder (daftar di JSON) dihitung terpisah, tidak dibuang diam-diam.
- Field `breed` TIDAK ada di ENA Portal API (`returnFields?result=sample`; `fields=breed` ditolak). Sumber `breed` = BioSamples API massal (keputusan peneliti 2026-12-01): `https://www.ebi.ac.uk/biosamples/samples`, `applyCurations=false` (teks mentah pengirim), `size=200` (maks; 1000 ditolak HTTP 400), paginasi cursor, kunci atribut `breed` dan `Breed` (filter `attr:` case-sensitive; `BREED`, `breed name` tidak ada hasil), nama organisme = 21 nilai `scientific_name` pada snapshot ENA. Spesies final ditentukan oleh JOIN `sample_accession` ke snapshot ENA, bukan nama organisme.
- `applyCurations=false` diverifikasi dihormati: pada 200 sampel sapi yang sama, 17 sampel berbeda antara mode curated dan raw (kurasi menambah `ontologyTerms` LBO dan kunci duplikat berhuruf kecil/bawah-garis); teks breed identik.
- Pool resmi = non-FAANG dengan `breed` (BioSamples) ATAU `tissue_type` (ENA) terisi setelah trim. Proxy `sub_species|strain|cultivar|variety` hanya kolom informasi.

## Gerbang

- RESMI_breed_atau_tissue_tanpa_placeholder: 243,137 -> LOLOS: total pool >= 50.000 -> kurva skala sesuai rencana
- RESMI_breed_atau_tissue_dengan_placeholder: 244,179 -> LOLOS: total pool >= 50.000 -> kurva skala sesuai rencana
- non_faang_tanpa_filter_atribut: 499,714

Per spesies >= 50.000 (informasi) tanpa placeholder: {'sapi': False, 'babi': True, 'ayam': True, 'domba': False, 'kambing': False, 'kuda': False}; dengan placeholder: {'sapi': False, 'babi': True, 'ayam': True, 'domba': False, 'kambing': False, 'kuda': False}.

## Tabel per spesies

| Metrik | sapi | babi | ayam | domba | kambing | kuda | TOTAL |
|---|---|---|---|---|---|---|---|
| semua_ena | 178,385 | 142,906 | 132,262 | 63,665 | 36,449 | 24,425 | 578,092 |
| faang_terbuang | 22,588 | 21,588 | 16,841 | 8,433 | 4,913 | 4,015 | 78,378 |
| non_faang | 155,797 | 121,318 | 115,421 | 55,232 | 31,536 | 20,410 | 499,714 |
| datahub_dcc_faang_total | 803 | 2,642 | 1,316 | 652 | 81 | 163 | 5,657 |
| faang_via_datahub_saja_dikeluarkan | 211 | 72 | 114 | 0 | 0 | 37 | 434 |
| tissue_terisi_termasuk_placeholder | 38,790 | 71,754 | 69,151 | 37,246 | 15,681 | 5,968 | 238,590 |
| tissue_placeholder | 207 | 202 | 787 | 62 | 55 | 20 | 1,333 |
| tissue_bermakna_tanpa_placeholder | 38,583 | 71,552 | 68,364 | 37,184 | 15,626 | 5,948 | 237,257 |
| proxy_breed_terisi_termasuk_placeholder | 11,165 | 21,450 | 30,972 | 8,060 | 13,961 | 544 | 86,152 |
| proxy_breed_placeholder_any | 2,662 | 7,145 | 5,411 | 3,646 | 2,016 | 56 | 20,936 |
| proxy_breed_bermakna | 9,041 | 14,556 | 25,851 | 5,997 | 11,967 | 488 | 67,900 |
| breed_terisi_termasuk_placeholder | 28,452 | 40,091 | 51,385 | 21,158 | 11,318 | 4,470 | 156,874 |
| breed_placeholder | 2,491 | 6,788 | 4,891 | 1,632 | 1,384 | 233 | 17,419 |
| breed_bermakna_tanpa_placeholder | 25,961 | 33,303 | 46,494 | 19,526 | 9,934 | 4,237 | 139,455 |
| POOL_breed_atau_tissue_dengan_placeholder | 41,190 | 72,697 | 70,348 | 37,704 | 15,745 | 6,495 | 244,179 |
| POOL_breed_atau_tissue_tanpa_placeholder | 41,116 | 72,486 | 69,717 | 37,668 | 15,690 | 6,460 | 243,137 |
| pool_breed_saja_tanpa_placeholder | 2,533 | 934 | 1,353 | 484 | 64 | 512 | 5,880 |
| pool_tissue_saja_tanpa_placeholder | 15,155 | 39,183 | 23,223 | 18,142 | 5,756 | 2,223 | 103,682 |
| pool_breed_dan_tissue_tanpa_placeholder | 23,428 | 32,369 | 45,141 | 19,042 | 9,870 | 3,725 | 133,575 |
| info_proxy_tambahan_tanpa_placeholder | 4,593 | 6,665 | 6,948 | 1,036 | 10,127 | 105 | 29,474 |
| unik_breed_norm_bermakna | 1,693 | 1,239 | 1,994 | 611 | 1,016 | 219 | 6,676 |
| faang_breed_terisi_bermakna | 11,715 | 8,495 | 5,859 | 3,659 | 2,095 | 1,936 | 33,759 |
| faang_breed_placeholder | 18 | 7 | 1 | 17 | 15 | 22 | 80 |
| terisi_bermakna_sub_species | 425 | 1,892 | 2,795 | 33 | 0 | 0 | 5,145 |
| terisi_bermakna_strain | 8,005 | 12,375 | 12,806 | 3,746 | 11,756 | 438 | 49,126 |
| terisi_bermakna_cultivar | 1,334 | 1,459 | 9,529 | 2,218 | 397 | 179 | 15,116 |
| terisi_bermakna_variety | 0 | 0 | 1,187 | 337 | 55 | 0 | 1,579 |
| unik_tissue_norm_bermakna | 1,510 | 2,454 | 1,639 | 880 | 554 | 346 | 6,134 |
| unik_proxy_breed_gabungan | 718 | 1,608 | 824 | 877 | 7,712 | 88 | 11,695 |

## FAANG

- id_organism_unik: 4237
- id_specimen_unik: 77573
- id_faang_unik_gabungan: 81810
- cocok_ke_ena_enam_spesies: 77944
- cocok_organism: 3322
- cocok_specimen: 74622
- cocok_via_secondary_accession_tambahan_diagnostik: 0
- catatan: anti-join pada sample_accession; cocok_via_secondary hanya diagnostik, TIDAK dikeluarkan dari pool

## BioSamples breed

- biosamples_accession_unik_total: 192945
- biosamples_cocok_ke_ena_enam_spesies: 191257
- biosamples_tidak_cocok_ke_ena: 1688
- biosamples_tidak_cocok_organism_mentah_top10: [['[Sus scrofa]', 737], ['[Ovis aries]', 324], ['[Bos taurus]', 306], ['[Gallus gallus]', 195], ['[Capra hircus]', 110], ['[Equus caballus]', 16]]
- akun_kunci_breed_huruf_kecil: 192846
- akun_kunci_Breed_kapital: 99
- akun_kedua_kunci: 0
- akun_hanya_Breed_kapital: 99
- baris_mentah_tanpa_dedup: 192945
- pasangan_accession_kunci_unik: 192945
- duplikat_baris_dibuang: 0
- faang_cocok_ena_total: 77944

## Top 10 breed BioSamples (TOTAL)

- ail: 8,813
- holstein: 5,743
- white plymouth rock: 4,915
- hu sheep: 4,386
- duroc: 3,406
- rhode island red: 3,079
- virginia lines: 2,667
- sheep: 2,366
- small-tailed_han: 1,935
- white leghorn: 1,929

## Top 10 tissue bermakna (TOTAL)

- blood: 58,269
- tail: 16,889
- liver: 9,666
- ear biopsy: 6,358
- ear: 6,103
- whole blood: 5,621
- feces: 4,883
- muscle: 4,716
- basilar papilla: 3,831
- white blood cells: 2,988

## Top 10 proxy breed (TOTAL)

- ail: 8,687
- gallus: 2,717
- domesticus: 1,686
- gut microbiota: 1,565
- holstein: 1,316
- largewhitemeishan: 1,062
- chicken: 952
- holstein friesian: 892
- black tibetan sheep: 852
- baicheng-you chicken: 844

Top 10 per spesies dan placeholder per nilai: lihat `pilot_f.json`.

## Batasan
- Breed berasal dari teks bebas pengirim BioSamples; kunci selain `breed`/`Breed` tidak ditarik. Cakupan breed pada sampel FAANG adalah informasi untuk pilot (b), bukan keputusan gerbang (b).
- Proxy sub_species/strain/cultivar/variety bukan breed; hanya informasi.
- Penanda FAANG utama = BioSample ID dari FAANG Data Portal; sampel `datahub=dcc_faang` yang tidak ada di daftar FAANG dilaporkan terpisah dan tetap di pool.
- `tax_tree` mencakup subtakson; hitungan ENA berubah seiring waktu (snapshot 2026-12-01).
- Placeholder dikenali lewat daftar tetap (exact match setelah trim+lowercase); varian lain terhitung nilai bermakna.
