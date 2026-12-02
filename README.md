# Cost-Aware LLM Cascade for Livestock Genomic Metadata Harmonization

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24751747.svg)](https://doi.org/10.5281/zenodo.24751747)

Artifacts for the paper *Cost-Aware LLM Cascade for Harmonizing Sample Metadata into a
Knowledge Graph: A Stage-wise Ablation on Livestock Genomic Records*. An Exact → Fuzzy → LLM cascade maps
free-text sample metadata (FAANG/BioSamples, ENA, AnimalQTLdb) to ontology terms (UBERON, VBO)
and links them in a knowledge graph (LadybugDB/Cypher).

Frozen configuration: `T=98, M=0, k=5`, prompt P1, `qwen/qwen3-32b`, temperature 0.

## Contents
| Path | What |
|---|---|
| `experiment-data/src/` | code: `cascade/`, `baselines/`, `main/`, `scale/`, `figures/`, and the three `pilot/` scripts that build the Silver split and freeze the configuration |
| `experiment-data/config/cascade_frozen.yaml` | frozen configuration and prompt P1 (with SHA-256) |
| `experiment-data/config/versions_*.yaml`, `requirements_*.lock` | run provenance and pinned dependencies |
| `experiment-data/processed/silver/` | Silver pair lists (`silver_dev.csv`, sealed test split) |
| `experiment-data/raw/openrouter/main_replay_cache.jsonl` | cached LLM responses for offline replay |
| `experiment-data/processed/main_*`, `review_sensitivity.json` | outputs behind the reported results |

## Reproduce
Python 3.13.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r experiment-data/config/requirements_pilot_c.lock
pip install -r experiment-data/config/requirements_baselines.lock   # baselines only
```

Source data (BioSamples, ENA, AnimalQTLdb, UBERON and VBO OBO files) are not redistributed;
download them from the original providers into `experiment-data/raw/` (exact releases and dates
are recorded in `config/versions_*.yaml`). Live LLM calls need `OPENROUTER_API_KEY`; without it,
replay from `main_replay_cache.jsonl`.

Entry points: `src/main/run_main_silver.py`, `run_main_gold_unlabeled.py`,
`run_main_kg_linkage.py`, `run_main_b45_test.py`, `src/scale/run_scale_curve.py`,
`src/figures/make_figures.py`.

## License and citation
Code: MIT. Derived data: CC BY 4.0 (see `LICENSE`). Upstream data keep their own licenses.
Cite via `CITATION.cff`.
