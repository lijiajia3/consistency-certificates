#!/usr/bin/env python3
"""Round-2 revision analyses addressing IEEE Access Access-2026-48866 reviews.

Computes:
1. Exact 297-document intersection accounting (Reviewer 2).
2. Base-rate control: random emitted relations, random emitted 3-item hyperedges,
   and permuted type-signature control (Reviewer 4).
3. Non-circular self-consistency comparison on ALL gold-measured emitted errors
   and false-positive rate on correct emitted items (Reviewer 3.1, Reviewer 4).
4. Volume-based triage baselines (by emitted relations and by total emitted items),
   partial Spearman correlation controlling for volume, and within-bin correlations
   (Reviewer 3.4, Reviewer 4).
5. Document-level cluster bootstrap 95% CIs for validation and recurrence rates
   (Reviewer 3.5).
6. Accounting diagnostics: Qwen2.5-7B absent 53 indices, GLM 32% detectable share
   drivers, GLM concise-prompt document, and 2,755 vs 2,769 deduplication gap
   (Reviewer 3.7, 3.8, Reviewer 4).
"""

from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import fisher_exact, rankdata, spearmanr

from analyze_revision import (
    COMMON,
    DOCS,
    EMPIRICAL,
    MODEL_LABEL,
    MODELS,
    OUT,
    SCHEMA,
    clopper_pearson,
    derive_signatures,
    document_rows,
    emitted_relations,
    load,
    valid_output,
)
from analyze_resample import ALL_MODELS as RESAMPLE_MODELS, entity_type_keys, error_recurrence, relation_key
from certificate import hypergraph_stats, maximum_disjoint_lower_bound
from common import (
    DEFINITIONAL,
    NAME2PID,
    REL_NAME,
    ROOT,
    TYPES,
    align_gold_entity,
    extract_entity_types,
    find_functional_violations,
    find_violations,
    gold_error_records,
    gold_relation_ids,
    is_valid_extraction,
    norm,
    validate_against_gold,
)


def safe(model: str) -> str:
    return model.replace("/", "__")


def check_intersection() -> dict:
    per_model_invalid = {}
    for m in MODELS:
        invalid = [i for i in range(len(DOCS)) if not valid_output(load(m, i))]
        per_model_invalid[MODEL_LABEL[m]] = {
            "valid_count": len(DOCS) - len(invalid),
            "invalid_indices": invalid,
        }
    union_invalid = sorted(set().union(*(v["invalid_indices"] for v in per_model_invalid.values())))
    return {
        "total_docs": len(DOCS),
        "common_count": len(COMMON),
        "union_invalid_indices": union_invalid,
        "per_model": per_model_invalid,
    }


def base_rate_control() -> dict:
    """Compare constraint validation rate against base error rates and permuted signatures."""
    rng = random.Random(20261207)
    per_model_stats = []
    all_checkable_triples = []  # list of dicts: {model, doc, pid, ht, tt, h_wrong, t_wrong, rel_spurious, any_error, flagged_emp, flagged_schema}

    for m in MODELS:
        rel_checkable = rel_spurious = 0
        he_checkable = he_any_err = 0
        flagged_emp_check = flagged_emp_err = 0
        unflagged_emp_check = unflagged_emp_err = 0
        flagged_sch_check = flagged_sch_err = 0

        for idx in COMMON:
            ext = load(m, idx)
            doc = DOCS[idx]
            grel = gold_relation_ids(doc)
            etype, _ = extract_entity_types(ext)
            seen_rel = set()
            for rel in ext.get("relations", []):
                if not isinstance(rel, dict):
                    continue
                pid = NAME2PID.get(rel.get("relation"))
                h, t = norm(rel.get("head")), norm(rel.get("tail"))
                if not pid or h not in etype or t not in etype:
                    continue
                key = (h, pid, t)
                if key in seen_rel:
                    continue
                seen_rel.add(key)

                ha = align_gold_entity(h, doc)
                ta = align_gold_entity(t, doc)
                gh, gt = ha["gold_type"], ta["gold_type"]
                if gh is None or gt is None:
                    continue

                h_wrong = etype[h] != gh
                t_wrong = etype[t] != gt
                spurious = not any(
                    (hid, pid, tid) in grel
                    for hid in ha["candidate_ids"]
                    for tid in ta["candidate_ids"]
                )
                any_err = bool(h_wrong or t_wrong or spurious)
                rel_checkable += 1
                rel_spurious += int(spurious)
                he_checkable += 1
                he_any_err += int(any_err)

                emp_allowed = {tuple(x) for x in EMPIRICAL[pid]["signatures"]}
                sch_allowed = {tuple(x) for x in SCHEMA[pid]["signatures"]}
                f_emp = (etype[h], etype[t]) not in emp_allowed
                f_sch = (etype[h], etype[t]) not in sch_allowed
                if f_emp:
                    flagged_emp_check += 1
                    flagged_emp_err += int(any_err)
                else:
                    unflagged_emp_check += 1
                    unflagged_emp_err += int(any_err)
                if f_sch:
                    flagged_sch_check += 1
                    flagged_sch_err += int(any_err)

                all_checkable_triples.append({
                    "model": MODEL_LABEL[m],
                    "doc": idx,
                    "pid": pid,
                    "ht": etype[h],
                    "tt": etype[t],
                    "spurious": spurious,
                    "any_err": any_err,
                    "f_emp": f_emp,
                    "f_sch": f_sch,
                })

        per_model_stats.append({
            "model": MODEL_LABEL[m],
            "checkable_relations": rel_checkable,
            "spurious_relations": rel_spurious,
            "base_relation_error_rate": rel_spurious / rel_checkable,
            "base_hyperedge_error_rate": he_any_err / he_checkable,
            "unflagged_emp_error_rate": unflagged_emp_err / unflagged_emp_check,
            "flagged_emp_checkable": flagged_emp_check,
            "flagged_emp_error_rate": flagged_emp_err / flagged_emp_check if flagged_emp_check else math.nan,
            "flagged_sch_checkable": flagged_sch_check,
            "flagged_sch_error_rate": flagged_sch_err / flagged_sch_check if flagged_sch_check else math.nan,
        })

    # Pooled stats
    n_tot = len(all_checkable_triples)
    n_spurious = sum(x["spurious"] for x in all_checkable_triples)
    n_any_err = sum(x["any_err"] for x in all_checkable_triples)
    f_emp = [x for x in all_checkable_triples if x["f_emp"]]
    u_emp = [x for x in all_checkable_triples if not x["f_emp"]]
    f_sch = [x for x in all_checkable_triples if x["f_sch"]]
    u_sch = [x for x in all_checkable_triples if not x["f_sch"]]

    # Fisher exact test: schema-only flagged vs unflagged (independent of dev gold)
    table_sch = [
        [sum(x["any_err"] for x in f_sch), sum(not x["any_err"] for x in f_sch)],
        [sum(x["any_err"] for x in u_sch), sum(not x["any_err"] for x in u_sch)],
    ]
    _, p_sch = fisher_exact(table_sch, alternative="greater")
    table_emp = [
        [sum(x["any_err"] for x in f_emp), sum(not x["any_err"] for x in f_emp)],
        [sum(x["any_err"] for x in u_emp), sum(not x["any_err"] for x in u_emp)],
    ]
    _, p_emp = fisher_exact(table_emp, alternative="greater")

    # Permuted signature control (1000 permutations of schema signatures across the 18 relations)
    pids = sorted(SCHEMA.keys())
    sig_sets = [{tuple(x) for x in SCHEMA[p]["signatures"]} for p in pids]
    perm_rates = []
    perm_counts = []
    for _ in range(1000):
        shuffled = sig_sets[:]
        rng.shuffle(shuffled)
        pmap = dict(zip(pids, shuffled))
        flagged = [x for x in all_checkable_triples if (x["ht"], x["tt"]) not in pmap[x["pid"]]]
        if flagged:
            perm_rates.append(sum(x["any_err"] for x in flagged) / len(flagged))
            perm_counts.append(len(flagged))

    # Random type-pair signature control (preserving exact cardinality |S_r| per relation out of 36 pairs)
    all_pairs = [(a, b) for a in TYPES for b in TYPES]
    rand_rates = []
    rand_counts = []
    for _ in range(1000):
        rmap = {p: set(rng.sample(all_pairs, len(SCHEMA[p]["signatures"]))) for p in pids}
        flagged = [x for x in all_checkable_triples if (x["ht"], x["tt"]) not in rmap[x["pid"]]]
        if flagged:
            rand_rates.append(sum(x["any_err"] for x in flagged) / len(flagged))
            rand_counts.append(len(flagged))

    # Relation-stratified base rate preserving each PID's observed schema-flagged count
    by_pid_all = defaultdict(list)
    by_pid_flg = Counter()
    for x in all_checkable_triples:
        by_pid_all[x["pid"]].append(int(x["any_err"]))
        if x["f_sch"]:
            by_pid_flg[x["pid"]] += 1
    pid_strat_num = sum(
        by_pid_flg[p] * (sum(by_pid_all[p]) / len(by_pid_all[p]))
        for p in by_pid_flg if by_pid_all[p]
    )
    pid_strat_rate = pid_strat_num / len(f_sch) if f_sch else math.nan

    # Document-level cluster bootstrap (B=5,000 over the 297 common documents)
    # for schema-only lift over base hyperedge error rate and over unflagged triples
    doc_ids = sorted({x["doc"] for x in all_checkable_triples})
    doc_to_i = {d: i for i, d in enumerate(doc_ids)}
    nd = len(doc_ids)
    tot_n = np.zeros(nd, dtype=np.int64)
    tot_e = np.zeros(nd, dtype=np.int64)
    flg_n = np.zeros(nd, dtype=np.int64)
    flg_e = np.zeros(nd, dtype=np.int64)
    unf_n = np.zeros(nd, dtype=np.int64)
    unf_e = np.zeros(nd, dtype=np.int64)
    for x in all_checkable_triples:
        di = doc_to_i[x["doc"]]
        tot_n[di] += 1
        tot_e[di] += int(x["any_err"])
        if x["f_sch"]:
            flg_n[di] += 1
            flg_e[di] += int(x["any_err"])
        else:
            unf_n[di] += 1
            unf_e[di] += int(x["any_err"])

    rng_boot = np.random.default_rng(20261207)
    idx_boot = rng_boot.integers(0, nd, size=(5000, nd))
    b_base = tot_e[idx_boot].sum(axis=1) / tot_n[idx_boot].sum(axis=1)
    b_flg = flg_e[idx_boot].sum(axis=1) / flg_n[idx_boot].sum(axis=1)
    b_unf = unf_e[idx_boot].sum(axis=1) / unf_n[idx_boot].sum(axis=1)
    b_lift_base = (b_flg - b_base) * 100.0
    b_lift_unf = (b_flg - b_unf) * 100.0

    obs_sch_rate = sum(x["any_err"] for x in f_sch) / len(f_sch)
    perm_emp_p = (sum(r >= obs_sch_rate for r in perm_rates) + 1) / (len(perm_rates) + 1)
    rand_emp_p = (sum(r >= obs_sch_rate for r in rand_rates) + 1) / (len(rand_rates) + 1)

    return {
        "pooled": {
            "checkable_unique_triples": n_tot,
            "base_relation_spurious_rate": n_spurious / n_tot,
            "base_hyperedge_error_rate": n_any_err / n_tot,
            "emp_flagged_n": len(f_emp),
            "emp_flagged_error_rate": sum(x["any_err"] for x in f_emp) / len(f_emp),
            "emp_unflagged_error_rate": sum(x["any_err"] for x in u_emp) / len(u_emp),
            "emp_fisher_p": float(p_emp),
            "schema_flagged_n": len(f_sch),
            "schema_flagged_error_rate": obs_sch_rate,
            "schema_unflagged_error_rate": sum(x["any_err"] for x in u_sch) / len(u_sch),
            "schema_fisher_p": float(p_sch),
            "schema_lift_over_base_pp": float((obs_sch_rate - n_any_err / n_tot) * 100.0),
            "schema_lift_over_base_cluster_ci95_pp": [
                float(np.quantile(b_lift_base, 0.025)),
                float(np.quantile(b_lift_base, 0.975)),
            ],
            "schema_lift_over_unflagged_pp": float((obs_sch_rate - sum(x["any_err"] for x in u_sch) / len(u_sch)) * 100.0),
            "schema_lift_over_unflagged_cluster_ci95_pp": [
                float(np.quantile(b_lift_unf, 0.025)),
                float(np.quantile(b_lift_unf, 0.975)),
            ],
            "permuted_sig_mean_error_rate": float(np.mean(perm_rates)),
            "permuted_sig_q025": float(np.quantile(perm_rates, 0.025)),
            "permuted_sig_q975": float(np.quantile(perm_rates, 0.975)),
            "permuted_sig_max": float(np.max(perm_rates)),
            "permuted_sig_empirical_p": float(perm_emp_p),
            "permuted_sig_flagged_q025": float(np.quantile(perm_counts, 0.025)),
            "permuted_sig_flagged_median": float(np.median(perm_counts)),
            "permuted_sig_flagged_q975": float(np.quantile(perm_counts, 0.975)),
            "random_sig_mean_error_rate": float(np.mean(rand_rates)),
            "random_sig_q025": float(np.quantile(rand_rates, 0.025)),
            "random_sig_q975": float(np.quantile(rand_rates, 0.975)),
            "random_sig_max": float(np.max(rand_rates)),
            "random_sig_empirical_p": float(rand_emp_p),
            "random_sig_flagged_q025": float(np.quantile(rand_counts, 0.025)),
            "random_sig_flagged_median": float(np.median(rand_counts)),
            "random_sig_flagged_q975": float(np.quantile(rand_counts, 0.975)),
            "pid_stratified_random_base_rate": float(pid_strat_rate),
        },
        "per_model": per_model_stats,
    }


def noncircular_self_consistency(documents: int = 50, samples: int = 5) -> dict:
    """Compare deployable certificate conflict sets vs K=5 self-consistency on ALL
    gold-measured emitted errors, with strict schema validity on all decodes.

    Primary mode ('per_model'):
      - Document-isolated hold-out signatures learned strictly from disjoint docs [documents..299].
      - ALL runtime conflict hyperedges produced by the single-decode certificate (zero gold post-filtering).
      - Strict unified schema validity on baseline and all K=5 decodes (truncated _finish='length'
        empty decodes abstain rather than counting as non-recurrences).
    Sensitivity mode ('empirical_all_runtime'):
      - Same strict valid documents and ALL runtime conflict hyperedges under full-corpus empirical signatures.
    Mechanism check ('recurrence_cluster_bootstrap'):
      - Document-level cluster bootstrap of recurrence rate among empirical checkable validated violations
        (matching Table V / Fig. 7) on the same strict complete-document sets.
    """
    docs = DOCS[:documents]
    holdout_sigs = derive_signatures(range(documents, len(DOCS)))

    def _eval_mode(sig_table: dict, use_gold_postfilter: bool = False):
        mode_rows = []
        per_doc_visible = defaultdict(list)
        hold_chk = hold_snd = 0
        for model in RESAMPLE_MODELS:
            total_err = both_det = cert_only = sc_only = neither = 0
            by_cat = defaultdict(Counter)
            correct_items_total = correct_items_flagged_sc = 0
            correct_items_in_cert_he = 0
            err_items_flagged_sc = 0
            complete_docs = 0
            abstained_docs = []

            for idx, doc in enumerate(docs):
                base = load(model, idx)
                decodes = []
                for k in range(samples):
                    p = Path(ROOT) / "result" / "resample" / safe(model) / f"{idx:04d}_{k}.json"
                    if p.exists():
                        try:
                            d = json.loads(p.read_text(encoding="utf-8"))
                            if is_valid_extraction(d):
                                decodes.append(d)
                        except json.JSONDecodeError:
                            pass
                if not is_valid_extraction(base) or len(decodes) != samples:
                    abstained_docs.append(idx)
                    continue
                complete_docs += 1

                rel_sets = [
                    {relation_key(r) for r in d.get("relations", []) if isinstance(r, dict) and relation_key(r)[1]}
                    for d in decodes
                ]
                ent_sets = [entity_type_keys(d) for d in decodes]

                viols, etype = find_violations(base, sig_table, "empirical")
                viols, _ = validate_against_gold(viols, etype, doc)
                for v in viols:
                    if v["checkable"]:
                        hold_chk += 1
                        hold_snd += int(v["sound"])
                active_viols = [v for v in viols if v["sound"]] if use_gold_postfilter else viols
                cert_items = set().union(*(v["he"] for v in active_viols)) if active_viols else set()

                audit = gold_error_records(base, doc)
                errors = audit["errors"]

                doc_vis = doc_stable = 0
                for e in errors:
                    freq = error_recurrence(e, rel_sets, ent_sets)
                    sc_det = freq < math.ceil(samples / 2)  # < 3/5
                    c_det = e["item"] in cert_items
                    total_err += 1
                    err_items_flagged_sc += int(sc_det)
                    if c_det:
                        doc_vis += 1
                        doc_stable += int(not sc_det)
                    if c_det and sc_det:
                        both_det += 1
                        by_cat[e["category"]]["both"] += 1
                    elif c_det and not sc_det:
                        cert_only += 1
                        by_cat[e["category"]]["cert_only"] += 1
                    elif not c_det and sc_det:
                        sc_only += 1
                        by_cat[e["category"]]["sc_only"] += 1
                    else:
                        neither += 1
                        by_cat[e["category"]]["neither"] += 1
                per_doc_visible[model].append((idx, doc_vis, doc_stable))

                # Gold-correct checkable items: entity types + relations
                grel = gold_relation_ids(doc)
                for name, et in etype.items():
                    al = align_gold_entity(name, doc)
                    if al["gold_type"] is not None and al["gold_type"] == et:
                        correct_items_total += 1
                        if f"E:{name}" in cert_items:
                            correct_items_in_cert_he += 1
                        freq = sum((name, et) in es for es in ent_sets)
                        if freq < math.ceil(samples / 2):
                            correct_items_flagged_sc += 1
                for h, pid, t in emitted_relations(base):
                    ha = align_gold_entity(h, doc)
                    ta = align_gold_entity(t, doc)
                    if not ha["candidate_ids"] or not ta["candidate_ids"]:
                        continue
                    present = any((hi, pid, ti) in grel for hi in ha["candidate_ids"] for ti in ta["candidate_ids"])
                    if present:
                        correct_items_total += 1
                        if f"R:{h}|{pid}|{t}" in cert_items:
                            correct_items_in_cert_he += 1
                        freq = sum((h, pid, t) in rs for rs in rel_sets)
                        if freq < math.ceil(samples / 2):
                            correct_items_flagged_sc += 1

            cert_tot = both_det + cert_only
            sc_tot = both_det + sc_only
            union_tot = both_det + cert_only + sc_only
            sc_prec = err_items_flagged_sc / (err_items_flagged_sc + correct_items_flagged_sc) if (err_items_flagged_sc + correct_items_flagged_sc) else math.nan
            sc_fpr = correct_items_flagged_sc / correct_items_total if correct_items_total else math.nan

            mode_rows.append({
                "model": model.split("/")[-1],
                "complete_docs": complete_docs,
                "abstained_docs": abstained_docs,
                "total_gold_errors": total_err,
                "cert_implicated": cert_tot,
                "cert_detected": cert_tot,  # alias for downstream compatibility
                "cert_recall": cert_tot / total_err,
                "sc_detected": sc_tot,
                "sc_recall": sc_tot / total_err,
                "both_detected": both_det,
                "cert_only": cert_only,
                "sc_only": sc_only,
                "neither": neither,
                "union_detected": union_tot,
                "union_recall": union_tot / total_err,
                "cert_gain_over_sc_pp": (union_tot - sc_tot) / total_err * 100.0,
                "recurrence_among_cert": cert_only / cert_tot if cert_tot else math.nan,
                "sc_correct_items_total": correct_items_total,
                "sc_false_positives": correct_items_flagged_sc,
                "sc_fpr_on_correct": sc_fpr,
                "sc_precision_on_flagged": sc_prec,
                "cert_correct_items_in_conflict_sets": correct_items_in_cert_he,
                "cert_correct_item_share": correct_items_in_cert_he / correct_items_total if correct_items_total else math.nan,
                "entity_type_breakdown": dict(by_cat["entity_type"]),
                "relation_spurious_breakdown": dict(by_cat["relation_spurious"]),
            })
        return mode_rows, per_doc_visible, {"checkable": hold_chk, "validated": hold_snd, "rate": hold_snd / hold_chk if hold_chk else math.nan}

    holdout_rows, _, holdout_val = _eval_mode(holdout_sigs, use_gold_postfilter=False)
    emp_runtime_rows, _, _ = _eval_mode(EMPIRICAL, use_gold_postfilter=False)
    emp_mech_rows, per_doc_visible, _ = _eval_mode(EMPIRICAL, use_gold_postfilter=True)

    # Cluster bootstrap for recurrence rate among Table V mechanism-check errors
    rng = np.random.default_rng(20261207)
    boot_rec = {}
    for model, doc_list in per_doc_visible.items():
        arr_v = np.array([x[1] for x in doc_list])
        arr_s = np.array([x[2] for x in doc_list])
        n = len(doc_list)
        rates = []
        for _ in range(5000):
            idx_s = rng.integers(0, n, size=n)
            v_sum = arr_v[idx_s].sum()
            if v_sum > 0:
                rates.append(arr_s[idx_s].sum() / v_sum)
        boot_rec[model.split("/")[-1]] = {
            "complete_docs": n,
            "point": float(arr_s.sum() / arr_v.sum()),
            "cluster_boot_ci95": [float(np.quantile(rates, 0.025)), float(np.quantile(rates, 0.975))],
        }
    return {
        "primary_protocol": "holdout_docs_50_299_all_runtime_conflicts_strict_valid_decodes",
        "holdout_prefix_validation": holdout_val,
        "per_model": holdout_rows,
        "empirical_all_runtime_sensitivity": emp_runtime_rows,
        "empirical_validated_mechanism": emp_mech_rows,
        "recurrence_cluster_bootstrap": boot_rec,
    }


def partial_spearman(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> tuple[float, float]:
    """Partial Spearman correlation between x and y controlling for z via rank regression."""
    rx = rankdata(x)
    ry = rankdata(y)
    rz = rankdata(z)
    # Residualize rx and ry on rz
    rz_c = rz - rz.mean()
    denom = np.dot(rz_c, rz_c)
    if denom == 0:
        return math.nan, math.nan
    res_x = rx - rx.mean() - (np.dot(rx - rx.mean(), rz_c) / denom) * rz_c
    res_y = ry - ry.mean() - (np.dot(ry - ry.mean(), rz_c) / denom) * rz_c
    # Pearson on rank residuals; p-value from t-stat with df = n - 3
    r = float(np.dot(res_x, res_y) / math.sqrt(np.dot(res_x, res_x) * np.dot(res_y, res_y)))
    n = len(x)
    from scipy.stats import t as t_dist
    t_stat = r * math.sqrt((n - 3) / max(1.0 - r * r, 1e-12))
    p = float(2 * (1 - t_dist.cdf(abs(t_stat), df=n - 3)))
    return r, p


def volume_triage_and_partial(rows: list[dict]) -> dict:
    """Add volume baselines to review-budget triage and compute partial / within-bin correlations."""
    budget_rows = []
    rng = random.Random(20260915)
    for label in MODEL_LABEL.values():
        selected = [r for r in rows if r["model"] == label]
        total_err = sum(r["gold_verifiable_errors"] for r in selected)
        for frac in (0.05, 0.10, 0.20):
            n_rev = max(1, math.ceil(len(selected) * frac))
            rankings = {
                "certificate": sorted(
                    selected,
                    key=lambda r: (r["certificate_bound"], r["bound_per_relation"], -r["document_index"]),
                    reverse=True,
                ),
                "volume_relations": sorted(
                    selected,
                    key=lambda r: (r["n_relations"], -r["document_index"]),
                    reverse=True,
                ),
                "volume_items": sorted(
                    selected,
                    key=lambda r: (r["n_entities"] + r["n_relations"], -r["document_index"]),
                    reverse=True,
                ),
                "volume_then_cert": sorted(
                    selected,
                    key=lambda r: (r["n_relations"] + r["certificate_bound"], -r["document_index"]),
                    reverse=True,
                ),
                "cross_model_disagreement": sorted(
                    selected,
                    key=lambda r: (r["cross_model_disagreement"], -r["document_index"]),
                    reverse=True,
                ),
            }
            for method, ranking in rankings.items():
                disc = sum(r["gold_verifiable_errors"] for r in ranking[:n_rev])
                budget_rows.append({
                    "model": label,
                    "budget_fraction": frac,
                    "documents_reviewed": n_rev,
                    "method": method,
                    "errors_discovered": disc,
                    "errors_per_document": disc / n_rev,
                    "error_recall": disc / total_err,
                })
            # Random
            discs = [sum(r["gold_verifiable_errors"] for r in rng.sample(selected, n_rev)) for _ in range(2000)]
            budget_rows.append({
                "model": label,
                "budget_fraction": frac,
                "documents_reviewed": n_rev,
                "method": "random",
                "errors_discovered": float(np.mean(discs)),
                "errors_per_document": float(np.mean(discs)) / n_rev,
                "error_recall": float(np.mean(discs)) / total_err,
            })

    # Partial Spearman correlations per model
    partial_rows = []
    for label in MODEL_LABEL.values():
        selected = [r for r in rows if r["model"] == label]
        b = np.array([r["certificate_bound"] for r in selected], dtype=float)
        e = np.array([r["gold_verifiable_errors"] for r in selected], dtype=float)
        nr = np.array([r["n_relations"] for r in selected], dtype=float)
        ni = np.array([r["n_entities"] + r["n_relations"] for r in selected], dtype=float)
        rho_raw, p_raw = spearmanr(b, e)
        rho_vol, p_vol = spearmanr(nr, e)
        rho_bv, _ = spearmanr(b, nr)
        pr_rel, pp_rel = partial_spearman(b, e, nr)
        pr_item, pp_item = partial_spearman(b, e, ni)
        partial_rows.append({
            "model": label,
            "raw_spearman_bound_err": float(rho_raw),
            "raw_p": float(p_raw),
            "spearman_nrel_err": float(rho_vol),
            "spearman_bound_nrel": float(rho_bv),
            "partial_spearman_ctrl_nrel": pr_rel,
            "partial_p_ctrl_nrel": pp_rel,
            "partial_spearman_ctrl_items": pr_item,
            "partial_p_ctrl_items": pp_item,
        })

    # Per-volume-bin Spearman correlation (pooled across 4 models)
    bins = [(1, 5), (6, 10), (11, 15), (16, 20), (21, 25), (26, 10**9)]
    bin_rows = []
    for lo, hi in bins:
        sel = [r for r in rows if lo <= r["n_relations"] <= hi]
        b = [r["certificate_bound"] for r in sel]
        e = [r["gold_verifiable_errors"] for r in sel]
        if len(set(b)) > 1:
            rho, p = spearmanr(b, e)
        else:
            rho, p = math.nan, math.nan
        # Also compare mean errors when bound > 0 vs bound == 0 inside the same bin
        pos = [r["gold_verifiable_errors"] for r in sel if r["certificate_bound"] > 0]
        zero = [r["gold_verifiable_errors"] for r in sel if r["certificate_bound"] == 0]
        bin_rows.append({
            "bin": f"{lo}-{hi}" if hi < 10**9 else f"{lo}+",
            "n_pairs": len(sel),
            "spearman_bound_err": float(rho) if not math.isnan(rho) else None,
            "p_value": float(p) if not math.isnan(p) else None,
            "mean_err_when_fired": float(np.mean(pos)) if pos else None,
            "mean_err_when_zero": float(np.mean(zero)) if zero else None,
            "n_fired": len(pos),
            "n_zero": len(zero),
        })

    return {"review_budget": budget_rows, "partial_correlations": partial_rows, "within_bin": bin_rows}


def cluster_bootstrap_validation() -> dict:
    """Document-level cluster bootstrap 95% CIs for all constraint validation settings."""
    rng = np.random.default_rng(20261207)
    B = 5000

    # Helper: given dict doc_idx -> (checkable, sound), bootstrap over doc_ids
    def boot(doc_counts: dict[int, tuple[int, int]], doc_universe: list[int]) -> dict:
        chk = np.array([doc_counts.get(d, (0, 0))[0] for d in doc_universe], dtype=float)
        snd = np.array([doc_counts.get(d, (0, 0))[1] for d in doc_universe], dtype=float)
        tot_chk = int(chk.sum())
        tot_snd = int(snd.sum())
        cp_lo, cp_hi = clopper_pearson(tot_snd, tot_chk)
        n = len(doc_universe)
        rates = []
        for _ in range(B):
            sample_idx = rng.integers(0, n, size=n)
            c = chk[sample_idx].sum()
            if c > 0:
                rates.append(snd[sample_idx].sum() / c)
        return {
            "validated": tot_snd,
            "checkable": tot_chk,
            "rate": tot_snd / tot_chk if tot_chk else math.nan,
            "clopper_pearson_ci95": [cp_lo, cp_hi],
            "cluster_bootstrap_ci95": [float(np.quantile(rates, 0.025)), float(np.quantile(rates, 0.975))],
            "n_clusters": n,
        }

    # 1. In-source empirical (4 models, 297 docs)
    emp_doc = defaultdict(lambda: [0, 0])
    # 2. Hold-out (4 models, 300 docs)
    fold_even = [i for i in range(len(DOCS)) if i % 2 == 0]
    fold_odd = [i for i in range(len(DOCS)) if i % 2 == 1]
    even_sig = derive_signatures(fold_even)
    odd_sig = derive_signatures(fold_odd)
    hold_doc = defaultdict(lambda: [0, 0])
    # 3. Schema-only (4 models, 300 docs)
    sch_doc = defaultdict(lambda: [0, 0])
    # 4. Definitional (4 models, 300 docs)
    def_doc = defaultdict(lambda: [0, 0])
    # 4b. Candidate functional clashes (4 models, 297 common docs)
    func_doc = defaultdict(lambda: [0, 0])

    for m in MODELS:
        for i in range(len(DOCS)):
            ext = load(m, i)
            if not valid_output(ext):
                continue
            doc = DOCS[i]
            if i in COMMON:
                v, et = find_violations(ext, EMPIRICAL, "empirical")
                v, _ = validate_against_gold(v, et, doc)
                for x in v:
                    if x["checkable"]:
                        emp_doc[i][0] += 1
                        emp_doc[i][1] += int(x["sound"])
                grels = gold_relation_ids(doc)
                for fv in find_functional_violations(ext):
                    h_al = align_gold_entity(fv["h"], doc)
                    ta = align_gold_entity(fv["t"], doc)
                    tb = align_gold_entity(fv["t2"], doc)
                    if not h_al["candidate_ids"] or not ta["candidate_ids"] or not tb["candidate_ids"]:
                        continue
                    pa = any((hi, fv["pid"], ti) in grels for hi in h_al["candidate_ids"] for ti in ta["candidate_ids"])
                    pb = any((hi, fv["pid"], ti) in grels for hi in h_al["candidate_ids"] for ti in tb["candidate_ids"])
                    func_doc[i][0] += 1
                    func_doc[i][1] += int(not (pa and pb))
            # Hold-out
            hsig = even_sig if i % 2 == 1 else odd_sig
            v, et = find_violations(ext, hsig, "empirical")
            v, _ = validate_against_gold(v, et, doc)
            for x in v:
                if x["checkable"]:
                    hold_doc[i][0] += 1
                    hold_doc[i][1] += int(x["sound"])
            # Schema-only
            v, et = find_violations(ext, SCHEMA, "empirical")
            v, _ = validate_against_gold(v, et, doc)
            for x in v:
                if x["checkable"]:
                    sch_doc[i][0] += 1
                    sch_doc[i][1] += int(x["sound"])
            # Definitional
            v, et = find_violations(ext, EMPIRICAL, "definitional")
            v, _ = validate_against_gold(v, et, doc)
            for x in v:
                if x["checkable"]:
                    def_doc[i][0] += 1
                    def_doc[i][1] += int(x["sound"])

    # 5. SciERC (from per_document CSV)
    scierc_csv = Path(ROOT) / "result" / "scierc" / "per_document_Qwen__Qwen2.5-32B-Instruct.csv"
    scierc_doc = {}
    scierc_universe = []
    with scierc_csv.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            d_key = f"{row['split']}:{row['document_index']}"
            scierc_universe.append(d_key)
            scierc_doc[d_key] = (int(row["checkable"]), int(row["validated"]))

    return {
        "in_source_empirical": boot({k: tuple(v) for k, v in emp_doc.items()}, COMMON),
        "holdout_2fold": boot({k: tuple(v) for k, v in hold_doc.items()}, list(range(len(DOCS)))),
        "schema_only": boot({k: tuple(v) for k, v in sch_doc.items()}, list(range(len(DOCS)))),
        "definitional": boot({k: tuple(v) for k, v in def_doc.items()}, list(range(len(DOCS)))),
        "functional_candidates": boot({k: tuple(v) for k, v in func_doc.items()}, COMMON),
        "scierc": boot(scierc_doc, scierc_universe),
    }


def accounting_diagnostics() -> dict:
    # 1. Qwen2.5-7B absent 53 docs
    q7 = "Qwen/Qwen2.5-7B-Instruct"
    present = []
    absent = []
    for i in range(len(DOCS)):
        p = Path(ROOT) / "result" / "extractions" / safe(q7) / f"{i:04d}.json"
        if p.exists():
            present.append(i)
        else:
            absent.append(i)

    # 2. GLM concise prompt doc(s)
    glm = "THUDM/GLM-4-32B-0414"
    glm_concise = []
    for i in range(len(DOCS)):
        ext = load(glm, i)
        if ext and ext.get("_concise_output"):
            glm_concise.append({"doc_index": i, "title": DOCS[i].get("title", ""), "max_tokens": ext.get("_max_tokens")})

    # 3. GLM 32% detectable share vs other models
    model_diag = {}
    for m in [*MODELS, glm]:
        indices = COMMON if m in MODELS else list(range(len(DOCS)))
        tot_err = det_err = ent_err = rel_err = ent_det = rel_det = n_rel = n_viols = 0
        rel_pid_counts = Counter()
        viol_pid_counts = Counter()
        for i in indices:
            ext = load(m, i)
            if not valid_output(ext):
                continue
            rels = emitted_relations(ext)
            n_rel += len(rels)
            for _, pid, _ in rels:
                rel_pid_counts[pid] += 1
            v, _ = find_violations(ext, EMPIRICAL, "empirical")
            n_viols += len(v)
            for x in v:
                viol_pid_counts[x["pid"]] += 1
            inv = set().union(*(x["he"] for x in v)) if v else set()
            errs = gold_error_records(ext, DOCS[i])["errors"]
            for e in errs:
                tot_err += 1
                is_det = e["item"] in inv
                det_err += int(is_det)
                if e["category"] == "entity_type":
                    ent_err += 1
                    ent_det += int(is_det)
                else:
                    rel_err += 1
                    rel_det += int(is_det)
        model_diag[m.split("/")[-1]] = {
            "n_relations": n_rel,
            "n_violations": n_viols,
            "violations_per_relation": n_viols / n_rel,
            "total_errors": tot_err,
            "detectable_share": det_err / tot_err,
            "entity_type_errors": ent_err,
            "entity_type_share_of_errors": ent_err / tot_err,
            "entity_type_detectable_rate": ent_det / ent_err if ent_err else 0.0,
            "relation_errors": rel_err,
            "relation_detectable_rate": rel_det / rel_err if rel_err else 0.0,
            "top_viol_pids": viol_pid_counts.most_common(5),
        }

    # 4. 2,755 unique hyperedges vs 2,769 violation records
    dup_records = []
    tot_raw = tot_uniq = 0
    for m in MODELS:
        for i in COMMON:
            ext = load(m, i)
            v, _ = find_violations(ext, EMPIRICAL, "empirical")
            raw_n = len(v)
            uniq_n = len({x["he"] for x in v})
            tot_raw += raw_n
            tot_uniq += uniq_n
            if raw_n != uniq_n:
                dup_records.append({"model": MODEL_LABEL[m], "doc_index": i, "raw": raw_n, "unique": uniq_n, "diff": raw_n - uniq_n})

    # 5. Schema abstention & ambiguous-entity-name abstention + permutation-invariance test
    abstention_summary = {}
    perm_invariance_ok = True
    for m in [q7, *MODELS, glm]:
        valid_c = invalid_c = ambig_docs_c = ambig_names_c = abstained_rels_c = 0
        for i in range(len(DOCS)):
            ext = load(m, i)
            if ext is None:
                continue
            if not is_valid_extraction(ext):
                invalid_c += 1
                continue
            valid_c += 1
            _, amb = extract_entity_types(ext)
            if amb:
                ambig_docs_c += 1
                ambig_names_c += len(amb)
                abstained_rels_c += sum(
                    1 for rel in ext.get("relations", [])
                    if isinstance(rel, dict)
                    and NAME2PID.get(rel.get("relation"))
                    and (norm(rel.get("head")) in amb or norm(rel.get("tail")) in amb)
                )
            # Verify entity-order invariance explicitly
            v_fwd, _ = find_violations(ext, EMPIRICAL, "empirical")
            ext_rev = dict(ext, entities=list(reversed(ext["entities"])))
            v_rev, _ = find_violations(ext_rev, EMPIRICAL, "empirical")
            if maximum_disjoint_lower_bound([x["he"] for x in v_fwd]) != maximum_disjoint_lower_bound([x["he"] for x in v_rev]):
                perm_invariance_ok = False
        abstention_summary[m.split("/")[-1]] = {
            "valid": valid_c,
            "schema_abstained": invalid_c,
            "ambiguous_name_docs": ambig_docs_c,
            "ambiguous_entity_names": ambig_names_c,
            "abstained_ambiguous_relations": abstained_rels_c,
        }

    return {
        "qwen7b_present_count": len(present),
        "qwen7b_absent_count": len(absent),
        "qwen7b_absent_min_max": [min(absent), max(absent)] if absent else [],
        "qwen7b_absent_first_20": absent[:20],
        "qwen7b_absent_in_0_99": sum(i < 100 for i in absent),
        "qwen7b_absent_in_100_299": sum(i >= 100 for i in absent),
        "glm_concise_docs": glm_concise,
        "glm_vs_others": model_diag,
        "dedup_check": {
            "total_raw_violations": tot_raw,
            "total_unique_hyperedges": tot_uniq,
            "diff": tot_raw - tot_uniq,
            "affected_doc_model_pairs": len(dup_records),
            "details": dup_records,
        },
        "abstention_and_invariance": {
            "entity_order_invariance_passed": perm_invariance_ok,
            "per_model": abstention_summary,
        },
    }


def audit_supplement_diagnostics(rows: list[dict]) -> dict:
    """Reproducible supplementary diagnostics:
    1. Side-by-side signature source comparison (empirical, schema-only, definitional) on 297 common docs.
    2. Within-volume-stratum triage & two-stage volume-then-bound tie-breaking.
    3. K=5 self-consistency threshold sweep (tau in {2,3,4,5}) for FPR sensitivity.
    4. Document-level certificate bound distribution across all five evaluated models.
    """
    from itertools import product

    schema_ht = {
        "P131": ({"LOC", "ORG", "MISC", "PER"}, {"LOC"}),
        "P17":  ({"LOC", "ORG", "MISC", "PER"}, {"LOC"}),
        "P27":  ({"PER"}, {"LOC"}),
        "P150": ({"LOC"}, {"LOC"}),
        "P800": ({"PER", "ORG"}, {"MISC", "ORG"}),
        "P527": ({"MISC", "ORG", "LOC"}, {"MISC", "ORG", "LOC", "PER"}),
        "P361": ({"MISC", "ORG", "LOC", "PER"}, {"MISC", "ORG", "LOC"}),
        "P175": ({"MISC"}, {"PER", "ORG"}),
        "P577": ({"MISC", "ORG"}, {"TIME"}),
        "P1344": ({"PER", "ORG"}, {"MISC", "ORG"}),
        "P710": ({"MISC", "ORG"}, {"PER", "ORG"}),
        "P463": ({"PER", "ORG"}, {"ORG"}),
        "P1001": ({"MISC", "ORG", "LOC"}, {"LOC", "ORG"}),
        "P495": ({"MISC", "ORG", "PER"}, {"LOC"}),
        "P569": ({"PER"}, {"TIME"}),
        "P161": ({"MISC"}, {"PER"}),
        "P571": ({"ORG", "MISC", "LOC"}, {"TIME"}),
        "P264": ({"PER", "ORG", "MISC"}, {"ORG"}),
    }
    schema_sigs = {pid: {"signatures": [list(p) for p in product(hs, ts)]} for pid, (hs, ts) in schema_ht.items()}

    # 1. Signature source comparison on 297 common docs (4 primary models)
    sig_comp = {}
    for label, sigs, mode in [
        ("empirical_18", EMPIRICAL, "empirical"),
        ("schema_only_18", schema_sigs, "empirical"),
        ("definitional_5", EMPIRICAL, "definitional"),
    ]:
        tot_pairs = firing = tot_bound = chk_ok = chk_tot = det_err = tot_err = 0
        per_m = {}
        for m in MODELS:
            m_b = m_f = m_det = m_err = m_ok = m_tot = 0
            for idx in COMMON:
                ext = load(m, idx)
                doc = DOCS[idx]
                v, etype = find_violations(ext, sigs, mode)
                b = maximum_disjoint_lower_bound([x["he"] for x in v])
                val_recs, _ = validate_against_gold(v, etype, doc)
                ok = sum(1 for r in val_recs if r["checkable"] and r["sound"])
                tot = sum(1 for r in val_recs if r["checkable"])
                errs = gold_error_records(ext, doc)["errors"]
                v_atoms = set().union(*(x["he"] for x in v)) if v else set()
                det = sum(1 for e in errs if e["item"] in v_atoms)
                m_b += b
                m_f += int(b > 0)
                m_ok += ok
                m_tot += tot
                m_det += det
                m_err += len(errs)
            tot_pairs += len(COMMON)
            firing += m_f
            tot_bound += m_b
            chk_ok += m_ok
            chk_tot += m_tot
            det_err += m_det
            tot_err += m_err
            per_m[MODEL_LABEL[m]] = {
                "firing_rate": m_f / len(COMMON),
                "total_bound": m_b,
                "mean_bound": m_b / len(COMMON),
                "validated": m_ok,
                "checkable": m_tot,
                "validation_rate": m_ok / m_tot if m_tot else 1.0,
                "detectable_errors": m_det,
                "total_gold_errors": m_err,
                "detectable_share": m_det / m_err if m_err else 0.0,
            }
        sig_comp[label] = {
            "pairs": tot_pairs,
            "firing_pairs": firing,
            "firing_rate": firing / tot_pairs,
            "total_bound": tot_bound,
            "mean_bound": tot_bound / tot_pairs,
            "validated": chk_ok,
            "checkable": chk_tot,
            "validation_rate": chk_ok / chk_tot if chk_tot else 1.0,
            "detectable_errors": det_err,
            "total_gold_errors": tot_err,
            "detectable_share": det_err / tot_err if tot_err else 0.0,
            "per_model": per_m,
        }

    # 2. Within-volume-stratum triage & two-stage tie-breaking
    by_model = defaultdict(list)
    for r in rows:
        by_model[r["model"]].append(r)

    def _expected_top_k_by_key(items: list[dict], k: int, key_fn) -> float:
        ordered = sorted(items, key=key_fn, reverse=True)
        cutoff = key_fn(ordered[k - 1])
        above = [x for x in items if key_fn(x) > cutoff]
        at_cut = [x for x in items if key_fn(x) == cutoff]
        rem = k - len(above)
        return (sum(x["gold_verifiable_errors"] for x in above)
                + rem * float(np.mean([x["gold_verifiable_errors"] for x in at_cut]))) / k

    strat_triage = {}
    for k in [25, 50, 100]:
        vol_only_vals, vol_bound_vals, q_rand_vals, q_bound_vals = [], [], [], []
        for m, mrows in sorted(by_model.items()):
            vol_only_vals.append(_expected_top_k_by_key(mrows, k, lambda x: x["n_relations"]))
            vol_bound_vals.append(_expected_top_k_by_key(mrows, k, lambda x: (x["n_relations"], x["certificate_bound"])))
            s_vol = sorted(mrows, key=lambda x: x["n_relations"])
            qs = np.array_split(s_vol, 4)
            q_ks = [k // 4 + (1 if i < k % 4 else 0) for i in range(4)]
            qr_tot = qb_tot = 0.0
            for q_arr, qk in zip(qs, q_ks):
                ql = list(q_arr)
                qr_tot += qk * float(np.mean([x["gold_verifiable_errors"] for x in ql]))
                qb_tot += qk * _expected_top_k_by_key(ql, qk, lambda x: x["certificate_bound"])
            q_rand_vals.append(qr_tot / k)
            q_bound_vals.append(qb_tot / k)
        strat_triage[f"k={k}"] = {
            "vol_only_mean": float(np.mean(vol_only_vals)),
            "vol_then_bound_mean": float(np.mean(vol_bound_vals)),
            "two_stage_delta": float(np.mean(vol_bound_vals) - np.mean(vol_only_vals)),
            "within_quartile_random": float(np.mean(q_rand_vals)),
            "within_quartile_bound": float(np.mean(q_bound_vals)),
            "within_quartile_delta": float(np.mean(q_bound_vals) - np.mean(q_rand_vals)),
        }
    q4_top25 = {}
    for m, mrows in sorted(by_model.items()):
        q4 = list(np.array_split(sorted(mrows, key=lambda x: x["n_relations"]), 4)[3])
        rm = float(np.mean([x["gold_verifiable_errors"] for x in q4]))
        bm = _expected_top_k_by_key(q4, 25, lambda x: x["certificate_bound"])
        q4_top25[m] = {"q4_random": rm, "q4_bound_top25": bm, "delta": bm - rm}
    strat_triage["q4_top25_per_model"] = q4_top25

    # 3. K=5 SC threshold sensitivity sweep (tau in {2, 3, 4, 5})
    docs50 = DOCS[:50]
    holdout_sigs = derive_signatures(range(50, len(DOCS)))
    sc_sweep = {}
    for tau in [2, 3, 4, 5]:
        t_rows = []
        for model in RESAMPLE_MODELS:
            total_err = both_det = cert_only = sc_only = corr_tot = corr_sc = corr_cert = 0
            for idx, doc in enumerate(docs50):
                b = load(model, idx)
                decodes = []
                for kk in range(5):
                    p = Path(ROOT) / "result" / "resample" / safe(model) / f"{idx:04d}_{kk}.json"
                    if p.exists():
                        try:
                            dd = json.loads(p.read_text(encoding="utf-8"))
                            if is_valid_extraction(dd):
                                decodes.append(dd)
                        except json.JSONDecodeError:
                            pass
                if not is_valid_extraction(b) or len(decodes) != 5:
                    continue
                rel_sets = [{relation_key(r) for r in d.get("relations", []) if isinstance(r, dict) and relation_key(r)[1]} for d in decodes]
                ent_sets = [entity_type_keys(d) for d in decodes]
                v, etype = find_violations(b, holdout_sigs, "empirical")
                cert_items = set().union(*(x["he"] for x in v)) if v else set()
                for e in gold_error_records(b, doc)["errors"]:
                    freq = error_recurrence(e, rel_sets, ent_sets)
                    sc_det = freq < tau
                    c_det = e["item"] in cert_items
                    total_err += 1
                    if c_det and sc_det:
                        both_det += 1
                    elif c_det:
                        cert_only += 1
                    elif sc_det:
                        sc_only += 1
                grel = gold_relation_ids(doc)
                for name, et in etype.items():
                    al = align_gold_entity(name, doc)
                    if al["gold_type"] is not None and al["gold_type"] == et:
                        corr_tot += 1
                        if f"E:{name}" in cert_items:
                            corr_cert += 1
                        if sum((name, et) in es for es in ent_sets) < tau:
                            corr_sc += 1
                for h, pid, t in emitted_relations(b):
                    ha, ta = align_gold_entity(h, doc), align_gold_entity(t, doc)
                    if not ha["candidate_ids"] or not ta["candidate_ids"]:
                        continue
                    if any((hi, pid, ti) in grel for hi in ha["candidate_ids"] for ti in ta["candidate_ids"]):
                        corr_tot += 1
                        if f"R:{h}|{pid}|{t}" in cert_items:
                            corr_cert += 1
                        if sum((h, pid, t) in rs for rs in rel_sets) < tau:
                            corr_sc += 1
            sc_tot = both_det + sc_only
            cert_tot = both_det + cert_only
            t_rows.append({
                "model": model.split("/")[-1],
                "total_gold_errors": total_err,
                "sc_recall": sc_tot / total_err,
                "sc_fpr": corr_sc / corr_tot,
                "cert_recall": cert_tot / total_err,
                "cert_coimplicated_rate": corr_cert / corr_tot,
                "cert_only_count": cert_only,
                "cert_only_pp": 100.0 * cert_only / total_err,
            })
        sc_sweep[f"lt_{tau}_of_5"] = t_rows

    # 4. Document-level bound distribution across all 5 models
    bound_dist = {}
    for m, mrows in sorted(by_model.items()):
        bounds = [r["certificate_bound"] for r in mrows]
        c = Counter(bounds)
        n = len(bounds)
        bound_dist[m] = {
            "n_docs": n,
            "b0": c.get(0, 0), "b0_pct": 100.0 * c.get(0, 0) / n,
            "b1": c.get(1, 0), "b1_pct": 100.0 * c.get(1, 0) / n,
            "b2": c.get(2, 0), "b2_pct": 100.0 * c.get(2, 0) / n,
            "b_ge2": sum(v for k, v in c.items() if k >= 2),
            "b_ge2_pct": 100.0 * sum(v for k, v in c.items() if k >= 2) / n,
            "b_ge3": sum(v for k, v in c.items() if k >= 3),
            "b_ge3_pct": 100.0 * sum(v for k, v in c.items() if k >= 3) / n,
            "max": max(bounds),
        }
    glm_bounds = []
    for idx in range(len(DOCS)):
        ext = load("THUDM/GLM-4-32B-0414", idx)
        if ext is not None and is_valid_extraction(ext):
            v, _ = find_violations(ext, EMPIRICAL, "empirical")
            glm_bounds.append(maximum_disjoint_lower_bound([x["he"] for x in v]))
    c = Counter(glm_bounds)
    n = len(glm_bounds)
    bound_dist["GLM-4-32B"] = {
        "n_docs": n,
        "b0": c.get(0, 0), "b0_pct": 100.0 * c.get(0, 0) / n,
        "b1": c.get(1, 0), "b1_pct": 100.0 * c.get(1, 0) / n,
        "b2": c.get(2, 0), "b2_pct": 100.0 * c.get(2, 0) / n,
        "b_ge2": sum(v for k, v in c.items() if k >= 2),
        "b_ge2_pct": 100.0 * sum(v for k, v in c.items() if k >= 2) / n,
        "b_ge3": sum(v for k, v in c.items() if k >= 3),
        "b_ge3_pct": 100.0 * sum(v for k, v in c.items() if k >= 3) / n,
        "max": max(glm_bounds),
    }

    # 5. Table IV 50/45-doc cluster-bootstrap 95% CIs (5,000 resamples)
    rng_t4 = np.random.default_rng(42)
    t4_cis = {}
    for model in RESAMPLE_MODELS:
        per_doc_t4 = []
        for idx, doc in enumerate(docs50):
            b = load(model, idx)
            decodes = []
            for kk in range(5):
                p = Path(ROOT) / "result" / "resample" / safe(model) / f"{idx:04d}_{kk}.json"
                if p.exists():
                    try:
                        dd = json.loads(p.read_text(encoding="utf-8"))
                        if is_valid_extraction(dd):
                            decodes.append(dd)
                    except json.JSONDecodeError:
                        pass
            if not is_valid_extraction(b) or len(decodes) != 5:
                continue
            rel_sets = [{relation_key(r) for r in d.get("relations", []) if isinstance(r, dict) and relation_key(r)[1]} for d in decodes]
            ent_sets = [entity_type_keys(d) for d in decodes]
            v, etype = find_violations(b, holdout_sigs, "empirical")
            cert_items = set().union(*(x["he"] for x in v)) if v else set()
            d_err = d_co = d_corr = d_corr_sc = d_corr_cert = 0
            for e in gold_error_records(b, doc)["errors"]:
                freq = error_recurrence(e, rel_sets, ent_sets)
                d_err += 1
                if (e["item"] in cert_items) and (freq < 3):
                    d_co += 1
            grel = gold_relation_ids(doc)
            for name, et in etype.items():
                al = align_gold_entity(name, doc)
                if al["gold_type"] is not None and al["gold_type"] == et:
                    d_corr += 1
                    if f"E:{name}" in cert_items:
                        d_corr_cert += 1
                    if sum((name, et) in es for es in ent_sets) < 3:
                        d_corr_sc += 1
            for h, pid, t in emitted_relations(b):
                ha, ta = align_gold_entity(h, doc), align_gold_entity(t, doc)
                if not ha["candidate_ids"] or not ta["candidate_ids"]:
                    continue
                if any((hi, pid, ti) in grel for hi in ha["candidate_ids"] for ti in ta["candidate_ids"]):
                    d_corr += 1
                    if f"R:{h}|{pid}|{t}" in cert_items:
                        d_corr_cert += 1
                    if sum((h, pid, t) in rs for rs in rel_sets) < 3:
                        d_corr_sc += 1
            per_doc_t4.append((d_err, d_co, d_corr, d_corr_sc, d_corr_cert))
        arr = np.array(per_doc_t4, dtype=float)
        idx_b = rng_t4.integers(0, len(arr), size=(5000, len(arr)))
        sums = arr[idx_b].sum(axis=1)
        co_pp = 100.0 * sums[:, 1] / sums[:, 0]
        sc_fpr = 100.0 * sums[:, 3] / sums[:, 2]
        cert_co = 100.0 * sums[:, 4] / sums[:, 2]
        t4_cis[model.split("/")[-1]] = {
            "n_docs": int(len(arr)),
            "cert_only_pp_ci95": [float(np.quantile(co_pp, 0.025)), float(np.quantile(co_pp, 0.975))],
            "sc_fpr_pct_ci95": [float(np.quantile(sc_fpr, 0.025)), float(np.quantile(sc_fpr, 0.975))],
            "cert_coimpl_pct_ci95": [float(np.quantile(cert_co, 0.025)), float(np.quantile(cert_co, 0.975))],
        }

    return {
        "signature_source_comparison": sig_comp,
        "within_volume_stratum_triage": strat_triage,
        "sc_threshold_sensitivity": sc_sweep,
        "bound_distribution": bound_dist,
        "table4_cluster_bootstrap_95": t4_cis,
    }


def main() -> None:
    rows, _, _ = document_rows()
    results = {
        "intersection_297": check_intersection(),
        "base_rate_control": base_rate_control(),
        "noncircular_self_consistency": noncircular_self_consistency(),
        "volume_triage_and_partial": volume_triage_and_partial(rows),
        "cluster_bootstrap_validation": cluster_bootstrap_validation(),
        "accounting_diagnostics": accounting_diagnostics(),
        "audit_supplement": audit_supplement_diagnostics(rows),
    }
    out_path = OUT / "round2_analysis.json"
    out_path.write_text(json.dumps(results, indent=2, sort_keys=False), encoding="utf-8")
    print(f"Wrote {out_path.relative_to(ROOT)}")
    print("ROUND2_ANALYSIS_OK")


if __name__ == "__main__":
    main()
