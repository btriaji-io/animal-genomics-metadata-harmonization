"""Normalisasi deterministik tahap Exact/Rule (03 Bagian 2 butir 1). DIBEKUKAN pada pilot g1.
Urutan: NFKC -> lowercase -> tanda baca (semua karakter non huruf/angka) menjadi spasi -> rapikan spasi/trim
-> tabel singkatan (token penuh; kosong pada v1) -> hapus token umum (generik atribut + nama umum spesies yang sama).
Normalisasi yang sama dipakai pada teks mentah DAN label/sinonim ontologi (simetris).
Hasil kosong berarti tidak ada kunci pencocokan (tidak pernah dicocokkan)."""
import json
import re
import unicodedata
from pathlib import Path

ABBR_PATH = Path(__file__).with_name("abbreviations_v1.json")

# token umum per atribut (berlaku untuk semua spesies)
GENERIC = {
    "breed": {"breed", "breeds"},
    "tissue": {"tissue", "tissues"},
}
# nama umum per spesies (kunci = nama spesies proyek); dihapus hanya untuk spesies itu
SPECIES_TOKENS = {
    "sapi": {"cattle", "cow", "cows", "bovine", "bos", "taurus"},
    "babi": {"pig", "pigs", "swine", "porcine", "sus", "scrofa"},
    "ayam": {"chicken", "chickens", "fowl", "gallus"},
    "domba": {"sheep", "ovine", "ovis", "aries"},
    "kambing": {"goat", "goats", "caprine", "capra", "hircus"},
    "kuda": {"horse", "horses", "equine", "equus", "caballus"},
}
_PUNCT = re.compile(r"[^\w]|_", re.UNICODE)


def load_abbr():
    return json.loads(ABBR_PATH.read_text(encoding="utf-8"))["entri"]


_ABBR = load_abbr()


def basic(text):
    """NFKC + lowercase + tanda baca -> spasi + rapikan spasi."""
    s = unicodedata.normalize("NFKC", text or "").lower()
    s = _PUNCT.sub(" ", s)
    return " ".join(s.split())


def normalize(text, attribute, species=None):
    """attribute: 'breed' | 'tissue'; species: nama proyek (mis. 'sapi') atau None (hanya token generik)."""
    toks = basic(text).split()
    toks = [_ABBR.get(t, t) for t in toks]
    drop = set(GENERIC.get(attribute, ()))
    if species:
        drop |= SPECIES_TOKENS.get(species, set())
    return " ".join(t for t in toks if t not in drop)
