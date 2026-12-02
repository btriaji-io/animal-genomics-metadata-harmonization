"""Tahap Fuzzy (03 Bagian 2 butir 2) dan pembangkit kandidat top-k untuk LLM (butir 3).
Skor = rapidfuzz fuzz.WRatio pada string ternormalisasi (cascade/normalize.py), skor ID = maksimum atas bentuknya.
Penerimaan memakai indeks label + sinonim EXACT; kandidat LLM memakai indeks semua lingkup sinonim (keputusan g2)."""
from rapidfuzz import fuzz, process
from .normalize import normalize

ACCEPT_SCOPES = ("EXACT",)
ALL_SCOPES = ("EXACT", "NARROW", "RELATED", "BROAD")


class FuzzyMatcher:
    def __init__(self, terms, attribute, species=None):
        self.attribute, self.species = attribute, species
        self.label = {t["id"]: t["name"] for t in terms}
        self.acc_forms, self.acc_ids = self._index(terms, ACCEPT_SCOPES)
        self.all_forms, self.all_ids = self._index(terms, ALL_SCOPES)

    def _index(self, terms, scopes):
        seen, forms, ids = set(), [], []
        for t in terms:
            for text in [t["name"]] + [s for s, sc in t["synonyms"] if sc in scopes]:
                k = normalize(text, self.attribute, self.species)
                if k and (k, t["id"]) not in seen:
                    seen.add((k, t["id"]))
                    forms.append(k)
                    ids.append(t["id"])
        return forms, ids

    @staticmethod
    def _best_per_id(hits, ids):
        best = {}
        for _form, score, idx in hits:
            i = ids[idx]
            if i not in best or score > best[i]:
                best[i] = score
        return sorted(best.items(), key=lambda x: (-x[1], x[0]))

    def _rank(self, raw, forms, ids, need):
        q = normalize(raw, self.attribute, self.species)
        if not q:
            return []
        limit = min(len(forms), max(need * 8, 50))
        while True:
            hits = process.extract(q, forms, scorer=fuzz.WRatio, limit=limit)
            ranked = self._best_per_id(hits, ids)
            if len(ranked) >= need or limit >= len(forms):
                return ranked
            limit = min(len(forms), limit * 4)

    def top2(self, raw):
        """-> (id1, s1, s2) untuk penerimaan; s2 = 0 bila hanya satu kandidat; id1 None bila kosong."""
        r = self._rank(raw, self.acc_forms, self.acc_ids, 2)
        if not r:
            return None, 0.0, 0.0
        return r[0][0], r[0][1], (r[1][1] if len(r) > 1 else 0.0)

    def topk(self, raw, k):
        """-> [(id, label, skor)] urut skor turun, ID unik."""
        r = self._rank(raw, self.all_forms, self.all_ids, k)[:k]
        return [(i, self.label[i], s) for i, s in r]
