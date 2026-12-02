"""Baseline B4: text2term lokal (03 Bagian 5; lit:goncalves-2024). Versi pip dikunci 4.1.2 (versi paper).
Kandidat = himpunan kandidat cascade yang SAMA (VBO per spesies, UBERON anatomical entity) agar perbandingan adil;
ontologi berasal dari berkas OBO terkunci yang sama dengan cascade.

Catatan kompatibilitas (deviasi lingkungan, bukan perilaku algoritma):
1. text2term 4.1.2 membaca OWL/RDF-XML lewat Owlready2, bukan OBO. Berkas OBO terkunci diubah apa adanya (id, label, sinonim)
   menjadi OWL/RDF-XML turunan (processed/baselines_work/*.owl) oleh `obo_to_owl`; tidak ada versi ontologi lain.
2. text2term 4.1.2 menuntut sparse-dot-topn 0.3.x (`awesome_cossim_topn`) dan rapidfuzz 2.x (`string_metric`); keduanya tidak punya
   wheel Python 3.13. Dipasang sparse-dot-topn 1.2.1 + rapidfuzz 3.14.6 dengan shim setara: top-n per baris urut skor turun dengan
   lower_bound; skor string_metric = 100 * kesamaan ternormalisasi seperti rapidfuzz 2.x.
3. n-gram TF-IDF text2term 4.1.2 tetap (char_wb, n=3), tidak dapat dikonfigurasi; top-n internal tfidf = 50; prediksi = peringkat 1.
Sinonim yang dipakai text2term = label + sinonim EXACT (bawaan)."""
import logging
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
import scipy.sparse as sp


def _install_shims():
    import sparse_dot_topn as ct
    if not hasattr(ct, "awesome_cossim_topn"):
        def awesome_cossim_topn(A, B, ntop, lower_bound=0, **kw):
            C = (A @ B).tocsr()
            rows, cols, vals = [], [], []
            for i in range(C.shape[0]):
                s, e = C.indptr[i], C.indptr[i + 1]
                d, c = C.data[s:e], C.indices[s:e]
                m = d >= lower_bound
                d, c = d[m], c[m]
                o = np.argsort(-d, kind="stable")[:ntop]
                rows += [i] * len(o)
                cols += list(c[o])
                vals += list(d[o])
            return sp.csr_matrix((vals, (rows, cols)), shape=C.shape)
        ct.awesome_cossim_topn = awesome_cossim_topn
    import rapidfuzz
    if not hasattr(rapidfuzz, "string_metric"):
        from types import SimpleNamespace
        from rapidfuzz.distance import Levenshtein, Jaro, JaroWinkler
        rapidfuzz.string_metric = SimpleNamespace(
            normalized_levenshtein=lambda a, b, **k: 100 * Levenshtein.normalized_similarity(a, b),
            jaro_similarity=lambda a, b, **k: 100 * Jaro.similarity(a, b),
            jaro_winkler_similarity=lambda a, b, **k: 100 * JaroWinkler.similarity(a, b))


_install_shims()
import text2term  # noqa: E402
from text2term import Mapper  # noqa: E402

logging.getLogger("text2term").setLevel(logging.WARNING)
MAPPERS = ["tfidf", "levenshtein", "jarowinkler", "jaro", "indel", "fuzzy"]   # tanpa jaccard/zooma/bioportal/BERT
NS = "http://purl.obolibrary.org/obo/"


def _iri(i):
    return NS + i.replace(":", "_")


def obo_to_owl(terms, path):
    """terms = daftar dict dari cascade.ontology_loader (id,name,synonyms). Tulis OWL/RDF-XML minimal."""
    out = ['<?xml version="1.0"?>',
           '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:owl="http://www.w3.org/2002/07/owl#" '
           'xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#" xmlns:oboInOwl="http://www.geneontology.org/formats/oboInOwl#">',
           '<owl:Ontology rdf:about="http://example.org/baselines/candidates"/>',
           '<owl:AnnotationProperty rdf:about="http://www.geneontology.org/formats/oboInOwl#hasExactSynonym"/>',
           '<owl:AnnotationProperty rdf:about="http://www.geneontology.org/formats/oboInOwl#hasRelatedSynonym"/>',
           '<owl:AnnotationProperty rdf:about="http://www.geneontology.org/formats/oboInOwl#hasBroadSynonym"/>']
    prop = {"EXACT": "hasExactSynonym", "NARROW": "hasRelatedSynonym", "RELATED": "hasRelatedSynonym", "BROAD": "hasBroadSynonym"}
    for t in terms:
        out.append(f'<owl:Class rdf:about="{_iri(t["id"])}"><rdfs:label>{escape(t["name"])}</rdfs:label>')
        for text, sc in t["synonyms"]:
            out.append(f'<oboInOwl:{prop[sc]}>{escape(text)}</oboInOwl:{prop[sc]}>')
        out.append("</owl:Class>")
    out.append("</rdf:RDF>")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(out), encoding="utf-8")


def _curie(iri):
    return iri.rsplit("/", 1)[-1].replace("_", ":", 1)


def run_mapper(raw_terms, owl_path, mapper):
    """-> {raw: (id|None, skor)} peringkat-1 tanpa ambang (min_score=0); ambang diterapkan luring."""
    raw_terms = sorted(set(raw_terms))
    df = text2term.map_terms(raw_terms, str(owl_path), max_mappings=1, min_score=0.0, mapper=Mapper(mapper),
                             incl_unmapped=True, excl_deprecated=False)
    res = {r: (None, 0.0) for r in raw_terms}
    for _, row in df.iterrows():
        iri = row["Mapped Term IRI"]
        if isinstance(iri, str) and row["Source Term"] in res and res[row["Source Term"]][0] is None:
            res[row["Source Term"]] = (_curie(iri), float(row["Mapping Score"]))
    return res


def versions():
    import importlib.metadata as m
    return {p: m.version(p) for p in ("text2term", "owlready2", "sparse-dot-topn", "rapidfuzz", "scikit-learn", "numpy",
                                      "pandas", "scipy", "nltk", "gensim", "bioregistry")}
