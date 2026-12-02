# Pilot (a)+(d): AnimalQTLdb lewat FAANGMine

## Metode
InterMine PathQuery ke `https://faangmine.rnet.missouri.edu/faangmine/service` (rilis 1.4), kelas QTL per organisme, join OUTER ke VT/LPT/CMO.
Cakupan = QTL unik dengan ID valid (regex `^(VT|LPT|CMO):\d{7}$`) / QTL unik. Breed: satu nilai per QTL.

## Angka (per spesies)

| Spesies | QTL | VT % | LPT % | CMO % | VT atau LPT % | trait unik | breed terisi | breed raw unik | token unik | multi-nilai |
|---|---|---|---|---|---|---|---|---|---|---|
| BT | 177544 | 81.75 | 45.86 | 47.96 | 89.83 | 521 | 175111 | 130 | 80 | 22519 |
| SS | 50555 | 70.16 | 26.33 | 52.75 | 93.07 | 391 | 48688 | 85 | 43 | 21509 |
| GG | 27242 | 86.37 | 7.93 | 59.77 | 93.16 | 205 | 5062 | 18 | 13 | 727 |
| OA | 6660 | 78.03 | 17.99 | 83.74 | 86.47 | 131 | 3104 | 73 | 70 | 549 |
| EC | 2335 | 56.83 | 0.73 | 80.47 | 56.83 | 61 | 2282 | 48 | 60 | 553 |
| CH | 1631 | 83.57 | 20.54 | 63.09 | 87.68 | 75 | 657 | 12 | 10 | 207 |

## Hasil gerbang
- (a) LOLOS: ID VT/LPT ada per QTL -> Trait.scheme = VT/LPT (QTL tanpa ID tetap dicatat dengan label trait)
- (d) TEKS BEBAS: tanpa ID ontologi, daftar koma dan varian kapitalisasi -> harmonisasi dengan cascade terkunci (dev dibekukan)

## Batasan
Salinan sekunder AnimalQTLdb di FAANGMine, bukan unduhan langsung animalgenome.org; versi rilis AnimalQTLdb mengikuti `faangmine_meta.json`. Snapshot API dapat berubah; TSV mentah disimpan dengan sha256.
