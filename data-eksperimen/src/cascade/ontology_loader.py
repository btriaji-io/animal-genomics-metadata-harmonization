"""Pemuat ontologi OBO (VBO, UBERON) dan penyusun himpunan kandidat per spesies (03 Bagian 1-2)."""
import re
from collections import defaultdict
from pathlib import Path

SYN_RE = re.compile(r'^synonym:\s+"((?:[^"\\]|\\.)*)"\s+(EXACT|NARROW|RELATED|BROAD)\b')
# akar kelas ras per spesies di VBO
VBO_ROOTS = {"sapi": "VBO:0400020", "babi": "VBO:0001199", "ayam": "VBO:0400010",
             "domba": "VBO:0400030", "kambing": "VBO:0400025", "kuda": "VBO:0000931"}
UBERON_ROOT = "UBERON:0001062"  # anatomical entity
# pembatas cabang sederhana: buang term yang ditandai present_in_taxon hanya fungi/tumbuhan
NON_VERTEBRATE_ONLY = {"NCBITaxon:4751", "NCBITaxon:33090"}


def _unesc(s):
    return s.replace('\\"', '"').replace("\\\\", "\\")


def parse_obo(path):
    """-> dict id -> {id,name,obsolete,synonyms[(text,scope)],xrefs[],is_a[],rels[(rel,target)],present_taxa[]}"""
    terms, cur = {}, None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line == "[Term]":
            cur = {"id": None, "name": "", "obsolete": False, "synonyms": [], "xrefs": [], "is_a": [], "rels": [], "present_taxa": []}
            continue
        if line.startswith("["):
            cur = None
            continue
        if cur is None or not line:
            continue
        if line.startswith("id: "):
            cur["id"] = line[4:].strip()
            terms[cur["id"]] = cur
        elif line.startswith("name: "):
            cur["name"] = line[6:].strip()
        elif line.startswith("is_obsolete: true"):
            cur["obsolete"] = True
        elif line.startswith("synonym: "):
            m = SYN_RE.match(line)
            if m:
                cur["synonyms"].append((_unesc(m.group(1)), m.group(2)))
        elif line.startswith("xref: "):
            cur["xrefs"].append(line[6:].split()[0])
        elif line.startswith("is_a: "):
            cur["is_a"].append(line[6:].split()[0])
        elif line.startswith("relationship: "):
            p = line[14:].split()
            if len(p) >= 2:
                cur["rels"].append((p[0], p[1]))
                if p[0] == "present_in_taxon":
                    cur["present_taxa"].append(p[1])
    return terms


def descendants(terms, root):
    kids = defaultdict(list)
    for t in terms.values():
        for p in t["is_a"]:
            kids[p].append(t["id"])
    seen, stack = {root}, [root]
    while stack:
        for c in kids[stack.pop()]:
            if c not in seen:
                seen.add(c)
                stack.append(c)
    return seen


def vbo_candidates(terms):
    """-> {species: [term,...]}. Ras = turunan akar kelas ras spesies; non-obsolete; BUKAN instans per negara
    (term dengan relationship VBO:0300020 'breed reported in geographic location' dikeluarkan)."""
    out = {}
    for sp, root in VBO_ROOTS.items():
        ids = descendants(terms, root) - {root}
        out[sp] = [terms[i] for i in sorted(ids) if i in terms and not terms[i]["obsolete"]
                   and not any(r == "VBO:0300020" for r, _ in terms[i]["rels"]) and i.startswith("VBO:")]
    return out


def uberon_candidates(terms):
    """Turunan is_a 'anatomical entity', non-obsolete, ber-ID UBERON, minus term hanya-fungi/tumbuhan."""
    ids = descendants(terms, UBERON_ROOT) - {UBERON_ROOT}
    res = []
    for i in sorted(ids):
        t = terms.get(i)
        if not t or t["obsolete"] or not i.startswith("UBERON:"):
            continue
        if t["present_taxa"] and set(t["present_taxa"]) <= NON_VERTEBRATE_ONLY:
            continue
        res.append(t)
    return res
