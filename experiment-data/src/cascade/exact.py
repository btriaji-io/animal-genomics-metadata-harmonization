"""Tahap Exact/Rule (03 Bagian 2 butir 1) dan 'Exact murni' (tanpa normalisasi).
Pilihan sinonim (didokumentasikan): label + sinonim berlingkup EXACT saja (default SCOPES_DEFAULT).
NARROW/RELATED/BROAD tidak dipakai di tahap Exact (berisiko beda granularitas); tersedia lewat parameter `scopes`
hanya untuk analisis sensitivitas.
Ambigu: kunci ternormalisasi menunjuk >1 ID berbeda -> status 'ambiguous', TIDAK dianggap lolos Exact."""
from collections import defaultdict
from .normalize import normalize

SCOPES_DEFAULT = ("EXACT",)


def _forms(term, scopes):
    out = [(term["name"], "label")]
    out += [(t, "syn_" + sc.lower()) for t, sc in term["synonyms"] if sc in scopes]
    return out


class ExactMatcher:
    def __init__(self, terms, attribute, species=None, scopes=SCOPES_DEFAULT):
        self.attribute, self.species, self.scopes = attribute, species, tuple(scopes)
        self.norm_idx = defaultdict(dict)   # kunci ternormalisasi -> {id: jenis}
        self.pure_idx = defaultdict(dict)   # string persis -> {id: jenis}
        self.label = {t["id"]: t["name"] for t in terms}
        for t in terms:
            for text, kind in _forms(t, self.scopes):
                self.pure_idx[text].setdefault(t["id"], kind)
                k = normalize(text, attribute, species)
                if k:
                    self.norm_idx[k].setdefault(t["id"], kind)

    def match(self, raw):
        """-> (status, ids, via): status in {'match','ambiguous','none'}; via = jenis (label/syn_*) bila match"""
        k = normalize(raw, self.attribute, self.species)
        hit = self.norm_idx.get(k) if k else None
        if not hit:
            return "none", [], None
        if len(hit) > 1:
            return "ambiguous", sorted(hit), None
        ((i, kind),) = hit.items()
        return "match", [i], kind

    def match_pure(self, raw):
        """Exact murni: string identik (tanpa trim/lowercase/dll.) dengan label atau sinonim."""
        hit = self.pure_idx.get(raw)
        if not hit:
            return "none", []
        return ("match", list(hit)) if len(hit) == 1 else ("ambiguous", sorted(hit))
