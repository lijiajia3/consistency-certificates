#!/usr/bin/env python3
"""Regenerate F8_complementary (non-circular all-errors comparison across 5 models)
and F9_triage (including volume baseline at 5%, 10%, 20% review budgets)."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "result" / "figs"
DATA = json.loads((ROOT / "result" / "revision" / "round2_analysis.json").read_text(encoding="utf-8"))

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.8,
    "pdf.fonttype": 42,
    "svg.fonttype": "none",
})


def save(fig, name: str) -> None:
    fig.tight_layout()
    for ext in ("pdf", "svg", "png"):
        fig.savefig(FIG / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_f8() -> None:
    rows = DATA["noncircular_self_consistency"]["per_model"]
    labels = [
        r["model"].replace("-Instruct", "").replace("-0414", "")
        for r in rows
    ]
    y = np.arange(len(rows))
    both = np.array([r["both_detected"] / r["total_gold_errors"] * 100 for r in rows])
    cert_only = np.array([r["cert_only"] / r["total_gold_errors"] * 100 for r in rows])
    sc_only = np.array([r["sc_only"] / r["total_gold_errors"] * 100 for r in rows])
    neither = np.array([r["neither"] / r["total_gold_errors"] * 100 for r in rows])

    fig, ax = plt.subplots(figsize=(5.6, 3.2))
    c_cert = "#1B7837"
    c_both = "#4393C3"
    c_sc = "#F4A582"
    c_none = "#E0E0E0"

    h = 0.58
    ax.barh(y, cert_only, height=h, color=c_cert, label="Cert. conflict set only (1 decode)")
    ax.barh(y, both, left=cert_only, height=h, color=c_both, label="Both methods")
    ax.barh(y, sc_only, left=cert_only + both, height=h, color=c_sc, label="Self-consistency only (K=5)")
    ax.barh(y, neither, left=cert_only + both + sc_only, height=h, color=c_none, label="Neither")

    for i in range(len(rows)):
        lbl_c = f"{cert_only[i]:.1f}%"
        ax.text(cert_only[i] / 2, y[i], lbl_c, ha="center", va="center",
                fontsize=6.0 if cert_only[i] < 8 else 7.0, color="white", fontweight="bold")
        ax.text(cert_only[i] + both[i] / 2, y[i], f"{both[i]:.0f}%", ha="center", va="center",
                fontsize=7.2, color="white", fontweight="bold")
        ax.text(cert_only[i] + both[i] + sc_only[i] / 2, y[i], f"{sc_only[i]:.0f}%", ha="center", va="center",
                fontsize=7.2, color="#333333")

    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of gold-measured emitted errors (50 docs; GLM-4-32B: 45 complete)")
    ax.set_title("Deployable hold-out certificate vs. K=5 self-consistency", loc="left", fontsize=9.0)
    ax.legend(fontsize=7.2, ncol=2, loc="upper center", bbox_to_anchor=(0.48, -0.22), frameon=False)
    save(fig, "F8_complementary")


def make_f9() -> None:
    import csv
    from scipy.stats import spearmanr

    per_doc_path = ROOT / "result" / "revision" / "per_document.csv"
    ds_b, ds_e = [], []
    with per_doc_path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["model"] == "DeepSeek-V3":
                ds_b.append(int(row["certificate_bound"]))
                ds_e.append(int(row["gold_verifiable_errors"]))
    rho = float(spearmanr(ds_b, ds_e).statistic)
    pr_ds = next(r["partial_spearman_ctrl_nrel"] for r in DATA["volume_triage_and_partial"]["partial_correlations"]
                 if r["model"] == "DeepSeek-V3")

    # 4-model mean errors per reviewed document at 5%, 10%, 20%
    budgets = [0.05, 0.10, 0.20]
    methods = [
        ("volume_relations", "Output volume (relations)", "#4D4D4D"),
        ("certificate", "Certificate bound", "#2166AC"),
        ("cross_model_disagreement", "Cross-model disagreement", "#E66101"),
        ("random", "Random selection", "#B2B2B2"),
    ]
    rb = DATA["volume_triage_and_partial"]["review_budget"]
    means = {m: [] for m, _, _ in methods}
    for frac in budgets:
        for m, _, _ in methods:
            vals = [r["errors_per_document"] for r in rb if r["method"] == m and abs(r["budget_fraction"] - frac) < 1e-6]
            means[m].append(float(np.mean(vals)))

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.4, 3.1))
    rng = np.random.RandomState(0)
    jt = np.array(ds_b) + rng.uniform(-0.16, 0.16, len(ds_b))
    a1.scatter(jt, ds_e, s=18, alpha=0.45, color="#2166AC", edgecolor="none")
    a1.set_xlabel("Certificate bound (per document)")
    a1.set_ylabel("Gold-verifiable emitted errors")
    a1.set_title(f"(a) DeepSeek-V3 ($\\rho$={rho:.2f}, partial $\\rho$={pr_ds:.2f})", loc="left", fontsize=9.0)

    x = np.arange(len(budgets))
    w = 0.19
    offsets = [-1.5 * w, -0.5 * w, 0.5 * w, 1.5 * w]
    for (m, lbl, col), off in zip(methods, offsets):
        bars = a2.bar(x + off, means[m], width=w, label=lbl, color=col)
        for bx, val in zip(x + off, means[m]):
            rounded = np.floor(val * 10.0 + 0.5 + 1e-9) / 10.0
            a2.text(bx, val + 0.25, f"{rounded:.1f}", ha="center", va="bottom", fontsize=6.2, color="#222222")
    a2.set_xticks(x)
    a2.set_xticklabels(["5% (15 docs)", "10% (30 docs)", "20% (60 docs)"])
    a2.set_ylabel("Errors per reviewed document")
    a2.set_ylim(0, 23.8)
    a2.set_yticks([0, 5, 10, 15, 20])
    a2.set_title("(b) Fixed-budget triage (4-model mean)", loc="left", fontsize=9.0)
    a2.legend(
        fontsize=6.5, ncol=2, loc="upper center", bbox_to_anchor=(0.52, 1.01),
        frameon=False, columnspacing=0.9, handletextpad=0.4,
    )
    save(fig, "F9_triage")


def make_f1():
    import os
    import shutil
    import subprocess
    import draw_figure1

    svg_path = FIG / "F1_concept.svg"
    pdf_path = FIG / "F1_concept.pdf"
    png_path = FIG / "F1_concept.png"
    draw_figure1.draw(svg_path)
    inkscape = draw_figure1.find_inkscape(None)
    exported = False
    if inkscape and Path(inkscape).exists():
        env = os.environ.copy()
        env.setdefault("HOME", "/tmp")
        env.setdefault("XDG_CONFIG_HOME", "/tmp/ink_cfg")
        env.setdefault("XDG_CACHE_HOME", "/tmp/ink_cache")
        try:
            subprocess.run([
                inkscape, str(svg_path), "--export-area-page", "--export-text-to-path",
                f"--export-filename={pdf_path}",
            ], check=True, env=env, timeout=25)
            subprocess.run([
                inkscape, str(svg_path), "--export-area-page", f"--export-dpi={draw_figure1.DPI}",
                "--export-background=#FFFFFF", "--export-background-opacity=1",
                f"--export-filename={png_path}",
            ], check=True, env=env, timeout=25)
            exported = True
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError, OSError):
            exported = False
    if not exported:
        import cairosvg
        cairosvg.svg2pdf(url=str(svg_path), write_to=str(pdf_path))
        cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), dpi=300)


if __name__ == "__main__":
    make_f1()
    make_f8()
    make_f9()
    print("UPDATED_F8_F9_OK")
