# Pedoman Anotasi Gold (pilot g1)

Berlaku untuk `gold_annotation_annotatorA.csv` dan `gold_annotation_annotatorB.csv` (isi baris identik, kolom keputusan kosong). Dibuat pada pilot (g1); anotator belum ditentukan. Metode induk: `03-metode-eksperimen.md` Bagian 4.3.

## 1. Tugas

Untuk setiap baris (`raw_text` = nilai teks bebas dari sampel ENA non-FAANG, sudah huruf kecil dan trim; `species`; `attribute` = `breed` atau `tissue`), tentukan satu hal:

- **ID ontologi** yang paling tepat, ditulis di kolom `annotator_id_choice` (format `VBO:0000239` atau `UBERON:0002107`), atau
- **UNMAPPABLE**: kolom `annotator_id_choice` dikosongkan dan kolom `unmappable` diisi `1`.

Satu baris tidak boleh punya keduanya. Kolom `note` bebas (alasan singkat, kasus ragu). Jangan mengubah kolom lain.

## 2. Kandidat

`cand1..cand3` adalah tiga kandidat teratas dari pencarian OLS4 (bukan hasil sistem yang dievaluasi). Kandidat hanya bantuan:

- Anda **boleh dan didorong** mengisi ID di luar top-3 bila lebih tepat. Cari sendiri di OLS4 (`https://www.ebi.ac.uk/ols4/`, ontologi VBO atau UBERON) atau pada berkas ontologi terkunci.
- Kandidat kosong atau salah tidak berarti istilahnya UNMAPPABLE.
- Urutan kandidat bukan tanda kebenaran. Frekuensi ID di luar top-3 dilaporkan sebagai ukuran bias kandidat.

Ontologi terkunci: VBO rilis 2026-11-17 dan UBERON rilis 2026-11-05 (`experiment-data/config/versions_pilot_g1.yaml`). Gunakan hanya ID yang ada (tidak obsolete) pada rilis itu.

## 3. Definisi ID vs UNMAPPABLE

- **ID**: teks, setelah dibaca dengan akal sehat dan konteks `species`, menunjuk satu konsep di ontologi, walau ejaan, singkatan, atau bahasa berbeda dari label ontologi.
- **UNMAPPABLE**, bila salah satu berlaku:
  1. Teks bukan ras/jaringan (ID sampel, kode lab, nama proyek, teks tidak bermakna seperti `ly9`, `06436m - ear sample` tanpa konsep jaringan yang jelas).
  2. Teks memuat beberapa konsep berbeda yang tidak bisa diwakili satu ID (mis. daftar beberapa jaringan `nasal turbinate, soft palate, and trachea`).
  3. Konsep jelas tetapi tidak ada padanan yang cukup spesifik/benar di ontologi, dan induk yang ada akan menghilangkan makna utama.
  4. Terlalu ambigu setelah usaha wajar (catat alasan di `note`).
- Jangan memakai ID induk terlalu umum hanya agar tidak UNMAPPABLE.

## 4. Aturan ras (`attribute = breed`, ontologi VBO)

1. ID harus VBO dari kelas ras **spesies yang sama** dengan kolom `species` (sapi = Cattle breed, babi = Pig breed, ayam = Chicken breed, domba = Sheep breed, kambing = Goat breed, kuda = Horse breed). ID ras spesies lain = salah.
2. Pilih istilah ras global (mis. `Holstein`), **bukan** varian per negara (mis. `... , Angola (Pig)`). Varian per negara tidak ada pada kandidat.
3. Persilangan (`crossbreed`, `F1`, `hybrid`) atau campuran: pilih ID kelas yang menyatakannya bila ada (mis. `Cattle crossbreed`); bila hanya nama dua ras terpisah, UNMAPPABLE (catat).
4. Garis/line komersial dan strain (mis. `Hy-Line`, `Ross 308`, `Landrace x Duroc` komersial): beri ID bila VBO memuatnya sebagai ras atau sinonim; jika tidak ada, UNMAPPABLE. Jangan memetakan garis komersial ke ras induknya hanya karena mirip.
5. Ambiguitas: bila satu nama menunjuk beberapa ras berbeda pada spesies yang sama (nama dipakai ganda), pilih yang paling umum dan tulis alasan di `note`; bila tidak ada dasar memilih, UNMAPPABLE.
6. Nama spesies saja (`cattle`, `pig`, `chicken`), `unknown`, `mixed`, `commercial`: UNMAPPABLE.
7. Subspesies atau nama ilmiah (`sus scrofa domesticus`) bukan ras: UNMAPPABLE.
8. Salah ketik jelas (`holsten`) tetap diberi ID bila konsepnya yakin.

## 5. Aturan jaringan (`attribute = tissue`, ontologi UBERON)

1. Pilih UBERON **paling spesifik yang didukung teks**. Teks `longissimus dorsi muscle` dipetakan ke `longissimus dorsi`, bukan `muscle organ`. Jangan lebih spesifik daripada teks (jangan menebak sisi kiri/kanan, lokasi, atau tahap perkembangan yang tidak tertulis).
2. **Jangan memakai ID BTO** atau ontologi lain (CL, FMA, dll.); hanya `UBERON:`.
3. Jenis sel, cairan, atau produk (mis. `blood`, `milk`, `semen`, `oocyte`): beri UBERON bila ada padanan wajar (`blood`, `milk`, `semen`); jenis sel murni tanpa padanan UBERON = UNMAPPABLE.
4. Teks memuat beberapa jaringan sekaligus atau bukan jaringan (kondisi penyakit, perlakuan, ID sampel): UNMAPPABLE.
5. Teks organisme utuh (`whole organism`, `whole body`, `embryo`): beri ID UBERON padanannya bila ada; bila hanya tahap perkembangan, UNMAPPABLE.
6. Kata spesies atau `tissue` pada teks diabaikan saat menentukan konsep.

## 6. Prosedur dan independensi

- Anotator A dan B bekerja **independen**: tidak berdiskusi, tidak melihat berkas lawan, tidak memakai keluaran sistem cascade/LLM sebagai acuan.
- Catat kasus ragu di `note`; jangan menghapus baris.
- Setelah keduanya selesai: hitung Cohen's kappa (`sklearn.metrics.cohen_kappa_score`) pada (a) keputusan ID vs UNMAPPABLE dan (b) kesamaan ID pada baris yang keduanya beri ID. **Usulan kriteria: kappa >= 0,61 memadai** (`lit:mchugh-2012`, `lit:artstein-2008`: tidak ada ambang tunggal baku; menunggu konfirmasi peneliti). Di bawah itu, pedoman direvisi dan 50 istilah dianotasi ulang sebelum konsensus.
- Ketidaksepakatan diselesaikan lewat konsensus kedua anotator; jumlah ketidaksepakatan dicatat. Hasil akhir disimpan sebagai `gold_final.csv`.

## 7. Audit Exact (`exact_audit_template.csv`, satu anotator)

Untuk tiap baris, nilai apakah `exact_id` (cocok persis setelah normalisasi) benar bagi `raw_text` pada `species` dan aturan di atas. Isi `judgement` dengan `correct`, `incorrect`, atau `unsure`; alasan di `note`. Istilah audit (lolos Exact) tidak beririsan dengan istilah Gold (gagal Exact) menurut konstruksi.
