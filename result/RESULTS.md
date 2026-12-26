# Consistency Certificates: Final Offline Reproduction Results

**Published paper (*IEEE Access*, 2026):** [doi.org/10.1109/ACCESS.2026.3768365](https://doi.org/10.1109/ACCESS.2026.3768365) · [IEEE Xplore 11868065](https://ieeexplore.ieee.org/document/11868065/)

This summary mirrors the final verified metrics produced by `python3 code/reproduce_all.py` (17/17 offline tasks passing, including all publication figures F1–F11) under the unified declared-schema parser (`is_valid_extraction` in `code/common.py`) and order-invariant ambiguous-entity-name abstention (`extract_entity_types`).

## Re-DocRED Main Results (297-Document Common Set, Empirical Signatures)

| Model | Firing Docs | Unique Hyperedges | Runtime Bound Sum | Checkable Validation (Raw) | Implicated Emitted Errors |
|---|---:|---:|---:|---:|---:|
| Qwen2.5-14B | 195/297 | 657 | 273 | 632/632 | 24.82% |
| Qwen2.5-32B | 195/297 | 570 | 246 | 537/537 | 24.21% |
| Qwen2.5-72B | 214/297 | 771 | 345 | 682/682 | 24.03% |
| DeepSeek-V3 | 218/297 | 752 | 297 | 691/691 | 25.23% |

- **Exact bound total (= exact transversal):** **1,161** (`273 + 246 + 345 + 297`) across all **1,188** document–model pairs (`transversal_sensitivity.csv`).
- **Deduplication:** **2,764** raw empirical violation records deduplicate (14 exact duplicate emissions across 10 document–model pairs) into **2,750** unique conflict hyperedges; **2,542** records are checkable (0 disagreements, construction-aligned diagnostic) and **222 (8.0%)** are uncheckable under conservative cluster-ID alignment.
- **Order invariance & abstention:** Reversing entity lists yields identical bounds across all **1,498** valid Re-DocRED document–model pairs (`2 + 298 + 300 + 300 + 299 + 299`) and all 150 SciERC documents; multi-typed ambiguous entity names affect 8 entity-name instances across 8 document–model pairs spanning 4 distinct documents (indices 33, 49, 126, 179; 67 abstained relations).
- **Definitional rules:** **340/340** checkable validations (working one-sided 95% binomial checkable disagreement upper bound **0.88%**).
- **Disjoint-document two-fold hold-out (all 300 docs):** **3,487/3,493 = 99.8%** (working binomial 95% CI 99.63–99.94%, cluster-bootstrap 95% CI 99.60–100%).
- **Manually specified schema-only signatures (zero corpus, all 300 docs):** **3,071/3,117 = 98.5%** (working binomial 95% CI 98.04–98.92%, cluster-bootstrap 95% CI 97.55–99.31%).
- **Base-rate & permutation controls (297 common docs, 12,899 checkable unique triples):** 71.5% spurious-relation rate, 74.5% base 3-item hyperedge error rate, 82.0% relation-stratified baseline, 74.7% permuted-signature mean (max 87.5%, empirical $p < 0.001$), 73.3% random-signature mean ($p < 0.001$), vs. **98.5%** (2,975/3,019) schema-only flagged (+24.0 pp lift over base, cluster-bootstrap 95% CI 21.9–26.2 pp; +31.4 pp over unflagged, CI 28.7–34.2 pp).
- **Deployable non-circular self-consistency comparison (Table IV, 50-doc prefix; GLM 45 complete valid docs):** Using document-isolated hold-out signatures learned strictly from disjoint docs 50–299 (703/703 gold-checkable conflict records validated; 57 of 760 runtime records uncheckable on the prefix) and all runtime conflict sets without gold post-filtering, single-decode conflict sets implicate **+5.6 to +14.6 additional percentage points** of gold-verifiable emitted errors missed by $K=5$ self-consistency (`Qwen14B: +6.1 pp`, `32B: +5.6 pp`, `72B: +12.3 pp`, `DeepSeek-V3: +14.6 pp`, `GLM-4-32B: +9.9 pp`; SC item-level FPR 7.1–17.4%, Cert co-implicated gold-correct items 15.2–22.5%).
- **Empirical mechanism check (Table V, same 50/45 complete valid docs):** Stable implicated errors recurring $\ge 3/5$: Qwen2.5-14B `31/158 (19.6%)`, Qwen2.5-32B `24/97 (24.7%)`, Qwen2.5-72B `73/165 (44.2%)`, DeepSeek-V3 `80/158 (50.6%)`, GLM-4-32B `51/172 (29.7%)`.
- **Triage & partial correlation:** Raw Spearman $\rho = 0.327$–$0.369$; 5%/10%/20% review-budget 4-model mean errors/doc: emitted relation volume `16.58 / 16.27 / 15.48`, total items `16.15 / 16.23 / 15.37`, certificate bound `12.63 / 12.25 / 11.44`, cross-model disagreement `10.20 / 10.07 / 10.81`, random `10.37 / 10.38 / 10.36`. Descriptive partial Spearman controlling for emitted relations: $\rho_{\mathrm{partial}} = 0.183$–$0.239$ (all $p \le 0.0016$).
- **Cross-architecture control (GLM-4-32B):** **299/300 (99.7%)** valid (doc 68 abstained due to malformed `.entities` key; doc 137 used the concise-output fallback), **1,079/1,079** checkable validations, **1,132** unique hyperedges, runtime bound total **393**, implicated emitted errors **31.75%** (`1,170/3,685`).
- **Weak-model cliff (Qwen2.5-7B):** **2/247 (0.8%)** valid structured outputs under the unified schema parser (111 `JSONDecodeError` parse errors with zero HTTP/transport errors, 109 length-truncated empty records, 25 malformed keys/entries; 53 planned indices absent in 244–299).
- **Candidate functional rules (excluded from certified bounds):** **415/449 (92.4%)** checkable clashes validated (working binomial 95% CI 89.6–94.7%, 297-doc cluster-bootstrap 95% CI 84.2–97.5%; 27 uncheckable).
- **Dual-annotator 67-row audit (Jiaxuan Li & Qingjie Hou, 33 docs):** 59/67 three-class ($\kappa = 0.776$, cluster CI 0.616–0.911), 61/67 binary resolvability ($\kappa = 0.819$, CI 0.649–0.947), 32/34 raw blinded exact-ID match (33/34 post-correction), 34/34 jointly resolved errors (`result/revision/dual_audit_67_iaa.json`).

## Independent Corpus Validation (SciERC)

Frozen signatures derived strictly from 350 SciERC training documents, evaluated on all 50 dev + 100 test documents (Qwen2.5-32B):
- **150/150** valid documents (0 multi-typed ambiguous entity names), **109** firing;
- **134/134 (100%)** checkable violations validated (working binomial 95% CI 97.28–100%);
- **127/261 (48.7%)** uncheckable violations, constraining overall validation to **51.3–100%** without assumptions;
- Runtime bound **159** vs. gold-checkable subgraph bound **93** (`150/150` checkable-subgraph bound $\le$ 1,373 gold-verifiable errors).

## One-Command Offline Reproduction

```bash
python3 code/reproduce_all.py
```

Machine-readable outputs live in `result/revision/`, `result/scierc/`, and `result/reproduction/manifest.json`.
