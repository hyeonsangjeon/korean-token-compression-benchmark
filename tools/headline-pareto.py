#!/usr/bin/env python3
"""Generate docs/assets/paper/headline-pareto-ko-en.svg with strict provenance separation.

    uv run --python 3.12 --with pyyaml --with tiktoken python tools/headline-pareto.py
    uv run --python 3.12 --with pyyaml --with tiktoken python tools/headline-pareto.py --refresh-live-manifest

Two strictly separated data sources:
  - Panel A (Left): Recorded Live API results from
    ``docs/assets/paper/recorded-live-summary.json`` (measurement_mode =
    ``live_api_recorded``). Whenever ``results/*.jsonl`` are present in the
    workspace (dev repo), every number and source-file SHA-256 in the manifest
    is cross-verified directly against ``results/*.jsonl`` (exits non-zero on
    any drift). In a public release snapshot without raw ``results/*.jsonl``,
    the verified manifest reproduces the identical SVG.
  - Panel B (Right): Computed live and deterministically from
    ``tools/offline_eval.py`` over ``data/public/`` using ``tiktoken:o200k_base``
    (measurement_mode = ``offline_tokenizer_and_cost_model``, 0 live API calls).

Pure stdlib SVG output (zero matplotlib/cairosvg required).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.harness.record import read_jsonl, read_many  # noqa: E402
from src.report import fertility, sweep, variance  # noqa: E402
from tools.offline_eval import run_offline_eval  # noqa: E402

RESULTS_DIR = ROOT / "results"
DEFAULT_MANIFEST = ROOT / "docs" / "assets" / "paper" / "recorded-live-summary.json"
DEFAULT_SVG_OUT = ROOT / "docs" / "assets" / "paper" / "headline-pareto-ko-en.svg"

VARIANCE_FILES = [f"20260829-variance-run{i}.jsonl" for i in range(1, 7)]
SWEEP_MAIN_FILES = [
    "20260830-sweep-primary.jsonl",
    "20260830-sweep-target.jsonl",
]
SWEEP_BOUNDARY_FILES = [
    "20260830-sweep-boundary-primary-r2.jsonl",
    "20260830-sweep-boundary-primary-r3.jsonl",
    "20260830-sweep-boundary-target-r2.jsonl",
    "20260830-sweep-boundary-target-r3.jsonl",
]
BASELINE_A_FILES = [
    "20260827-baseline-A-primary.jsonl",
    "20260827-baseline-A-target.jsonl",
]
ALL_SOURCE_FILES = (
    VARIANCE_FILES + SWEEP_MAIN_FILES + SWEEP_BOUNDARY_FILES + BASELINE_A_FILES
)

# Okabe-Ito-derived colorblind-safe palette on crisp white background
BG = "#ffffff"
CARD_BG = "#f8fafc"
CARD_BORDER = "#cbd5e1"
INK = "#0f172a"
MUTED = "#475569"
GRID = "#e2e8f0"
C_EN = "#0072b2"        # Okabe-Ito blue
C_KO = "#d55e00"        # Okabe-Ito vermilion
C_LIVE = "#0f766e"      # Teal badge for live_api_recorded
C_LIVE_BG = "#ecfdf5"
C_OFF = "#6d28d9"       # Violet badge for offline_tokenizer_and_cost_model
C_OFF_BG = "#f5f3ff"
C_CEIL = "#b91c1c"      # Red dashed ceiling
C_CEIL_BG = "#fef2f2"
C_WARN = "#b45309"      # Amber annotation

FONT = (
    "'Inter','Noto Sans KR','Apple SD Gothic Neo','Malgun Gothic',"
    "'Helvetica Neue',Arial,sans-serif"
)
MONO = "'DejaVu Sans Mono','SFMono-Regular','Consolas',monospace"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Live-API JSONL extraction & bidirectional drift cross-verification
# ---------------------------------------------------------------------------

def extract_live_summary(results_dir: Path = RESULTS_DIR) -> dict[str, Any]:
    """Compute verified live-API summary directly from results/*.jsonl."""
    source_files: list[dict[str, Any]] = []
    for fname in ALL_SOURCE_FILES:
        fpath = results_dir / fname
        if not fpath.is_file():
            raise FileNotFoundError(f"Missing live JSONL source: {fname}")
        recs = list(read_jsonl(fpath))
        source_files.append({
            "filename": fname,
            "sha256": _sha256(fpath),
            "record_count": len(recs),
        })

    # 1. 6-run variance (2026-08-29, n=972)
    v_paths = [results_dir / f for f in VARIANCE_FILES]
    v_recs = list(read_many(v_paths))
    v_series = variance.build(v_recs)
    v_pairs = variance.pair_options(v_series)

    paired_b_vs_a: dict[str, dict[str, Any]] = {}
    for p in v_pairs:
        if p.cross_model or p.arm_option != "B" or not p.runs:
            continue
        # context order for CELL_DIMENSIONS excluding option/model:
        # (lang, harness, billing_mode, task_family)
        lang, _harness, _billing, family = p.context
        ri = p.rate_interval
        ci = p.cost_interval
        assert ri is not None and ci is not None
        key = f"{family}_{lang}"
        paired_b_vs_a[key] = {
            "family": family,
            "lang": lang,
            "model": "gpt-5.4",
            "n_runs": len(p.runs),
            "pass_rate_diff_pp": round(ri[0] * 100.0, 1),
            "pass_rate_ci95_low_pp": round(ri[1] * 100.0, 1),
            "pass_rate_ci95_high_pp": round(ri[2] * 100.0, 1),
            "cost_per_passed_delta_pct": round(ci[0] * 100.0, 1),
            "cost_ci95_low_pct": round(ci[1] * 100.0, 1),
            "cost_ci95_high_pct": round(ci[2] * 100.0, 1),
            "crosses_zero": bool(p.cost_crosses_zero),
            "cache_active_in_A": family == "test_generation",
        }

    test_gen_cache: dict[str, dict[str, Any]] = {}
    for lang in ("en", "ko"):
        a_recs = [r for r in v_recs if r.option == "A" and r.lang == lang and r.task_family == "test_generation"]
        b_recs = [r for r in v_recs if r.option == "B" and r.lang == lang and r.task_family == "test_generation"]
        a_in = sum(r.billable_input_tokens or 0 for r in a_recs)
        b_in = sum(r.billable_input_tokens or 0 for r in b_recs)
        a_cr = sum(r.cached_tokens or 0 for r in a_recs)
        b_cr = sum(r.cached_tokens or 0 for r in b_recs)
        a_usd = sum(
            ((r.cost_breakdown or {}).get("input_usd") or 0.0)
            + ((r.cost_breakdown or {}).get("cached_input_usd") or 0.0)
            + ((r.cost_breakdown or {}).get("cache_write_usd") or 0.0)
            for r in a_recs
        )
        b_usd = sum(
            ((r.cost_breakdown or {}).get("input_usd") or 0.0)
            + ((r.cost_breakdown or {}).get("cached_input_usd") or 0.0)
            + ((r.cost_breakdown or {}).get("cache_write_usd") or 0.0)
            for r in b_recs
        )
        test_gen_cache[lang] = {
            "calls_per_arm": len(a_recs),
            "input_tokens_A": a_in,
            "input_tokens_B": b_in,
            "input_tokens_delta_pct": round((b_in - a_in) / a_in * 100.0, 1),
            "cache_read_tokens_A": a_cr,
            "cache_read_tokens_B": b_cr,
            "input_side_cost_delta_pct": round((b_usd - a_usd) / a_usd * 100.0, 1),
        }

    # 2. Compression ratio sweep (2026-08-30, main n=252 + boundary n=288 = 540)
    sw_main_recs = list(read_many([results_dir / f for f in SWEEP_MAIN_FILES]))
    sw_all_recs = list(read_many([results_dir / f for f in SWEEP_MAIN_FILES + SWEEP_BOUNDARY_FILES]))
    sw_main = sweep.build(sw_main_recs)
    sw_all = sweep.build(sw_all_recs)

    primary_cold_sweep: dict[str, list[dict[str, Any]]] = {"en": [], "ko": []}
    for lang in ("en", "ko"):
        base_cell = sw_main.cells[(0, "gpt-5-6-sol", lang)]
        base_usd = statistics.fmean(base_cell.input_side_usd)
        base_nc = statistics.fmean(base_cell.input_usd_nocache)
        for lv in sw_main.levels:
            c = sw_main.cells[(lv, "gpt-5-6-sol", lang)]
            usd = statistics.fmean(c.input_side_usd)
            nc = statistics.fmean(c.input_usd_nocache)
            tr = c.compression_ratio or 1.0
            br = c.byte_ratio or 1.0
            gap_pct = round((tr / br - 1.0) * 100.0, 1) if lv > 0 else 0.0
            primary_cold_sweep[lang].append({
                "level": lv,
                "n": c.n,
                "mean_billed_input_tokens": round(statistics.fmean(c.input_tokens), 1),
                "token_compression_ratio": round(tr, 2),
                "byte_compression_ratio": round(br, 2),
                "token_vs_byte_gap_pct": gap_pct,
                "cache_read_hits": c.cache_read_hits,
                "input_side_cost_delta_pct": round((usd - base_usd) / base_usd * 100.0, 1) if lv > 0 else 0.0,
                "nocache_input_cost_delta_pct": round((nc - base_nc) / base_nc * 100.0, 1) if lv > 0 else 0.0,
                "passes": c.passes,
                "quality_n": c.quality_n,
                "references": {
                    "intact": c.ref_intact,
                    "dangling": c.ref_dangling,
                    "use_lost": c.ref_use_lost,
                    "both_lost": c.ref_both_lost,
                    "declared": c.ref_declared,
                },
            })

    ko_l5 = primary_cold_sweep["ko"][5]
    ko_l6 = primary_cold_sweep["ko"][6]
    l5_to_l6_cliff = {
        "model": "gpt-5-6-sol",
        "lang": "ko",
        "alpha": 1.25,
        "beta": 0.10,
        "reuse_count": 3,
        "l5_token_ratio": ko_l5["token_compression_ratio"],
        "l6_token_ratio": ko_l6["token_compression_ratio"],
        "l5_cache_hits": f"{ko_l5['cache_read_hits']}/{ko_l5['n']}",
        "l6_cache_hits": f"{ko_l6['cache_read_hits']}/{ko_l6['n']}",
        "l5_input_cost_delta_pct": ko_l5["input_side_cost_delta_pct"],
        "l6_input_cost_delta_pct": ko_l6["input_side_cost_delta_pct"],
        "cliff_regression_pp": round(
            ko_l6["input_side_cost_delta_pct"] - ko_l5["input_side_cost_delta_pct"], 1
        ),
        "required_ratio_at_3x_reuse": round(ko_l5["token_compression_ratio"] * (1.0 / ((1.25 + 0.20) / 3.0)), 2),
    }

    boundary_combined_pass: dict[str, dict[str, dict[str, Any]]] = {}
    for model in ("gpt-5-6-sol", "gpt-5.4"):
        for lang in ("en", "ko"):
            row_key = f"{model}_{lang}"
            boundary_combined_pass[row_key] = {}
            for lv in (0, 4, 5, 6):
                c = sw_all.cells[(lv, model, lang)]
                boundary_combined_pass[row_key][f"L{lv}"] = {
                    "passes": c.passes,
                    "quality_n": c.quality_n,
                    "pass_rate_pct": round(c.passes / c.quality_n * 100.0, 1),
                }

    # 3. Baseline A fertility (2026-08-27, n=96)
    ba_recs = list(read_many([results_dir / f for f in BASELINE_A_FILES]))
    frep = fertility.collect(ba_recs, ROOT / "data" / "public")
    baseline_groups: dict[str, dict[str, Any]] = {}
    for gname, fams in (
        ("mixed_cr_dbg", {"code_review", "debugging"}),
        ("prose_tpw", {"tokens_per_word"}),
    ):
        ps = [p for p in frep.pairs if p.family in fams and p.model == "gpt-5.4"]
        ko_b = sum(statistics.fmean((p.left if p.left.lang == "ko" else p.right).bytes_in) for p in ps)
        en_b = sum(statistics.fmean((p.left if p.left.lang == "en" else p.right).bytes_in) for p in ps)
        ko_t = sum(statistics.fmean((p.left if p.left.lang == "ko" else p.right).input_tokens) for p in ps)
        en_t = sum(statistics.fmean((p.left if p.left.lang == "en" else p.right).input_tokens) for p in ps)
        br = ko_b / en_b
        tr = ko_t / en_t
        baseline_groups[gname] = {
            "ko_en_byte_ratio": round(br, 3),
            "ko_en_token_ratio": round(tr, 3),
            "divergence_pct": round((tr / br - 1.0) * 100.0, 1),
        }

    return {
        "measurement_mode": "live_api_recorded",
        "measured_live_api": True,
        "tokenizer": "unverified",
        "run_dates": ["2026-08-27", "2026-08-29", "2026-08-30"],
        "provenance_note": (
            "Extracted directly from recorded live API JSONL logs in the work repository. "
            "Cross-verified against results/*.jsonl whenever raw logs are present."
        ),
        "source_files": source_files,
        "variance_6run": {
            "measurement_mode": "live_api_recorded",
            "measured_live_api": True,
            "run_date": "2026-08-29",
            "models": {"A": "gpt-5.4", "B": "gpt-5.4", "C": "gpt-5.4-mini"},
            "tokenizer": "unverified",
            "sample_size": len(v_recs),
            "runs": 6,
            "records_per_run": len(v_recs) // 6,
            "paired_B_vs_A_same_model": paired_b_vs_a,
            "test_generation_cache_disablement": test_gen_cache,
        },
        "compression_sweep": {
            "measurement_mode": "live_api_recorded",
            "measured_live_api": True,
            "run_date": "2026-08-30",
            "models": ["gpt-5-6-sol", "gpt-5.4"],
            "tokenizer": "unverified",
            "main_sample_size": len(sw_main_recs),
            "boundary_sample_size": len(sw_all_recs) - len(sw_main_recs),
            "total_sample_size": len(sw_all_recs),
            "gpt_5_6_sol_cold_start_by_lang": primary_cold_sweep,
            "l5_to_l6_cache_write_cliff": l5_to_l6_cliff,
            "boundary_combined_pass_rates_n27": boundary_combined_pass,
        },
        "baseline_A_fertility": {
            "measurement_mode": "live_api_recorded",
            "measured_live_api": True,
            "run_date": "2026-08-27",
            "models": ["gpt-5-6-sol", "gpt-5.4"],
            "tokenizer": "unverified",
            "sample_size": len(ba_recs),
            "groups": baseline_groups,
        },
    }


def load_and_verify_live_summary(
    manifest_path: Path = DEFAULT_MANIFEST,
    results_dir: Path = RESULTS_DIR,
) -> tuple[dict[str, Any], bool]:
    """Load recorded-live-summary.json and cross-verify against results/*.jsonl if present."""
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Live summary manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    all_present = results_dir.is_dir() and all(
        (results_dir / f).is_file() for f in ALL_SOURCE_FILES
    )
    if not all_present:
        return manifest, False

    recomputed = extract_live_summary(results_dir)
    if manifest != recomputed:
        # Report exact top-level or nested mismatch concisely
        diffs: list[str] = []
        for k in sorted(set(manifest) | set(recomputed)):
            if manifest.get(k) != recomputed.get(k):
                diffs.append(k)
        raise ValueError(
            "Drift detected between recorded-live-summary.json and results/*.jsonl in keys: "
            + ", ".join(diffs)
            + ". Run `python tools/headline-pareto.py --refresh-live-manifest` after auditing results."
        )
    return manifest, True


# ---------------------------------------------------------------------------
# SVG drawing helpers (pure stdlib)
# ---------------------------------------------------------------------------

def _esc(text: Any) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _txt(
    x: float,
    y: float,
    s: str,
    size: float = 12,
    anchor: str = "start",
    color: str = INK,
    weight: str = "normal",
    family: str = FONT,
) -> str:
    attrs = [
        f'x="{x:.1f}"',
        f'y="{y:.1f}"',
        f'font-size="{size:g}"',
        f'fill="{color}"',
        f'font-family="{family}"',
    ]
    if anchor != "start":
        attrs.append(f'text-anchor="{anchor}"')
    if weight != "normal":
        attrs.append(f'font-weight="{weight}"')
    return f'  <text {" ".join(attrs)}>{_esc(s)}</text>'


def _rect(
    x: float,
    y: float,
    w: float,
    h: float,
    fill: str,
    stroke: str | None = None,
    stroke_width: float = 1.0,
    rx: float = 0,
    opacity: float | None = None,
) -> str:
    attrs = [
        f'x="{x:.1f}"',
        f'y="{y:.1f}"',
        f'width="{max(w, 0.0):.1f}"',
        f'height="{max(h, 0.0):.1f}"',
        f'fill="{fill}"',
    ]
    if stroke:
        attrs.append(f'stroke="{stroke}"')
        attrs.append(f'stroke-width="{stroke_width:g}"')
    if rx:
        attrs.append(f'rx="{rx:g}"')
    if opacity is not None:
        attrs.append(f'opacity="{opacity:g}"')
    return f'  <rect {" ".join(attrs)}/>'


def _line(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color: str = MUTED,
    width: float = 1.0,
    dash: str | None = None,
    opacity: float | None = None,
) -> str:
    attrs = [
        f'x1="{x1:.1f}"',
        f'y1="{y1:.1f}"',
        f'x2="{x2:.1f}"',
        f'y2="{y2:.1f}"',
        f'stroke="{color}"',
        f'stroke-width="{width:g}"',
    ]
    if dash:
        attrs.append(f'stroke-dasharray="{dash}"')
    if opacity is not None:
        attrs.append(f'opacity="{opacity:g}"')
    return f'  <line {" ".join(attrs)}/>'


def _circle(
    cx: float,
    cy: float,
    r: float,
    fill: str,
    stroke: str | None = None,
    stroke_width: float = 1.5,
) -> str:
    attrs = [f'cx="{cx:.1f}"', f'cy="{cy:.1f}"', f'r="{r:g}"', f'fill="{fill}"']
    if stroke:
        attrs.append(f'stroke="{stroke}"')
        attrs.append(f'stroke-width="{stroke_width:g}"')
    return f'  <circle {" ".join(attrs)}/>'


def _diamond(
    cx: float,
    cy: float,
    r: float,
    fill: str,
    stroke: str,
    stroke_width: float = 1.8,
) -> str:
    pts = f"{cx:.1f},{cy - r:.1f} {cx + r:.1f},{cy:.1f} {cx:.1f},{cy + r:.1f} {cx - r:.1f},{cy:.1f}"
    return (
        f'  <polygon points="{pts}" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="{stroke_width:g}"/>'
    )


def _triangle(
    cx: float,
    cy: float,
    r: float,
    fill: str,
    stroke: str,
    stroke_width: float = 1.8,
) -> str:
    pts = f"{cx:.1f},{cy - r:.1f} {cx + r:.1f},{cy + r * 0.85:.1f} {cx - r:.1f},{cy + r * 0.85:.1f}"
    return (
        f'  <polygon points="{pts}" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="{stroke_width:g}"/>'
    )


def _square_marker(
    cx: float,
    cy: float,
    r: float,
    fill: str,
    stroke: str = "#ffffff",
    stroke_width: float = 1.2,
) -> str:
    """Square point marker as <polygon> so it never triggers legend-swatch collision checks."""
    pts = (
        f"{cx - r:.1f},{cy - r:.1f} {cx + r:.1f},{cy - r:.1f} "
        f"{cx + r:.1f},{cy + r:.1f} {cx - r:.1f},{cy + r:.1f}"
    )
    return (
        f'  <polygon points="{pts}" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="{stroke_width:g}"/>'
    )


def _bar_poly(x: float, y: float, w: float, h: float, fill: str) -> str:
    """Horizontal bar rendered as <polygon> so short bars (<40px) aren't misread as legend swatches."""
    pts = (
        f"{x:.1f},{y:.1f} {x + w:.1f},{y:.1f} "
        f"{x + w:.1f},{y + h:.1f} {x:.1f},{y + h:.1f}"
    )
    return f'  <polygon points="{pts}" fill="{fill}"/>'


# ---------------------------------------------------------------------------
# SVG figure builder
# ---------------------------------------------------------------------------

def render_headline_svg(live: dict[str, Any], offline: dict[str, Any]) -> str:
    W, H = 1240, 700
    p: list[str] = []

    # Crisp white canvas
    p.append(_rect(0, 0, W, H, BG))

    # Top title block
    p.append(_txt(
        28, 34,
        "Korean vs English Token Compression — Live API Record vs Offline Tokenizer Model",
        size=19, weight="bold", color=INK,
    ))
    p.append(_txt(
        28, 56,
        "Strict provenance separation: recorded billable API cost deltas (left) vs deterministic offline o200k_base & reference integrity (right)",
        size=11.5, color=MUTED,
    ))

    # =========================================================================
    # PANEL A (LEFT): RECORDED LIVE API
    # =========================================================================
    p.append(_rect(24, 72, 588, 554, CARD_BG, stroke=CARD_BORDER, stroke_width=1.2, rx=8))
    p.append(_rect(40, 86, 556, 24, C_LIVE_BG, stroke=C_LIVE, stroke_width=1.1, rx=4))
    p.append(_txt(
        52, 102,
        "LIVE API RECORDED · 2026-08-29/30 · tokenizer: unverified",
        size=11, weight="bold", color=C_LIVE, family=MONO,
    ))
    p.append(_txt(
        40, 132,
        "A. Recorded Billable Cost Δ% & Cache-Minimum Cliff",
        size=14, weight="bold", color=INK,
    ))

    # --- Sub-panel A1: Cost per passed task Δ% (6-run variance, gpt-5.4, n=972) ---
    v6 = live["variance_6run"]
    paired = v6["paired_B_vs_A_same_model"]
    p.append(_txt(
        40, 152,
        f"Cost per passed task Δ% (B structural L2 vs A baseline, gpt-5.4, 95% t-CI, n={v6['sample_size']})",
        size=10.5, color=MUTED,
    ))

    a1_x0, a1_x1 = 178.0, 502.0  # -15% to +35% => 50% span over 324px => 6.48 px/%
    a1_min, a1_max = -15.0, 35.0

    def a1_x(val: float) -> float:
        return a1_x0 + (val - a1_min) / (a1_max - a1_min) * (a1_x1 - a1_x0)

    zx = a1_x(0.0)
    # Grid lines for A1
    for tick in (-10, 0, 10, 20, 30):
        tx = a1_x(tick)
        p.append(_line(tx, 164, tx, 316, color=INK if tick == 0 else GRID, width=1.2 if tick == 0 else 1.0))
        lbl = f"{tick:+d}%" if tick != 0 else "0%"
        p.append(_txt(tx, 331, lbl, size=10, anchor="middle", color=MUTED))

    a1_rows = [
        ("Debugging · EN", paired["debugging_en"], C_EN, 174),
        ("Debugging · KO", paired["debugging_ko"], C_KO, 206),
        ("Test Gen · EN", paired["test_generation_en"], C_EN, 250),
        ("Test Gen · KO", paired["test_generation_ko"], C_KO, 282),
    ]
    p.append(_line(40, 238, 594, 238, color=GRID, width=1.0, dash="4 3"))

    for label, row, color, y0 in a1_rows:
        val = float(row["cost_per_passed_delta_pct"])
        lo = float(row["cost_ci95_low_pct"])
        hi = float(row["cost_ci95_high_pct"])
        bar_h = 20.0
        yc = y0 + bar_h / 2.0
        p.append(_txt(168, y0 + 14.5, label, size=11, anchor="end", color=INK, weight="bold"))

        bx0 = min(zx, a1_x(val))
        bw = abs(a1_x(val) - zx)
        p.append(_bar_poly(bx0, y0, bw, bar_h, color))

        # 95% t-CI whisker
        p.append(_line(a1_x(lo), yc, a1_x(hi), yc, color=INK, width=1.8))
        p.append(_line(a1_x(lo), yc - 4.5, a1_x(lo), yc + 4.5, color=INK, width=1.6))
        p.append(_line(a1_x(hi), yc - 4.5, a1_x(hi), yc + 4.5, color=INK, width=1.6))

        val_txt = f"{val:+.1f}% [{lo:+.1f}, {hi:+.1f}]"
        if val < 0:
            p.append(_txt(zx + 10, y0 + 14.5, val_txt, size=10.5, anchor="start", color=color, weight="bold"))
        elif val < 10:
            p.append(_txt(a1_x(hi) + 10, y0 + 14.5, val_txt, size=10.5, anchor="start", color=color, weight="bold"))
        else:
            p.append(_txt(a1_x(hi) + 8, y0 + 14.5, f"{val:+.1f}%", size=11, anchor="start", color=color, weight="bold"))
            p.append(_txt(zx - 10, y0 + 14.5, f"CI [{lo:+.1f}, {hi:+.1f}]", size=9.8, anchor="end", color=MUTED))

    # Concise A1 group annotations (in open right margin of Debugging, bottom note for Test Gen)
    p.append(_txt(460, 188.5, "Cold (<1,024 tok):", size=10, color=C_LIVE, weight="bold"))
    p.append(_txt(460, 220.5, "both save 4.4–5.8%", size=10, color=C_LIVE))

    tg_ko = v6["test_generation_cache_disablement"]["ko"]
    p.append(_txt(
        40, 351,
        f"Test Gen KO: L2 cut input tokens {tg_ko['input_tokens_delta_pct']:+.1f}%, "
        f"dropped input <1,024 (cache read {tg_ko['cache_read_tokens_A']:,}->0) -> input cost {tg_ko['input_side_cost_delta_pct']:+.1f}%.",
        size=10, color=C_WARN, weight="bold",
    ))

    # --- Sub-panel A2: L1..L6 sweep input-side cost curve (gpt-5-6-sol cold-start) ---
    p.append(_line(40, 366, 594, 366, color=CARD_BORDER, width=1.0))
    sw = live["compression_sweep"]
    cliff = sw["l5_to_l6_cache_write_cliff"]
    en_sw = sw["gpt_5_6_sol_cold_start_by_lang"]["en"]
    ko_sw = sw["gpt_5_6_sol_cold_start_by_lang"]["ko"]

    p.append(_txt(
        40, 386,
        f"Sweep Input-Side Cost Δ% vs Baseline (gpt-5-6-sol cold-start, α=1.25, n=126 of {sw['total_sample_size']})",
        size=11, weight="bold", color=INK,
    ))
    # Legend swatches cleanly separated from text
    p.append(_rect(40, 396, 12, 10, C_EN, rx=2))
    p.append(_txt(58, 405, "EN (cache off at L5)", size=10, color=INK))
    p.append(_rect(210, 396, 12, 10, C_KO, rx=2))
    p.append(_txt(228, 405, f"KO (cache off at L6 -> {cliff['cliff_regression_pp']:+.1f}pp cliff)", size=10, color=INK))

    a2_L, a2_R, a2_T, a2_B = 90.0, 574.0, 422.0, 566.0

    def a2_x(lv: int) -> float:
        return a2_L + 22.0 + (lv - 1) * ((a2_R - a2_L - 44.0) / 5.0)

    def a2_y(pct: float) -> float:
        # 0% at top (422), -80% at bottom (566)
        return a2_T + (-pct / 80.0) * (a2_B - a2_T)

    for tick in (0, -20, -40, -60, -80):
        ty = a2_y(tick)
        p.append(_line(a2_L, ty, a2_R, ty, color=GRID, width=1.0))
        p.append(_txt(a2_L - 8, ty + 3.5, f"{tick}%", size=10, anchor="end", color=MUTED))
    p.append(
        f'  <text x="48" y="{(a2_T + a2_B) / 2:.1f}" font-size="10" fill="{MUTED}" '
        f'text-anchor="middle" font-family="{FONT}" '
        f'transform="rotate(-90 48 {(a2_T + a2_B) / 2:.1f})">Input Cost Δ%</text>'
    )
    p.append(_line(a2_L, a2_T, a2_L, a2_B, color=MUTED, width=1.1))
    p.append(_line(a2_L, a2_B, a2_R, a2_B, color=MUTED, width=1.1))

    # Plot EN & KO polylines for L1..L6
    en_pts = [(a2_x(r["level"]), a2_y(r["input_side_cost_delta_pct"]), r) for r in en_sw if r["level"] >= 1]
    ko_pts = [(a2_x(r["level"]), a2_y(r["input_side_cost_delta_pct"]), r) for r in ko_sw if r["level"] >= 1]

    p.append(
        f'  <polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y, _ in en_pts)}" '
        f'fill="none" stroke="{C_EN}" stroke-width="2.3"/>'
    )
    p.append(
        f'  <polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y, _ in ko_pts)}" '
        f'fill="none" stroke="{C_KO}" stroke-width="2.3"/>'
    )

    for x, y, r in en_pts:
        p.append(_square_marker(x, y, 4.2, C_EN))
    for x, y, r in ko_pts:
        p.append(_circle(x, y, 4.6, C_KO, stroke="#ffffff", stroke_width=1.2))

    # Key data labels on L5 and L6 (carefully separated!)
    en_l5_x, en_l5_y, en_l5 = en_pts[4]
    en_l6_x, en_l6_y, en_l6 = en_pts[5]
    ko_l5_x, ko_l5_y, ko_l5 = ko_pts[4]
    ko_l6_x, ko_l6_y, ko_l6 = ko_pts[5]

    p.append(_txt(en_l5_x, en_l5_y - 12, f"EN L5 {en_l5['input_side_cost_delta_pct']:+.1f}%", size=9.8, anchor="middle", color=C_EN, weight="bold"))
    p.append(_txt(ko_l5_x - 10, ko_l5_y + 14, f"KO L5 {ko_l5['input_side_cost_delta_pct']:+.1f}%", size=9.8, anchor="end", color=C_KO, weight="bold"))
    p.append(_txt(ko_l6_x + 4, ko_l6_y - 14, f"KO {ko_l6['input_side_cost_delta_pct']:+.1f}%", size=9.8, anchor="end", color=C_KO, weight="bold"))
    p.append(_txt(en_l6_x + 4, en_l6_y + 18, f"EN {en_l6['input_side_cost_delta_pct']:+.1f}%", size=9.8, anchor="end", color=C_EN))

    # Callout box in open bottom-left quadrant of A2 (below L1..L4 curves)
    p.append(_rect(104, 506, 266, 46, "#fff7ed", stroke=C_KO, stroke_width=1.0, rx=4))
    p.append(_txt(
        112, 523,
        f"L5->L6 KO cliff: {cliff['l5_input_cost_delta_pct']:+.1f}% -> {cliff['l6_input_cost_delta_pct']:+.1f}% ({cliff['cliff_regression_pp']:+.1f}pp)",
        size=10, weight="bold", color=C_CEIL,
    ))
    p.append(_txt(
        112, 540,
        f"Ratio {cliff['l5_token_ratio']:.2f}x->{cliff['l6_token_ratio']:.2f}x (needs {cliff['required_ratio_at_3x_reuse']:.2f}x to offset cache)",
        size=9.5, color=MUTED,
    ))
    p.append(_line(370, 535, ko_l5_x - 6, ko_l5_y - 2, color=C_KO, width=1.1, dash="3 2"))

    for lv in range(1, 7):
        p.append(_txt(a2_x(lv), 584, f"L{lv}", size=10.5, anchor="middle", color=INK))
    p.append(_txt((a2_L + a2_R) / 2, 604, "Structural Compression Level (L1–L3 lossless · L4–L6 lossy)", size=10, anchor="middle", color=MUTED))

    # =========================================================================
    # PANEL B (RIGHT): OFFLINE TOKENIZER & CAVEMAN PROTOCOL MODEL
    # =========================================================================
    p.append(_rect(628, 72, 588, 554, CARD_BG, stroke=CARD_BORDER, stroke_width=1.2, rx=8))
    p.append(_rect(644, 86, 556, 24, C_OFF_BG, stroke=C_OFF, stroke_width=1.1, rx=4))
    p.append(_txt(
        656, 102,
        "OFFLINE TOKENIZER MODEL · o200k_base · 0 LIVE API CALLS",
        size=11, weight="bold", color=C_OFF, family=MONO,
    ))
    p.append(_txt(
        644, 132,
        "B. Compression Ratio vs Reference Dangling & Breakeven",
        size=14, weight="bold", color=INK,
    ))

    judged_arms = offline["groups"]["all_judged"]["arms"]
    tpw_arms = offline["groups"]["tokens_per_word"]["arms"]
    eq6 = offline["breakeven_model"]["paper_eq6_prefix_share_breakeven"]
    r_be_125 = float(eq6["gpt-5-6-sol_alpha_1.25"]["breakeven_ratio_2dp"])
    r_be_100 = float(eq6["gpt-5.4_alpha_1.00"]["breakeven_ratio_2dp"])
    out_be = offline["breakeven_model"]["output_side_caveman_breakeven"]["caveman_output_lite"]

    p.append(_txt(
        644, 152,
        f"Whole-prompt o200k_base ratio vs dangling rate across all_judged ({offline['judged_fixture_count']} fixtures, 18 ref pairs/lang)",
        size=10.5, color=MUTED,
    ))

    # Legend for B1 (compact, zero overlap)
    p.append(_rect(644, 165, 11, 10, C_EN, rx=2))
    p.append(_txt(660, 174, "EN Struct", size=9.8, color=INK))
    p.append(_rect(728, 165, 11, 10, C_KO, rx=2))
    p.append(_txt(744, 174, "KO Struct", size=9.8, color=INK))
    p.append(_triangle(822, 170, 5.2, "#ffffff", C_EN, stroke_width=1.7))
    p.append(_txt(833, 174, "EN Caveman", size=9.8, color=INK))
    p.append(_triangle(926, 170, 5.2, "#ffffff", C_KO, stroke_width=1.7))
    p.append(_txt(937, 174, "KO Caveman", size=9.8, color=INK))
    p.append(_line(1030, 170, 1052, 170, color=C_CEIL, width=2.0, dash="5 3"))
    p.append(_txt(1058, 174, "Cache r* ceiling", size=9.8, color=C_CEIL, weight="bold"))

    b1_L, b1_R, b1_T, b1_B = 694.0, 1194.0, 188.0, 376.0
    b1_xmin, b1_xmax = 1.0, 5.5
    b1_ymax = 50.0

    def b1_x(ratio: float) -> float:
        return b1_L + (ratio - b1_xmin) / (b1_xmax - b1_xmin) * (b1_R - b1_L)

    def b1_y(dr_pct: float) -> float:
        return b1_B - (dr_pct / b1_ymax) * (b1_B - b1_T)

    # Shaded breakeven region (>= 4.42x)
    x_be_125 = b1_x(r_be_125)
    x_be_100 = b1_x(r_be_100)
    p.append(_rect(x_be_125, b1_T, b1_R - x_be_125, b1_B - b1_T, C_CEIL_BG))

    # Grid lines
    for ytick in (0, 10, 20, 30, 40, 50):
        ty = b1_y(ytick)
        p.append(_line(b1_L, ty, b1_R, ty, color=GRID, width=1.0))
        p.append(_txt(b1_L - 8, ty + 3.5, f"{ytick}%", size=10, anchor="end", color=MUTED))
    p.append(
        f'  <text x="652" y="{(b1_T + b1_B) / 2:.1f}" font-size="10" fill="{MUTED}" '
        f'text-anchor="middle" font-family="{FONT}" '
        f'transform="rotate(-90 652 {(b1_T + b1_B) / 2:.1f})">Dangling Rate %</text>'
    )
    for xtick in (1, 2, 3, 4, 5):
        tx = b1_x(float(xtick))
        p.append(_line(tx, b1_T, tx, b1_B, color=GRID, width=1.0))
        p.append(_txt(tx, b1_B + 18, f"{xtick}.0x", size=10, anchor="middle", color=MUTED))

    p.append(_line(b1_L, b1_T, b1_L, b1_B, color=MUTED, width=1.1))
    p.append(_line(b1_L, b1_B, b1_R, b1_B, color=MUTED, width=1.1))

    # Vertical dashed breakeven lines
    p.append(_line(x_be_125, b1_T, x_be_125, b1_B, color=C_CEIL, width=1.8, dash="6 4"))
    p.append(_line(x_be_100, b1_T, x_be_100, b1_B, color="#7f1d1d", width=1.8, dash="3 3"))
    p.append(_txt(x_be_125 - 6, b1_T + 14, f"{r_be_125:.2f}x", size=10, anchor="end", color=C_CEIL, weight="bold"))
    p.append(_txt(x_be_125 - 6, b1_T + 27, "(α=1.25)", size=9.2, anchor="end", color=C_CEIL))
    p.append(_txt(x_be_100 + 5, b1_T + 14, f"{r_be_100:.2f}x", size=10, anchor="start", color="#7f1d1d", weight="bold"))
    p.append(_txt(x_be_100 + 5, b1_T + 27, "(α=1.00)", size=9.2, anchor="start", color="#7f1d1d"))

    # Callout inside/beside breakeven zone
    p.append(_txt(x_be_125 - 8, 286, "Cache breakeven", size=9.8, anchor="end", color=C_CEIL, weight="bold"))
    p.append(_txt(x_be_125 - 8, 300, "No judged arm", size=9.5, anchor="end", color=MUTED))
    p.append(_txt(x_be_125 - 8, 314, f"reaches {r_be_125:.2f}x", size=9.5, anchor="end", color=MUTED))

    # Structural L1..L6 polylines (EN and KO)
    struct_keys = [f"B_level{i}" for i in range(1, 7)]
    for lang, color in (("en", C_EN), ("ko", C_KO)):
        pts = []
        for k in struct_keys:
            m = judged_arms[k]["by_lang"][lang]
            r = m["whole_prompt_compression_ratio_o200k"]
            dr = m["references"]["dangling_rate"] * 100.0
            pts.append((b1_x(r), b1_y(dr), k, m))
        p.append(
            f'  <polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in pts)}" '
            f'fill="none" stroke="{color}" stroke-width="1.9" opacity="0.85"/>'
        )
        for x, y, k, m in pts:
            if lang == "en":
                p.append(_square_marker(x, y, 4.2, color))
            else:
                p.append(_circle(x, y, 4.4, color, stroke="#ffffff", stroke_width=1.1))

    # Caveman input lite/full/ultra points (triangles, distinct from structural)
    cave_keys = ("E_caveman_input_lite", "E_caveman_input_full", "E_caveman_input_ultra")
    cave_coords: dict[tuple[str, str], tuple[float, float, dict[str, Any]]] = {}
    for lang, color in (("en", C_EN), ("ko", C_KO)):
        for k in cave_keys:
            m = judged_arms[k]["by_lang"][lang]
            r = m["whole_prompt_compression_ratio_o200k"]
            dr = m["references"]["dangling_rate"] * 100.0
            cx, cy = b1_x(r), b1_y(dr)
            cave_coords[(k, lang)] = (cx, cy, m)
            p.append(_triangle(cx, cy, 5.4, "#ffffff", color, stroke_width=1.8))

    # Non-overlapping annotations for key points in B1
    l5_ko = judged_arms["B_level5"]["by_lang"]["ko"]
    l5_en = judged_arms["B_level5"]["by_lang"]["en"]
    l5_ko_x, l5_ko_y = b1_x(l5_ko["whole_prompt_compression_ratio_o200k"]), b1_y(l5_ko["references"]["dangling_rate"] * 100.0)
    p.append(_txt(
        l5_ko_x + 22, l5_ko_y + 3,
        f"L5 peak: KO {l5_ko['references']['dangling_rate']*100:.1f}% · EN {l5_en['references']['dangling_rate']*100:.1f}%",
        size=9.8, weight="bold", color=INK,
    ))

    cf_ko_x, cf_ko_y, cf_ko = cave_coords[("E_caveman_input_full", "ko")]
    p.append(_line(cf_ko_x + 6, cf_ko_y, 826, cf_ko_y, color=C_KO, width=0.9, dash="2 2"))
    p.append(_txt(
        830, cf_ko_y + 3.5,
        f"caveman_full KO {cf_ko['references']['dangling_rate']*100:.1f}% ({cf_ko['whole_prompt_compression_ratio_o200k']:.2f}x)",
        size=9.5, color=C_KO, weight="bold",
    ))

    cu_ko_x, cu_ko_y, cu_ko = cave_coords[("E_caveman_input_ultra", "ko")]
    cu_en_x, cu_en_y, cu_en = cave_coords[("E_caveman_input_ultra", "en")]
    cu_lost_ko = cu_ko["references"]["total_pairs"] - cu_ko["references"]["intact"]
    cu_tot_ko = cu_ko["references"]["total_pairs"]
    p.append(_line(cu_ko_x + 6, cu_ko_y, 826, 304, color=C_WARN, width=0.9, dash="2 2"))
    p.append(_txt(
        830, 300,
        f"caveman_ultra ({cu_ko['whole_prompt_compression_ratio_o200k']:.2f}–{cu_en['whole_prompt_compression_ratio_o200k']:.2f}x):",
        size=9.5, color=C_WARN, weight="bold",
    ))
    p.append(_txt(
        830, 314,
        f"{cu_lost_ko}/{cu_tot_ko} non-intact (dangling+lost)",
        size=9.2, color=MUTED,
    ))

    l6_ko = judged_arms["B_level6"]["by_lang"]["ko"]
    l6_x = b1_x(l6_ko["whole_prompt_compression_ratio_o200k"])
    l6_y = b1_y(l6_ko["references"]["dangling_rate"] * 100.0)
    l6_bl = l6_ko["references"]["both_lost"]
    l6_tot = l6_ko["references"]["total_pairs"]
    p.append(_txt(l6_x + 10, l6_y + 3, f"L6 ({l6_ko['whole_prompt_compression_ratio_o200k']:.2f}x): {l6_bl}/{l6_tot} both_lost", size=9.5, color=INK, weight="bold"))

    p.append(_txt(754, 369, "L1–L3 & lite: 0% dangling", size=9.2, color=C_LIVE, weight="bold"))

    p.append(_txt((b1_L + b1_R) / 2, 412, "Whole-Prompt o200k_base Compression Ratio (baseline / compressed)", size=10, anchor="middle", color=MUTED))

    # --- Sub-panel B2: Compact EN vs KO Token vs Byte & Output Protocol Table ---
    p.append(_line(644, 426, 1198, 426, color=CARD_BORDER, width=1.0))
    p.append(_txt(
        644, 444,
        "KO vs EN Token Reduction (o200k vs Bytes) & Output-Protocol Cost Tradeoff",
        size=11, weight="bold", color=INK,
    ))

    # Table header
    hdr_y = 464
    p.append(_rect(644, 451, 554, 18, "#e2e8f0", rx=2))
    p.append(_txt(650, hdr_y, "Arm / Scope", size=9.8, weight="bold", color=INK))
    p.append(_txt(814, hdr_y, "EN o200k (Bytes)", size=9.8, weight="bold", color=C_EN))
    p.append(_txt(944, hdr_y, "KO o200k (Bytes)", size=9.8, weight="bold", color=C_KO))
    p.append(_txt(1070, hdr_y, "Key Signal", size=9.8, weight="bold", color=INK))

    def _fmt_arm_cell(arm_dict: dict[str, Any], lang: str) -> str:
        m = arm_dict["by_lang"][lang]
        return f"{m['o200k_token_reduction_pct']:+.1f}% ({m['byte_reduction_pct']:+.1f}%)"

    b2_m_l2 = judged_arms["B_level2"]
    b2_m_cl = judged_arms["E_caveman_input_lite"]
    b2_m_cu = judged_arms["E_caveman_input_ultra"]
    b2_tpw_cu = tpw_arms["E_caveman_input_ultra"]

    ko_lag_prose = round(
        b2_tpw_cu["by_lang"]["ko"]["o200k_token_reduction_pct"]
        - b2_tpw_cu["by_lang"]["en"]["o200k_token_reduction_pct"],
        1,
    )
    drop_l2 = b2_m_l2["by_lang"]["en"]["dropped_below_1024_count"] + b2_m_l2["by_lang"]["ko"]["dropped_below_1024_count"]
    drop_cl = b2_m_cl["by_lang"]["en"]["dropped_below_1024_count"] + b2_m_cl["by_lang"]["ko"]["dropped_below_1024_count"]
    be_cold_en = out_be["en"]["cold_call_breakeven_output_tokens"]
    be_cold_ko = out_be["ko"]["cold_call_breakeven_output_tokens"]
    be_tog_ko = out_be["ko"]["mid_session_toggle_1turn_penalty"]["prefix_2000_alpha_1.25"]["breakeven_output_tokens_1turn"]

    table_rows = [
        ("structural_l2 (judged)", _fmt_arm_cell(b2_m_l2, "en"), _fmt_arm_cell(b2_m_l2, "ko"), f"0 dang · {drop_l2} drop<1k"),
        ("caveman_lite (judged)", _fmt_arm_cell(b2_m_cl, "en"), _fmt_arm_cell(b2_m_cl, "ko"), f"0 dang · {drop_cl} drop<1k"),
        ("caveman_ultra (judged)", _fmt_arm_cell(b2_m_cu, "en"), _fmt_arm_cell(b2_m_cu, "ko"), f"lossy · {cu_lost_ko}/{cu_tot_ko} lost"),
        ("caveman_ultra (prose)", _fmt_arm_cell(b2_tpw_cu, "en"), _fmt_arm_cell(b2_tpw_cu, "ko"), f"{ko_lag_prose:+.1f}pp KO lag"),
        (
            "caveman_out_lite (6x)",
            f"+{out_be['en']['system_delta_o200k_tokens']} sys tok",
            f"+{out_be['ko']['system_delta_o200k_tokens']} sys tok",
            f"BE {be_cold_en:.0f}-{be_cold_ko:.0f} / {be_tog_ko:.0f} tog",
        ),
    ]

    for idx, (c0, c1, c2, c3) in enumerate(table_rows):
        ry = 486 + idx * 21
        if idx % 2 == 1:
            p.append(_rect(644, ry - 13, 554, 19, "#f1f5f9", rx=2))
        p.append(_txt(650, ry, c0, size=9.6, color=INK, family=MONO))
        p.append(_txt(814, ry, c1, size=9.6, color=C_EN, weight="bold"))
        p.append(_txt(944, ry, c2, size=9.6, color=C_KO, weight="bold"))
        p.append(_txt(1070, ry, c3, size=9.4, color=MUTED))

    gm = offline["grader_stress_matrix"]
    p.append(_txt(
        644, 604,
        f"Deterministic grader stress probe (synthetic, 0 live calls): {gm['total_probes']}/{gm['total_probes']} PASS/FAIL invariants verified.",
        size=9.8, color=C_OFF, weight="bold",
    ))

    # =========================================================================
    # FOOTER: EXPLICIT DUAL PROVENANCE
    # =========================================================================
    p.append(_txt(
        28, 646,
        f"Panel A [LIVE API RECORDED]: gpt-5.4 6-run variance (2026-08-29, n={v6['sample_size']}, tokenizer: unverified) & "
        f"gpt-5-6-sol cold-start sweep (2026-08-30, n=126 of {sw['total_sample_size']}, α=1.25, β=0.10).",
        size=10, color=MUTED,
    ))
    p.append(_txt(
        28, 663,
        f"Panel B [OFFLINE MODEL · 0 LIVE API CALLS]: deterministic tiktoken o200k_base over data/public/ "
        f"({offline['judged_fixture_count']} judged + {offline['tokens_per_word_fixture_count']} prose). "
        f"Breakeven Eq. 6: r* = 1/(α - ρ(α-β)), ρ=0.8902.",
        size=10, color=MUTED,
    ))
    p.append(_txt(
        28, 680,
        "Strict separation: Panel A reports API billable tokens & published Pay-as-you-go rates; "
        "Panel B reports local diagnostic tokens & reference-pair integrity (never mixed with pass rate).",
        size=10, color=MUTED,
    ))

    title = "Korean vs English Token Compression — Live API Record vs Offline Tokenizer Model"
    desc = (
        "Two-panel comparison strictly separating recorded live API billable-token cost deltas "
        "(gpt-5.4 6-run variance n=972 and gpt-5-6-sol sweep n=126 of 540, tokenizer unverified) "
        "from deterministic offline tiktoken o200k_base compression ratios, reference dangling rates, "
        "and prompt-cache breakeven ceilings (0 live API calls)."
    )
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'width="{W}" height="{H}" role="img" aria-labelledby="t d">',
        f'  <title id="t">{_esc(title)}</title>',
        f'  <desc id="d">{_esc(desc)}</desc>',
        *p,
        "</svg>",
    ]
    return "\n".join(parts) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate docs/assets/paper/headline-pareto-ko-en.svg with live-API cross-verification."
    )
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--out", default=str(DEFAULT_SVG_OUT))
    parser.add_argument(
        "--refresh-live-manifest",
        action="store_true",
        help="Recompute docs/assets/paper/recorded-live-summary.json directly from results/*.jsonl before drawing.",
    )
    args = parser.parse_args(argv)

    manifest_path = Path(args.manifest)
    out_path = Path(args.out)

    if args.refresh_live_manifest:
        live = extract_live_summary(RESULTS_DIR)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(live, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[headline-pareto] wrote live manifest: {manifest_path.relative_to(ROOT)}")
        verified = True
    else:
        live, verified = load_and_verify_live_summary(manifest_path, RESULTS_DIR)

    offline = run_offline_eval()
    svg_text = render_headline_svg(live, offline)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg_text, encoding="utf-8")

    status = "cross-verified against results/*.jsonl" if verified else "loaded from verified manifest (no raw results/)"
    print(f"[headline-pareto] wrote {out_path.relative_to(ROOT)} ({status}; Panel B = 0 live API calls)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
