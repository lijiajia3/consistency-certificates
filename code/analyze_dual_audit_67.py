#!/usr/bin/env python3
"""Offline inter-annotator agreement (IAA) and gold-error audit for the 67-row dual audit.

Reads ``result/revision/gold_id_manual_audit_67_dual.csv``, ``data/redocred_dev_300.json``,
and the cached model extractions under ``result/extractions/``. Outputs exact agreement
statistics, Cohen's kappa with 33-document cluster-bootstrap 95% CIs (B=5,000),
descriptive conditional exact-ID agreement on the jointly resolved subset (both raw and
after two Annotator-2-confirmed clerical fixes), and gold-measured error verification.
"""

from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DUAL_CSV = ROOT / "result" / "revision" / "gold_id_manual_audit_67_dual.csv"
GOLD_JSON = ROOT / "data" / "redocred_dev_300.json"
OUT_JSON = ROOT / "result" / "revision" / "dual_audit_67_iaa.json"

MODEL_DIRS = {
    "Qwen2.5-14B": "Qwen__Qwen2.5-14B-Instruct",
    "Qwen2.5-32B": "Qwen__Qwen2.5-32B-Instruct",
    "Qwen2.5-72B": "Qwen__Qwen2.5-72B-Instruct",
    "DeepSeek-V3": "deepseek-ai__DeepSeek-V3",
}


def norm_name(s: str) -> str:
    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in str(s)).split())


def cohens_kappa(y1: list[str], y2: list[str]) -> tuple[float, float, float]:
    n = len(y1)
    po = sum(1 for a, b in zip(y1, y2) if a == b) / n
    c1 = Counter(y1)
    c2 = Counter(y2)
    pe = sum((c1[k] / n) * (c2[k] / n) for k in set(c1) | set(c2))
    kappa = 1.0 if abs(1.0 - pe) < 1e-12 else (po - pe) / (1.0 - pe)
    return po, pe, kappa


def doc_cluster_bootstrap_kappa_ci(
    rows: list[dict[str, str]],
    fn1,
    fn2,
    n_boot: int = 5000,
    seed: int = 42,
) -> tuple[float, float]:
    by_doc: dict[int, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_doc[int(r["document_index"])].append(r)
    doc_keys = sorted(by_doc.keys())
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        samp = [rng.choice(doc_keys) for _ in range(len(doc_keys))]
        sub = [r for d in samp for r in by_doc[d]]
        _, _, k = cohens_kappa([fn1(r) for r in sub], [fn2(r) for r in sub])
        vals.append(k)
    vals.sort()
    return vals[int(0.025 * n_boot)], vals[int(0.975 * n_boot)]


def verify_gold_errors(
    rows: list[dict[str, str]],
    gold_docs: list[dict],
    head_col: str,
    tail_col: str,
    out_col: str,
    subset_indices: list[int] | None = None,
) -> dict:
    indices = subset_indices if subset_indices is not None else list(range(len(rows)))
    ext_cache: dict[tuple[str, int], dict[str, str]] = {}
    resolved = 0
    rel_absent = 0
    rel_present_type_err = 0
    gold_correct = 0
    for i in indices:
        rec = rows[i]
        if rec[out_col] != "RESOLVED_TO_GOLD_ID":
            continue
        vh = rec[head_col].strip()
        vt = rec[tail_col].strip()
        if not (vh.isdigit() and vt.isdigit()):
            continue
        resolved += 1
        m = rec["model"]
        d = int(rec["document_index"])
        key = (m, d)
        if key not in ext_cache:
            ext = json.loads((ROOT / "result" / "extractions" / MODEL_DIRS[m] / f"{d:04d}.json").read_text())
            ext_cache[key] = {norm_name(e["name"]): e["type"] for e in ext.get("entities", [])}
        ht = ext_cache[key].get(norm_name(rec["head_emitted"]))
        tt = ext_cache[key].get(norm_name(rec["tail_emitted"]))
        doc = gold_docs[d]
        hi, ti = int(vh), int(vt)
        gh = {x["type"] for x in doc["vertexSet"][hi]}
        gt = {x["type"] for x in doc["vertexSet"][ti]}
        gold_rels = {(lb["h"], lb["r"], lb["t"]) for lb in doc["labels"]}
        rel_in = (hi, rec["relation_id"], ti) in gold_rels
        if not rel_in:
            rel_absent += 1
        elif (ht not in gh) or (tt not in gt):
            rel_present_type_err += 1
        else:
            gold_correct += 1
    confirmed = rel_absent + rel_present_type_err
    return {
        "resolved": resolved,
        "confirmed_gold_errors": confirmed,
        "rel_absent": rel_absent,
        "rel_present_type_error": rel_present_type_err,
        "gold_correct": gold_correct,
    }


def main() -> None:
    with DUAL_CSV.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 67, len(rows)
    gold_docs = json.loads(GOLD_JSON.read_text(encoding="utf-8"))

    unique_docs = len({int(r["document_index"]) for r in rows})
    pre_matched_one = sum(
        1 for r in rows
        if (r["head_status"] in ("exact_unique", "containment_unique"))
        ^ (r["tail_status"] in ("exact_unique", "containment_unique"))
    )

    f_a1_out = lambda r: r["a1_manual_outcome"].strip()
    f_a2_out = lambda r: r["a2_manual_outcome"].strip()
    f_a1_bin = lambda r: "RESOLVED" if r["a1_manual_outcome"].strip() == "RESOLVED_TO_GOLD_ID" else "UNRESOLVED"
    f_a2_bin = lambda r: "RESOLVED" if r["a2_manual_outcome"].strip() == "RESOLVED_TO_GOLD_ID" else "UNRESOLVED"

    def summarize(fn1, fn2) -> dict:
        s1 = [fn1(r) for r in rows]
        s2 = [fn2(r) for r in rows]
        po, pe, k = cohens_kappa(s1, s2)
        lo, hi = doc_cluster_bootstrap_kappa_ci(rows, fn1, fn2, n_boot=5000, seed=42)
        return {
            "agree": sum(1 for a, b in zip(s1, s2) if a == b),
            "total": len(s1),
            "percent_agreement": round(po * 100.0, 2),
            "pe": round(pe, 4),
            "kappa": round(k, 4),
            "doc_cluster_ci95": [round(lo, 4), round(hi, 4)],
        }

    joint_idx = [
        i for i in range(len(rows))
        if rows[i]["a1_manual_outcome"].strip() == "RESOLVED_TO_GOLD_ID"
        and rows[i]["a2_manual_outcome"].strip() == "RESOLVED_TO_GOLD_ID"
    ]
    joint_exact = sum(
        1 for i in joint_idx
        if (rows[i]["a1_verified_head_gold_id"].strip(), rows[i]["a1_verified_tail_gold_id"].strip())
        == (rows[i]["a2_verified_head_gold_id"].strip(), rows[i]["a2_verified_tail_gold_id"].strip())
    )
    joint_exact_raw = sum(
        1 for i in joint_idx
        if (rows[i]["a1_verified_head_gold_id"].strip(), rows[i]["a1_verified_tail_gold_id"].strip())
        == (rows[i]["a2_raw_head_gold_id"].strip(), rows[i]["a2_raw_tail_gold_id"].strip())
    )

    result = {
        "n_rows": len(rows),
        "unique_documents": unique_docs,
        "pre_matched_one_endpoint_rows": pre_matched_one,
        "a1_counts": dict(Counter(f_a1_out(r) for r in rows)),
        "a2_counts": dict(Counter(f_a2_out(r) for r in rows)),
        "three_class_outcome": summarize(f_a1_out, f_a2_out),
        "binary_resolvability": summarize(f_a1_bin, f_a2_bin),
        "jointly_resolved_count": len(joint_idx),
        "jointly_resolved_exact_pair_match": joint_exact,
        "jointly_resolved_exact_pair_pct": round(joint_exact / len(joint_idx) * 100.0, 2),
        "jointly_resolved_exact_pair_match_raw": joint_exact_raw,
        "jointly_resolved_exact_pair_pct_raw": round(joint_exact_raw / len(joint_idx) * 100.0, 2),
        "gold_errors_a1": verify_gold_errors(rows, gold_docs, "a1_verified_head_gold_id", "a1_verified_tail_gold_id", "a1_manual_outcome"),
        "gold_errors_a2": verify_gold_errors(rows, gold_docs, "a2_verified_head_gold_id", "a2_verified_tail_gold_id", "a2_manual_outcome"),
        "gold_errors_joint_a1_ids": verify_gold_errors(rows, gold_docs, "a1_verified_head_gold_id", "a1_verified_tail_gold_id", "a1_manual_outcome", joint_idx),
        "gold_errors_joint_a2_ids": verify_gold_errors(rows, gold_docs, "a2_verified_head_gold_id", "a2_verified_tail_gold_id", "a2_manual_outcome", joint_idx),
    }

    OUT_JSON.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    print("DUAL_AUDIT_67_OK")


if __name__ == "__main__":
    main()
