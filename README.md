# Consistency Certificates

[![IEEE Access 2026](https://img.shields.io/badge/IEEE%20Access-2026-00629B.svg)](https://doi.org/10.1109/ACCESS.2026.3768365)
[![IEEE Xplore](https://img.shields.io/badge/IEEE%20Xplore-11868065-00629B.svg)](https://ieeexplore.ieee.org/document/11868065/)
[![DOI](https://img.shields.io/badge/DOI-10.1109%2FACCESS.2026.3768365-blue.svg)](https://doi.org/10.1109/ACCESS.2026.3768365)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Offline Reproducible](https://img.shields.io/badge/Offline%20Reproducible-17%2F17%20checks-brightgreen.svg)](#reproduce)

**Gold-free error lower bounds for black-box large language model information extraction, conditional on valid constraints.**

Official code, cached black-box LLM extractions, and offline reproduction pipeline for the *IEEE Access* (2026) Open Access paper:

> **Consistency Certificates: Gold-Free Error Bounds Under Valid Constraints for Black-Box Large Language Model Information Extraction**  
> Dongdong Guo and Jiaxuan Li — *IEEE Access*, 2026  
> **DOI:** [10.1109/ACCESS.2026.3768365](https://doi.org/10.1109/ACCESS.2026.3768365) · **IEEE Xplore:** [ieeexplore.ieee.org/document/11868065](https://ieeexplore.ieee.org/document/11868065/) · **Code:** [github.com/lijiajia3/consistency-certificates](https://github.com/lijiajia3/consistency-certificates) · **[How to Cite](#citation)**

Every table, confidence interval, and figure in the paper reproduces offline from the released cached extractions (`python3 code/reproduce_all.py`, 17/17 checks passing); no API key is required.

### 30-second Quickstart

```bash
git clone https://github.com/lijiajia3/consistency-certificates.git
cd consistency-certificates
pip install -r requirements.txt

# 1. Audit any single black-box JSON extraction (no gold labels, no API call)
python3 code/audit_output.py result/extractions/deepseek-ai__DeepSeek-V3/0000.json

# 2. Reproduce every number, control, bootstrap CI, and figure offline (17/17 checks)
python3 code/reproduce_all.py
```

A *consistency certificate* audits a black-box extractor's own output. When the output violates a
hard type-signature constraint (for example, a `date-of-birth` relation whose head is not a person),
it is internally self-contradictory, so **at least one extracted item must be wrong if the constraint
is valid**. Each violation is a hyperedge containing the emitted items that cannot all be correct. The
maximum number of vertex-disjoint conflict hyperedges gives a **conditional lower bound** on the
number of errors, computed from a **single decode with no gold reference**. The packing–hitting-set inequality is a classical
result from database repair and consistent query answering; the contribution here is its operational transfer to
black-box, document-level LLM information extraction, plus a multi-model, multi-source empirical
characterization of what it can and cannot certify.

## How it works

![Consistency-certificate workflow from black-box extraction to a conditional error lower bound](result/figs/F1_concept.png)

*Figure 1: A single black-box decode is checked against hard constraints; under valid constraints,
disjoint hyperedge packing turns the resulting violations into a conditional, gold-free error floor.*

1. **Extract.** A black-box LLM is prompted (JSON mode, temperature 0) to emit typed entities and
   relations from a document using one decode and output text only.
2. **Check.** Each emitted relation is checked against the *hard type-signature* its relation admits
   (e.g. `located-in` requires a `LOC`/`ORG` head). A violation is internally self-contradictory, so
   at least one of the implicated items is wrong.
3. **Certify.** Under valid constraints, an exact maximum packing of vertex-disjoint conflict hyperedges is a
   **sound lower bound** on the number of wrong items without gold labels, model internals, or resampling.
4. **Compose.** The certificate covers errors that are *internally inconsistent*; it complements
   self-consistency (which misses stable, self-consistent errors), precision-side signals, and
   recall-side coverage estimates.

## Key results

| Setting | Metric | Value |
|---|---|---|
| Hold-out signatures (disjoint document split) | out-of-sample validation | **99.8%** (3,487 / 3,493; working 95% CI 99.63–99.94%, cluster-boot 99.60–100%) |
| Manually specified schema signatures (**zero corpus**) | validation | **98.5%** (3,071 / 3,117; working 95% CI 98.04–98.92%, cluster-boot 97.55–99.31%) |
| Base-rate & permutation controls (297 common docs) | schema-only lift over 74.5% base / 82.0% PID-stratified / 74.7% permuted | **+24.0 pp** (cluster-boot 95% CI 21.9–26.2 pp; permutation $p < 0.001$) |
| Independent SciERC corpus | validation (checkable subset) | **100%** (134 / 134; working 95% CI 97.28–100%; 127/261 uncheckable, assumption-free range 51.3–100%; runtime/checkable bound 159 / 93) |
| Definitional-signature audit (4 models) | checkable disagreements | **0 / 340**; working one-sided 95% binomial upper bound **0.88%** |
| Construction-aligned empirical diagnostic | checkable disagreements | **0 / 2,542**; not treated as independent validation |
| Dual-annotator alignment audit (67 rows, 33 docs) | blinded IAA (Jiaxuan Li & Qingjie Hou) | **59/67** 3-class ($\kappa = 0.776$, cluster CI 0.616–0.911); **61/67** binary ($\kappa = 0.819$, CI 0.649–0.947); 34/34 jointly resolved errors |
| Cross-architecture control (GLM-4-32B) | checkable disagreements | **0 / 1,079** over **299 / 300** valid documents (doc 68 abstains; detectable **31.75%**) |
| Four primary models | exact runtime bound total (= exact transversal) | **1,161** (273 + 246 + 345 + 297 across all 1,188 doc–model pairs) |
| Cross-architecture control (GLM-4-32B) | exact runtime bound total | **393** over 299 valid documents (1,132 unique hyperedges) |
| Firing rate & bound distribution (empirical) | non-zero bound / multi-error bound ($b \ge 2$) | **66–73%** firing (GLM 78%); **$b \ge 2$ on 12.8–32.4%** of docs (max 5–6) |
| Signature-source comparison (Table VII, 297 docs) | firing / mean bound / detectable gold errors | Empirical **69.2% / 0.98 / 24.6%**; zero-corpus schema-only **74.9% / 1.10 / 28.4%** (98.6% val); definitional (4 active rels) **19.9% / 0.21 / 3.1%** (340/340) |
| Deployable hold-out certificate vs. $K=5$ SC (50-doc prefix; GLM 45 complete) | structural complement (errors recurring $\ge 3/5$ where $<3/5$ SC is blind) | **+5.6 to +14.6 pp** (14B +6.1 [4.0–8.3], 32B +5.6 [3.0–8.8], 72B +12.3 [8.3–16.8], DeepSeek +14.6 [10.0–19.6], GLM +9.9 [7.0–13.1]; `<4/5` +3.9–11.7 pp; `<5/5` +1.2–5.0 pp) |
| Volume-stratified triage (297 docs, 4 models) | bound vs. random within relation-volume quartiles | **+1.10 / +0.97 / +0.71** errors/doc at $k \in \{25, 50, 100\}$ (while global volume-only leads raw-count ranking) |
| Five-model empirical mechanism check | stable implicated errors recurring $\ge 3/5$ | **19.6–50.6%** (14B 19.6%, 32B 24.7% [24/97], 72B 44.2%, DeepSeek 50.6%, GLM 29.7% [45 docs]) |
| Weak-model cliff | Qwen2.5-7B unified valid structured output | **2 / 247 cached outputs = 0.8%** (111 `JSONDecodeError`, zero HTTP/transport errors) |

![Valid-output rate, certificate firing rate, and gold validation across the model-capability gradient](result/figs/F2_gradient.png)

*Figure 2: The weak-model failure is structural (Qwen2.5-7B: 2/247 = 0.8% valid); every checkable in-source violation from each usable extractor contains a gold-measured error, and firing is 66–73%.*

| Checkable violations and retrospective validation | Detectable error class |
|:---:|:---:|
| ![Checkable violations under relation-signature and definitional constraints](result/figs/F3_soundness.png) | ![Implicated and unflagged shares of gold-measured errors](result/figs/F6_detectable.png) |

*Figures 3 and 6: Figure 3 compares definitional, disjoint-document, schema-only, and independent-corpus
validation. The 0/340 definitional result has a working one-sided 95% binomial disagreement upper bound of 0.88%.
By construction, the certificate implicates only the internally inconsistent 24.0–25.2% of gold-verifiable
emitted errors.*

Evaluation runs on **297 Re-DocRED documents** on which all four usable extractors produce valid
structured output under the unified declared-schema parser (`is_valid_extraction` in `code/common.py`, shared identically by `code/audit_output.py` and all evaluation scripts). Both the CLI and all scripts abstain on malformed/truncated outputs and on relations touching entity names emitted with multiple conflicting types (8 entity-name instances across 8 document–model pairs spanning 4 distinct documents; entity-order reversal verified invariant across all 1,498 valid Re-DocRED document–model pairs and all 150 SciERC documents). DeepSeek-V3 was re-queried over the full 300-document dev split (299 valid outputs, one truncated empty).

The Qwen2.5-7B release contains 247 cache entries: 2 valid outputs (0.8%), 111 `JSONDecodeError` parse errors (zero HTTP/transport errors),
109 length-truncated empty records, 23 missing or malformed arrays, and 2 outputs with both arrays present but no valid typed entities or recognized relation objects. The remaining 53 planned indices (in 244–299, with indices 246, 248, and 251 still present) have no
cache file and are excluded from the valid-output denominator. Their status is recorded in
`result/revision/qwen7b_output_accounting.csv`. Across the four primary models, 2,764 empirical
violation records induce 2,750 unique conflict hyperedges after 14 exact duplicate records across 10 document–model pairs are deduplicated.

Retrospective constraint-validation is **99.8%** for disjoint-document signatures, **98.5%** for a fully
corpus-independent schema, and **100%** for 134 checkable violations on independently annotated
SciERC (with 127/261 uncheckable, constraining overall SciERC validation to 51.3–100% without assumptions). The 0/2,542 empirical result shares an annotation family between
signature construction and validation, so it is reported only as a construction-aligned diagnostic. The theorem
(`#errors ≥ maximum vertex-disjoint hyperedge packing`) holds on the gold-checkable subgraph of every document under valid rules, and the exact
solver is separately checked against exhaustive enumeration on 500 random conflict hypergraphs.

Candidate functional rules are not used in any certified result: only **415/449** checkable clashes
contained a gold-measured spurious relation (**92.4%**, working binomial 95% CI 89.6–94.7%, 297-document cluster-bootstrap 95% CI 84.2–97.5%). An exact
minimum-hitting-set audit also found that the transversal and packing bounds coincide on all **1,188**
Re-DocRED document–model pairs (**1,161** vs. **1,161**). Reproduce these checks with `code/validate_functional.py` and
`code/analyze_transversal.py`; their machine-readable outputs are in `result/revision/`.

![Per-document certificate bound and review-prioritization curve](result/figs/F9_triage.png)

*Figure 9: The certificate provides a weak positive triage signal, not a total-error estimator.*

Editable SVG, print-ready PDF, and high-resolution PNG versions of all publication figures are
available in [`result/figs/`](result/figs/).

## Reproduce

The cached extractions are included, so every number in the paper can be recomputed offline without
querying any API. The paper workflow takes one command after setup:

The unabridged extraction prompt (including the ordered 18-relation list) is generated by
`build_prompt` in `code/common.py`. Gold alignment uses ambiguity-aware entity-cluster identifiers:
normalized exact aliases, best containment, retention of tied candidates, and abstention when their
gold types conflict. Re-DocRED is identified by DOI
[`10.18653/v1/2022.emnlp-main.580`](https://doi.org/10.18653/v1/2022.emnlp-main.580).
SciERC is identified by DOI [`10.18653/v1/D18-1360`](https://doi.org/10.18653/v1/D18-1360).

The dual-annotator workbook [`result/revision/gold_id_manual_audit_67_dual.xlsx`](result/revision/gold_id_manual_audit_67_dual.xlsx)
(and [`result/revision/gold_id_manual_audit_67_dual.csv`](result/revision/gold_id_manual_audit_67_dual.csv))
records independent blinded decisions by Annotator 1 (Jiaxuan Li) and Annotator 2 (Qingjie Hou) for the
stratified sample of 67 automatic alignment abstentions spanning 33 unique documents (preserving both
raw pre-correction and verified Annotator 2 entries; verified offline by `code/analyze_dual_audit_67.py`).
Pre-adjudication agreement was 59/67 ($\kappa = 0.776$, 33-doc cluster-bootstrap 95% CI 0.616–0.911) across
three classes and 61/67 ($\kappa = 0.819$, CI 0.649–0.947) on binary resolvability, with 32/34 raw blinded
exact-ID match (33/34 after Annotator 2 corrected clerical slips on rows 45 and 47). All 37 rows resolved
by Annotator 1, all 37 resolved by Annotator 2, and all 34 jointly resolved rows contained a gold-measured
error. This sample is a supplementary diagnostic and is not added to the automated same-corpus tally.

```bash
# Setup
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# All numerical analyses and Figures 1--11
python3 code/reproduce_all.py
```

The workflow writes one readable log per analysis, the exact 297 common-set document indices and
titles (`common_document_ids.json`), and a machine-readable environment manifest to
`result/reproduction/`. To verify every numerical result without regenerating figure files, run
`python3 code/reproduce_all.py --skip-figures`.

Individual components can also be run separately:

```bash
# Theorem unit tests + 500-random-hypergraph exhaustive cross-check
python3 code/certificate.py

# Main results table (construction-aligned diagnostic, firing, detectable class)
python3 code/analyze.py

# Retrospective validation (99.8% hold-out, 98.5% schema-only)
python3 code/ablation_holdout.py
python3 code/ablation_schema.py

# Cross-architecture control and multi-model self-consistency analysis
python3 code/analyze_glm.py
python3 code/analyze_resample.py

# Reviewer-2 robustness analyses and independent SciERC evaluation
python3 code/analyze_revision.py
python3 code/analyze_scierc.py --require-complete

# Triage correlation and figure regeneration
python3 code/analyze_triage.py
python3 code/make_figures_pub.py
```

All scripts live in `code/` and resolve data paths relative to the repository root, so they run from
any working directory.

To re-run extraction from scratch (needs a SiliconFlow API key, see below):

```bash
NDOCS=300 WORKERS=4 python3 code/run_extractions.py          # all models
ONLY_MODELS=GLM NDOCS=300 WORKERS=3 python3 code/run_extractions.py   # a single model
```

Extraction is cached per `(model, document)` and resumable; existing results are skipped.

To audit a new structured extraction directly, provide a JSON file with `entities` and `relations`
arrays. The command returns every implicated item and the document-level certified error floor:

```bash
python3 code/audit_output.py path/to/extraction.json --constraints all
```

With `--constraints all`, empirical and definitional violations contribute to the
conditional certificate, while candidate functional clashes are returned separately as
`exploratory` warnings. The released Re-DocRED validation does not treat functional
warnings as certified errors. Use `--constraints functional` to inspect those warnings
alone; that mode deliberately issues no error lower bound.

## What you can use the code for

- Audit a new black-box information extraction output using empirical and definitional
  constraints, while retaining candidate functional clashes as separate exploratory warnings.
- Return the implicated output items and a conditional document-level error lower bound from one decode.
- Reproduce the main validation, firing, detectable-class, hold-out, schema-only, and cross-family
  analyses, together with the self-consistency and triage results, from the released cached outputs.
- Regenerate all eleven publication figures as editable SVG, print-ready PDF, and high-resolution PNG.
- Re-run the original extraction or stochastic-resampling pipelines when a SiliconFlow API key is
  available; these online steps are optional and are not needed to reproduce the paper.

## Repository layout

```
consistency_certificates/
├── code/                   # all analysis scripts (paths resolve relative to repo root)
│   ├── common.py           # shared constants, prompt, violations, gold-free bound
│   ├── audit_output.py     # CLI: audit one new extraction and return a certificate
│   ├── certificate.py      # exact hypergraph packing + exhaustive randomized cross-check
│   ├── reproduce_all.py    # one-command offline reproduction + per-task logs and manifest
│   ├── run_extractions.py  # concurrent, cached black-box extraction (SiliconFlow API)
│   ├── analyze.py          # main results table (validation, firing, detectable class)
│   ├── run_resample.py     # E5: K=5 stochastic decodes at T=0.7
│   ├── analyze_resample.py # multi-model self-consistency overlap
│   ├── analyze_revision.py # robustness, tightness, taxonomy, and review-budget analyses
│   ├── analyze_scierc.py   # independent-corpus evaluation
│   ├── analyze_triage.py   # E6: per-document bound vs true error count (Spearman)
│   ├── analyze_glm.py      # GLM-4-32B cross-architecture metrics
│   ├── ablation_holdout.py # two-fold hold-out signature ablation (99.8%)
│   ├── ablation_schema.py  # schema-only (zero-corpus) signature ablation (98.5%)
│   ├── make_figures.py     # legacy figures (gradient, self-consistency, triage)
│   ├── make_figure1_svg.py # editable IEEE-style concept schematic (F1)
│   ├── analyze_round2.py   # base-rate/permutation, hold-out SC comparison, volume triage, cluster bootstrap
│   ├── analyze_dual_audit_67.py # 67-row blinded dual-annotator IAA (33-doc cluster bootstrap)
│   ├── draw_figure1.py     # isometric concept schematic (F1)
│   ├── update_round2_figures.py # regenerates F1, F8 (hold-out SC), and F9 (volume triage)
│   ├── make_figures_nature.py # Nature-style statistical figures (F2-F11)
│   └── make_figures_pub.py # publication figures F1-F11 (svg + pdf + png)
├── data/                   # input data
│   ├── relations.json      # empirical (head-type, tail-type) signatures for 18 relations
│   ├── redocred_dev_{15,50,100,300}.json   # Re-DocRED dev splits (gold for validation only)
│   └── scierc/              # official processed train/dev/test data and source metadata
├── result/                 # all outputs
│   ├── extractions/        # cached model outputs, one JSON per (model, document)
│   ├── resample/           # cached stochastic decodes for all usable primary models
│   ├── figs/               # generated figures (.pdf, .svg, .png)
│   ├── revision/           # reviewer analyses and author-verified 67-row audit workbook
│   └── RESULTS.md          # results summary
├── README.md
├── requirements.txt        # tested Python dependency versions
└── LICENSE
```

The journal submission package contains the manuscript source and point-by-point response. Those
author-facing submission files are kept outside this public code-and-data repository.

## Data and models

- **Datasets:** [Re-DocRED](https://github.com/tonytan48/Re-DocRED) validation split and
  [SciERC](https://nlp.cs.washington.edu/sciIE/). Gold
  annotations are used only to *validate* the certificate, never to run it.
- **Models (via SiliconFlow):** Qwen2.5-{7B, 14B, 32B, 72B}-Instruct, DeepSeek-V3, and
  GLM-4-32B-0414 as a cross-architecture control. We queried every model as a black box in JSON mode
  at temperature 0.
- **Constraints:** relation type signatures (empirical and definitional), functional-relation
  consistency, and a manually specified schema-only variant based on Wikidata property meanings with no corpus statistics.
  Functional constraints are reported as a separate firing-only analysis in the paper; they are not
  pooled into the gold-audited validation or bound-tightness results.

## Notes on reproducibility

- Numbers may shift by a fraction of a percent if you re-query the API, because provider models are
  updated over time. The cached outputs in `extractions/` are the exact ones behind the reported results.
- No API key is stored in this repository. For re-extraction, put your key in `~/.siliconflow_key`;
  the certificate itself needs no API at run time.

## Citation

If you use this code, cached benchmark outputs, or consistency-certificate audit framework in your research, please cite our *IEEE Access* paper (also available via GitHub's **"Cite this repository"** button from [`CITATION.cff`](CITATION.cff)):

**IEEE format:**
> D. Guo and J. Li, "Consistency Certificates: Gold-Free Error Bounds Under Valid Constraints for Black-Box Large Language Model Information Extraction," *IEEE Access*, Early Access, 2026, doi: [10.1109/ACCESS.2026.3768365](https://doi.org/10.1109/ACCESS.2026.3768365).

**BibTeX:**
```bibtex
@article{guo2026consistency,
  title     = {Consistency Certificates: Gold-Free Error Bounds Under Valid Constraints
               for Black-Box Large Language Model Information Extraction},
  author    = {Guo, Dongdong and Li, Jiaxuan},
  journal   = {IEEE Access},
  publisher = {IEEE},
  year      = {2026},
  doi       = {10.1109/ACCESS.2026.3768365},
  url       = {https://ieeexplore.ieee.org/document/11868065/}
}
```

## License

Released for research and reproducibility. See `LICENSE` (MIT).
