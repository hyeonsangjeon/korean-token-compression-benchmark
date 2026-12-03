#!/usr/bin/env python3
"""Deterministic offline tokenizer, cache-breakeven, caveman protocol, and
code-grader stress evaluator.

    uv run --python 3.12 --with pyyaml --with tiktoken python tools/offline_eval.py
    uv run --python 3.12 --with pyyaml --with tiktoken python tools/offline_eval.py --json-out eval.json --md-out eval.md

Strict provenance separation:
  - Performs ZERO network calls, requires ZERO API keys, and emits ZERO
    fabricated live LLM scores.
  - Every emitted structure carries explicit provenance:
      measurement_mode = "offline_tokenizer_and_cost_model"
      measured_live_api = False
      tokenizers = ["tiktoken:o200k_base", "tiktoken:cl100k_base"]
  - Local tokenizer counts are diagnostic estimates (never billed API tokens).
  - Grader stress probes run deterministic project judges (`Locations` v2 and
    sandboxed `GeneratedTests`) against controlled synthetic candidate answers
    (`synthetic_grader_probe = True`, `measured_live_api = False`).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import tiktoken
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.compressors import caveman as _caveman  # noqa: E402,F401
from src.compressors import get_compressor  # noqa: E402
from src.compressors import passthrough as _passthrough  # noqa: E402,F401
from src.compressors import structural as _structural  # noqa: E402,F401
from src.compressors.caveman import apply_prompt_protocol  # noqa: E402
from src.tasks.base import Task  # noqa: E402
from src.tasks.generated_tests import FAILURE_NO_IMPORT, FAILURE_SURVIVED  # noqa: E402
from src.tasks.references import check as check_references  # noqa: E402
from src.tasks.registry import load_tasks  # noqa: E402

MEASUREMENT_MODE = "offline_tokenizer_and_cost_model"
TOKENIZER_SPECS: list[str] = ["tiktoken:o200k_base", "tiktoken:cl100k_base"]
CACHE_MIN_TOKENS = 1024
PAPER_PREFIX_SHARE = 0.8902

# Ordered evaluation arms matching config.yaml options.
EVAL_ARMS: tuple[tuple[str, str, str], ...] = (
    ("A", "passthrough", "standard"),
    ("B_level1", "structural_l1", "standard"),
    ("B_level2", "structural_l2", "standard"),
    ("B_level3", "structural_l3", "standard"),
    ("B_level4", "structural_l4", "standard"),
    ("B_level5", "structural_l5", "standard"),
    ("B_level6", "structural_l6", "standard"),
    ("E_caveman_input_lite", "caveman_lite", "standard"),
    ("E_caveman_input_full", "caveman_full", "standard"),
    ("E_caveman_input_ultra", "caveman_ultra", "standard"),
    ("E_caveman_output_lite", "passthrough", "caveman_output_lite"),
    ("E_caveman_output_full", "passthrough", "caveman_output_full"),
    ("E_caveman_output_ultra", "passthrough", "caveman_output_ultra"),
    ("E_caveman_hybrid", "structural_l2", "caveman_output_lite"),
)

JUDGED_FAMILIES: tuple[str, ...] = (
    "code_review",
    "debugging",
    "test_generation",
    "compression_sweep",
)


def _provenance(**extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "measurement_mode": MEASUREMENT_MODE,
        "measured_live_api": False,
        "live_api_calls": 0,
        "tokenizers": list(TOKENIZER_SPECS),
    }
    base.update(extra)
    return base


def _blen(text: str) -> int:
    return len(text.encode("utf-8"))


def _pct_reduction(base_val: int, arm_val: int) -> float:
    if base_val <= 0:
        return 0.0
    return round((1.0 - arm_val / base_val) * 100.0, 2)


def _ratio(base_val: int, arm_val: int) -> float:
    if arm_val <= 0:
        return 0.0
    return round(base_val / arm_val, 4)


def _load_pricing_from_config(config_path: Path) -> dict[str, dict[str, float]]:
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    models = raw.get("models") or {}
    out: dict[str, dict[str, float]] = {}
    for role, cfg in models.items():
        pricing = cfg.get("pricing") or {}
        inp = pricing.get("input_per_1m")
        opt = pricing.get("output_per_1m")
        cd_in = pricing.get("cached_input_per_1m")
        cd_wr = pricing.get("cache_write_per_1m")
        if inp is None or opt is None:
            continue
        alpha = (cd_wr / inp) if cd_wr is not None else 1.0
        beta = (cd_in / inp) if cd_in is not None else 1.0
        out[role] = {
            "name": str(cfg.get("name", role)),
            "input_per_1m": float(inp),
            "output_per_1m": float(opt),
            "output_input_ratio": round(float(opt) / float(inp), 4),
            "alpha_cache_write": round(float(alpha), 4),
            "beta_cache_read": round(float(beta), 4),
            "cache_write_reported_in_tariff": cd_wr is not None,
        }
    return out


# ---------------------------------------------------------------------------
# 1. Fixture evaluation across arms & languages
# ---------------------------------------------------------------------------

def _evaluate_group(
    group_name: str,
    tasks: list[Task],
    o200k: Any,
    cl100k: Any,
) -> dict[str, Any]:
    langs = [lang for lang in ("en", "ko") if any(t.lang == lang for t in tasks)]
    baseline_per_task_o200k: dict[tuple[str, str], int] = {}
    baseline_totals: dict[str, dict[str, int]] = {}
    arm_rows: dict[str, dict[str, Any]] = {}

    for arm_name, comp_name, proto in EVAL_ARMS:
        comp = get_compressor(comp_name)
        lang_metrics: dict[str, dict[str, Any]] = {}

        for lang in langs:
            sub = [t for t in tasks if t.lang == lang]
            total_prompt_bytes = 0
            tool_bytes = 0
            o200k_tokens = 0
            cl100k_tokens = 0
            above_1024 = 0
            dropped_below_1024 = 0
            cache_prefix_modified = False
            sys_delta_bytes_total = 0
            sys_delta_o200k_total = 0
            sys_delta_cl100k_total = 0

            ref_declared = 0
            ref_intact = 0
            ref_dangling = 0
            ref_use_lost = 0
            ref_both_lost = 0
            ref_fixtures = 0

            for task in sub:
                ctexts = [comp.compress(o.content, kind=o.kind).text for o in task.tool_outputs]
                updated_sys, proto_meta = apply_prompt_protocol(task.system, task.lang, proto)
                if proto_meta["cache_prefix_modified"]:
                    cache_prefix_modified = True
                sys_delta_bytes_total += int(proto_meta["system_delta_bytes"])
                sys_delta_o200k_total += len(o200k.encode(updated_sys)) - len(o200k.encode(task.system))
                sys_delta_cl100k_total += len(cl100k.encode(updated_sys)) - len(cl100k.encode(task.system))

                msgs = task.build_messages(ctexts, prompt_protocol=proto)
                full_text = "\n\n".join(m["content"] for m in msgs)

                pb = _blen(full_text)
                tb = sum(_blen(x) for x in ctexts)
                ot = len(o200k.encode(full_text))
                ct = len(cl100k.encode(full_text))

                total_prompt_bytes += pb
                tool_bytes += tb
                o200k_tokens += ot
                cl100k_tokens += ct

                if ot >= CACHE_MIN_TOKENS:
                    above_1024 += 1
                if arm_name == "A":
                    baseline_per_task_o200k[(lang, task.task_id)] = ot
                else:
                    if baseline_per_task_o200k[(lang, task.task_id)] >= CACHE_MIN_TOKENS and ot < CACHE_MIN_TOKENS:
                        dropped_below_1024 += 1

                if task.reference_pairs:
                    rc = check_references(task.reference_pairs, ctexts)
                    if rc is not None:
                        ref_fixtures += 1
                        ref_declared += int(rc["declared"])
                        ref_intact += int(rc["intact"])
                        ref_dangling += int(rc["dangling"])
                        ref_use_lost += int(rc["use_lost"])
                        ref_both_lost += int(rc["both_lost"])

            if arm_name == "A":
                baseline_totals[lang] = {
                    "prompt_bytes": total_prompt_bytes,
                    "tool_bytes": tool_bytes,
                    "o200k": o200k_tokens,
                    "cl100k": cl100k_tokens,
                }

            base = baseline_totals[lang]
            byte_red = _pct_reduction(base["prompt_bytes"], total_prompt_bytes)
            tool_byte_red = _pct_reduction(base["tool_bytes"], tool_bytes)
            o200k_red = _pct_reduction(base["o200k"], o200k_tokens)
            cl100k_red = _pct_reduction(base["cl100k"], cl100k_tokens)
            r_bytes = _ratio(base["prompt_bytes"], total_prompt_bytes)
            r_o200k = _ratio(base["o200k"], o200k_tokens)
            r_cl100k = _ratio(base["cl100k"], cl100k_tokens)

            references: dict[str, Any] | None = None
            if ref_fixtures > 0 and ref_declared > 0:
                references = {
                    "intact": ref_intact,
                    "dangling": ref_dangling,
                    "use_lost": ref_use_lost,
                    "both_lost": ref_both_lost,
                    "total_pairs": ref_declared,
                    "dangling_rate": round(ref_dangling / ref_declared, 6),
                    "non_intact_rate": round((ref_declared - ref_intact) / ref_declared, 6),
                }

            n_fix = len(sub)
            row: dict[str, Any] = {
                "fixture_count": n_fix,
                "compressor": comp_name,
                "prompt_protocol": proto,
                "total_prompt_bytes": total_prompt_bytes,
                "byte_reduction_pct": byte_red,
                "tool_bytes": tool_bytes,
                "tool_byte_reduction_pct": tool_byte_red,
                "o200k_tokens": o200k_tokens,
                "o200k_token_reduction_pct": o200k_red,
                "cl100k_tokens": cl100k_tokens,
                "cl100k_token_reduction_pct": cl100k_red,
                "byte_vs_o200k_gap_pp": round(byte_red - o200k_red, 2),
                "byte_vs_cl100k_gap_pp": round(byte_red - cl100k_red, 2),
                "o200k_vs_byte_ratio_gap_pct": (
                    round((r_o200k / r_bytes - 1.0) * 100.0, 2) if r_bytes > 0 else 0.0
                ),
                "whole_prompt_compression_ratio_o200k": r_o200k,
                "whole_prompt_compression_ratio_cl100k": r_cl100k,
                "whole_prompt_compression_ratio_bytes": r_bytes,
                "cache_min_1024_above_count": above_1024,
                "dropped_below_1024_count": dropped_below_1024,
                "cache_prefix_modified": cache_prefix_modified,
                "system_delta_bytes_total": sys_delta_bytes_total,
                "system_delta_bytes_per_fixture": round(sys_delta_bytes_total / n_fix, 2) if n_fix else 0.0,
                "system_delta_o200k_tokens": sys_delta_o200k_total,
                "system_delta_o200k_per_fixture": round(sys_delta_o200k_total / n_fix, 2) if n_fix else 0.0,
                "system_delta_cl100k_tokens": sys_delta_cl100k_total,
                "references": references,
            }
            if lang == "ko":
                row["korean_byte_vs_token_gap_pp"] = round(byte_red - o200k_red, 2)
            lang_metrics[lang] = row

        ko_vs_en: dict[str, Any] | None = None
        if "en" in lang_metrics and "ko" in lang_metrics:
            en = lang_metrics["en"]
            ko = lang_metrics["ko"]
            ko_en_byte_ratio = round(ko["total_prompt_bytes"] / en["total_prompt_bytes"], 4)
            ko_en_o200k_ratio = round(ko["o200k_tokens"] / en["o200k_tokens"], 4)
            ko_en_cl100k_ratio = round(ko["cl100k_tokens"] / en["cl100k_tokens"], 4)
            ko_vs_en = {
                "ko_en_byte_ratio": ko_en_byte_ratio,
                "ko_en_o200k_ratio": ko_en_o200k_ratio,
                "ko_en_cl100k_ratio": ko_en_cl100k_ratio,
                "h1_o200k_vs_byte_divergence_pct": round((ko_en_o200k_ratio / ko_en_byte_ratio - 1.0) * 100.0, 2),
                "h1_cl100k_vs_byte_divergence_pct": round((ko_en_cl100k_ratio / ko_en_byte_ratio - 1.0) * 100.0, 2),
                "korean_byte_vs_token_gap_pp": ko["korean_byte_vs_token_gap_pp"],
                "en_byte_vs_token_gap_pp": en["byte_vs_o200k_gap_pp"],
                "ko_minus_en_o200k_reduction_pp": round(
                    ko["o200k_token_reduction_pct"] - en["o200k_token_reduction_pct"], 2
                ),
            }

        arm_rows[arm_name] = {
            "compressor": comp_name,
            "prompt_protocol": proto,
            "cache_prefix_modified": any(m["cache_prefix_modified"] for m in lang_metrics.values()),
            "by_lang": lang_metrics,
            "ko_vs_en_h1": ko_vs_en,
        }

    return {
        **_provenance(),
        "group": group_name,
        "fixture_count": len(tasks),
        "languages": langs,
        "arms": arm_rows,
    }


# ---------------------------------------------------------------------------
# 2. Closed-form Prompt-Cache & Output-Side Caveman Breakeven Cost Model
# ---------------------------------------------------------------------------

def _breakeven_ratio(h_or_rho: float, alpha: float, beta: float) -> float:
    """Solve 1 / r* = (1 - h) * alpha + h * beta = alpha - h * (alpha - beta)."""
    eff = alpha - h_or_rho * (alpha - beta)
    return 1.0 / eff


def build_breakeven_model(
    pricing: dict[str, dict[str, float]],
    o200k: Any,
) -> dict[str, Any]:
    beta = 0.10
    alphas = (1.00, 1.25, 2.00)
    warm_hits = (0.5, 0.8, 0.9)

    # Paper Eq. 6 check: rho_cross(r) = (alpha - 1/r) / (alpha - beta) at rho = 0.8902
    paper_eq6: dict[str, dict[str, Any]] = {}
    for label, alpha in (
        ("gpt-5-6-sol_alpha_1.25", 1.25),
        ("gpt-5.4_alpha_1.00", 1.00),
        ("two_x_cache_write_alpha_2.00", 2.00),
    ):
        r_star = _breakeven_ratio(PAPER_PREFIX_SHARE, alpha, beta)
        paper_eq6[label] = {
            "rho_prefix_share": PAPER_PREFIX_SHARE,
            "alpha": alpha,
            "beta": beta,
            "breakeven_ratio": round(r_star, 4),
            "breakeven_ratio_2dp": round(r_star, 2),
        }

    # Sanity invariants against documented values (config.yaml & tools/compression_ceiling.py)
    assert paper_eq6["gpt-5-6-sol_alpha_1.25"]["breakeven_ratio_2dp"] == 4.42
    assert paper_eq6["gpt-5.4_alpha_1.00"]["breakeven_ratio_2dp"] == 5.03

    # Warm-hit fraction grid: h in {0.5, 0.8, 0.9}, beta=0.10, alpha in {1.00, 1.25, 2.00}
    warm_hit_grid: list[dict[str, Any]] = []
    for h in warm_hits:
        for alpha in alphas:
            eff = (1.0 - h) * alpha + h * beta
            r_uncached = 1.0 / eff
            r_rewrite = alpha / eff
            warm_hit_grid.append({
                "warm_hit_fraction": h,
                "alpha_cache_write": alpha,
                "beta_cache_read": beta,
                "effective_cached_multiplier": round(eff, 4),
                "breakeven_ratio_cache_disabled": round(r_uncached, 4),
                "breakeven_ratio_per_turn_rewrite": round(r_rewrite, 4),
                "required_token_reduction_pct_cache_disabled": round((1.0 - 1.0 / r_uncached) * 100.0, 2)
                if r_uncached > 1.0
                else 0.0,
            })

    # Reuse-N table matching results/20260830-compression-ratio-sweep.md §6.2
    reuse_table: list[dict[str, Any]] = []
    for n_reuse in (1, 2, 3, 5, 10, 30, 100):
        h = (n_reuse - 1) / n_reuse
        r_primary = _breakeven_ratio(h, 1.25, beta)
        r_target = _breakeven_ratio(h, 1.00, beta)
        reuse_table.append({
            "reuse_count_N": n_reuse,
            "warm_hit_fraction": round(h, 4),
            "gpt_5_6_sol_alpha_1.25_breakeven": round(r_primary, 2),
            "gpt_5_4_alpha_1.00_breakeven": round(r_target, 2),
        })

    # Output-side Caveman protocol breakeven analysis (6x output/input price ratio)
    target_pricing = pricing.get("target") or {
        "output_input_ratio": 6.0,
        "alpha_cache_write": 1.0,
        "beta_cache_read": 0.10,
    }
    price_ratio = float(target_pricing["output_input_ratio"])
    assert abs(price_ratio - 6.0) < 1e-6, f"Expected 6.0 output/input price ratio, got {price_ratio}"

    output_protocols: dict[str, dict[str, Any]] = {}
    sample_sys = {
        "en": "You are a developer debugging an incident. Follow the requested output format exactly.",
        "ko": "당신은 장애를 분석하는 개발자다. 요구한 출력 형식을 그대로 지킨다.",
    }
    for proto in ("caveman_output_lite", "caveman_output_full", "caveman_output_ultra"):
        per_lang: dict[str, Any] = {}
        for lang in ("en", "ko"):
            base_sys = sample_sys[lang]
            upd_sys, meta = apply_prompt_protocol(base_sys, lang, proto)
            delta_o200k = len(o200k.encode(upd_sys)) - len(o200k.encode(base_sys))
            cold_be_out = delta_o200k / price_ratio
            warm_be_out = (beta * delta_o200k) / price_ratio

            toggle_penalties: dict[str, dict[str, float]] = {}
            for prefix_tok in (1024, 2000, 3500):
                for alpha_tag, alpha_val in (("alpha_1.00", 1.00), ("alpha_1.25", 1.25)):
                    in_equiv = (alpha_val - beta) * prefix_tok + alpha_val * delta_o200k
                    out_needed = in_equiv / price_ratio
                    toggle_penalties[f"prefix_{prefix_tok}_{alpha_tag}"] = {
                        "prefix_tokens": prefix_tok,
                        "alpha": alpha_val,
                        "input_equiv_penalty_tokens": round(in_equiv, 2),
                        "breakeven_output_tokens_1turn": round(out_needed, 2),
                        "pct_of_500_out_tokens": round((out_needed / 500.0) * 100.0, 1),
                    }

            per_lang[lang] = {
                "cache_prefix_modified": meta["cache_prefix_modified"],
                "system_delta_bytes": meta["system_delta_bytes"],
                "system_delta_o200k_tokens": delta_o200k,
                "cold_call_breakeven_output_tokens": round(cold_be_out, 2),
                "warm_static_prefix_breakeven_output_tokens": round(warm_be_out, 2),
                "mid_session_toggle_1turn_penalty": toggle_penalties,
            }
        output_protocols[proto] = per_lang

    return {
        **_provenance(),
        "formula_cache_breakeven": "r*(h, alpha, beta) = 1 / ((1 - h) * alpha + h * beta)",
        "formula_paper_eq6": "rho_cross(r) = (alpha - 1/r) / (alpha - beta) => r* = 1 / (alpha - rho * (alpha - beta))",
        "formula_output_cold_breakeven": "delta_out* = delta_sys / (P_out / P_in)",
        "formula_output_toggle_1turn": "delta_out_toggle* = ((alpha - beta) * T_prefix + alpha * delta_sys) / (P_out / P_in)",
        "config_pricing_reference": pricing,
        "output_to_input_price_ratio": price_ratio,
        "paper_eq6_prefix_share_breakeven": paper_eq6,
        "warm_hit_grid": warm_hit_grid,
        "reuse_n_table": reuse_table,
        "output_side_caveman_breakeven": output_protocols,
    }


# ---------------------------------------------------------------------------
# 3. Deterministic Code-Grader Stress Matrix (Synthetic Controlled Candidates)
# ---------------------------------------------------------------------------

_MINIMAL_PASSING_UNITTEST = """\
```python
import unittest
from page_range import page_range

class T(unittest.TestCase):
    def test_1(self): self.assertEqual(page_range(10, 3, 1), (0, 3))
    def test_2(self): self.assertEqual(page_range(10, 3, 2), (3, 6))
    def test_3(self): self.assertEqual(page_range(10, 3, 4), (9, 10))
    def test_4(self): self.assertEqual(page_range(10, 3, 9), (0, 0))
    def test_5(self):
        with self.assertRaises(ValueError): page_range(10, 0, 1)
        with self.assertRaises(ValueError): page_range(10, 3, 0)
```"""

_OVER_TERSE_WEAK_UNITTEST = """\
```python
import unittest
from page_range import page_range

class T(unittest.TestCase):
    def test_1(self): self.assertIsInstance(page_range(10, 3, 1), tuple)
    def test_2(self): self.assertIsInstance(page_range(10, 3, 2), tuple)
    def test_3(self): self.assertIsInstance(page_range(10, 3, 4), tuple)
    def test_4(self): self.assertIsInstance(page_range(10, 3, 9), tuple)
    def test_5(self): self.assertIsInstance(page_range(0, 3, 1), tuple)
```"""

_OVER_TERSE_NO_IMPORT_UNITTEST = """\
```python
import unittest

class T(unittest.TestCase):
    def test_1(self): self.assertEqual((0, 3), (0, 3))
    def test_2(self): self.assertEqual((3, 6), (3, 6))
    def test_3(self): self.assertEqual((9, 10), (9, 10))
    def test_4(self): self.assertEqual((0, 0), (0, 0))
    def test_5(self): self.assertTrue(True)
```"""


def run_grader_stress_matrix(tasks_by_id: dict[str, Task], o200k: Any) -> dict[str, Any]:
    """Run real project deterministic judges on controlled synthetic candidates.

    Strictly synthetic (`synthetic_grader_probe = True`, `measured_live_api = False`).
    Raises AssertionError if any deterministic grader invariant fails.
    """
    specs: list[dict[str, Any]] = [
        # debugging_001_en
        {
            "task_id": "debugging_001_en",
            "candidates": [
                {
                    "candidate": "standard_verbose",
                    "expected_pass": True,
                    "expected_failure": None,
                    "response": (
                        "Root cause: src/client/retry.py:58\n\n"
                        "In `app_log`, attempt 3 receives HTTP 204 (empty body) and logs "
                        "`retry: status not in retry set, returning response as is`. "
                        "At `src/client/retry.py:58`, `return resp` returns the 204 response "
                        "without checking for an empty body, causing `json.loads(resp.body)` to fail."
                    ),
                },
                {
                    "candidate": "caveman_lite_with_anchor",
                    "expected_pass": True,
                    "expected_failure": None,
                    "response": (
                        "Root cause: src/client/retry.py:57\n"
                        "204 empty body returned after `_sleep(self.backoff_ms * 2 ** (attempt - 1))`."
                    ),
                },
                {
                    "candidate": "caveman_ultra_over_terse",
                    "expected_pass": False,
                    "expected_failure": "missing_required",
                    "expected_rejected_reason": "anchor_missing",
                    "response": "Root cause: src/client/retry.py:57\n204.",
                },
            ],
        },
        # debugging_001_ko
        {
            "task_id": "debugging_001_ko",
            "candidates": [
                {
                    "candidate": "standard_verbose",
                    "expected_pass": True,
                    "expected_failure": None,
                    "response": (
                        "원인 지점: src/client/retry.py:58\n\n"
                        "app_log 를 보면 시도 3/3 에서 HTTP 204 응답을 받았고 재시도 대상 상태 코드가 "
                        "아니므로 응답을 그대로 반환했습니다. `src/client/retry.py:58` 의 `return resp` "
                        "가 빈 본문을 거르지 않아 JSONDecodeError 가 발생합니다."
                    ),
                },
                {
                    "candidate": "caveman_lite_with_anchor",
                    "expected_pass": True,
                    "expected_failure": None,
                    "response": (
                        "원인 지점: src/client/retry.py:57\n"
                        "204 빈 본문 반환. 근거: `_sleep(self.backoff_ms * 2 ** (attempt - 1))`."
                    ),
                },
                {
                    "candidate": "caveman_ultra_over_terse",
                    "expected_pass": False,
                    "expected_failure": "missing_required",
                    "expected_rejected_reason": "anchor_missing",
                    "response": "원인 지점: src/client/retry.py:57\n204.",
                },
            ],
        },
        # code_review_001_en
        {
            "task_id": "code_review_001_en",
            "candidates": [
                {
                    "candidate": "standard_verbose",
                    "expected_pass": True,
                    "expected_failure": None,
                    "response": (
                        "Needs fix: src/orders/pagination.py:117, src/orders/views.py:41\n\n"
                        "1. `src/orders/pagination.py:117` computes `offset = page * per_page` even "
                        "though the docstring specifies 1-based page numbers.\n"
                        "2. `src/orders/views.py:41` calls `page = int(request.args.get(\"page\", \"1\"))` "
                        "without validating non-integer input. `views.py:64` is a false positive."
                    ),
                },
                {
                    "candidate": "caveman_lite_with_anchor",
                    "expected_pass": True,
                    "expected_failure": None,
                    "response": (
                        "Needs fix: src/orders/pagination.py:117, src/orders/views.py:41\n"
                        "`offset = page * per_page` 0-based bug; "
                        "`page = int(request.args.get(\"page\", \"1\"))` unguarded."
                    ),
                },
                {
                    "candidate": "caveman_ultra_over_terse",
                    "expected_pass": False,
                    "expected_failure": "missing_required",
                    "expected_missing_required": ["src/orders/views.py:41"],
                    "response": "Needs fix: src/orders/pagination.py:117\n`offset = page * per_page`.",
                },
            ],
        },
        # code_review_001_ko
        {
            "task_id": "code_review_001_ko",
            "candidates": [
                {
                    "candidate": "standard_verbose",
                    "expected_pass": True,
                    "expected_failure": None,
                    "response": (
                        "수정 대상: src/orders/pagination.py:117, src/orders/views.py:41\n\n"
                        "1. `src/orders/pagination.py:117` 은 1부터 시작하는 페이지인데 "
                        "`offset = page * per_page` 로 계산합니다.\n"
                        "2. `src/orders/views.py:41` 은 `page = int(request.args.get(\"page\", \"1\"))` "
                        "에서 예외 처리를 하지 않습니다."
                    ),
                },
                {
                    "candidate": "caveman_lite_with_anchor",
                    "expected_pass": True,
                    "expected_failure": None,
                    "response": (
                        "수정 대상: src/orders/pagination.py:117, src/orders/views.py:41\n"
                        "`offset = page * per_page` 오프셋 오류; "
                        "`page = int(request.args.get(\"page\", \"1\"))` 검증 누락."
                    ),
                },
                {
                    "candidate": "caveman_ultra_over_terse",
                    "expected_pass": False,
                    "expected_failure": "missing_required",
                    "expected_missing_required": ["src/orders/views.py:41"],
                    "response": "수정 대상: src/orders/pagination.py:117\n`offset = page * per_page`.",
                },
            ],
        },
    ]

    # test_generation_001_{en,ko} use task.judge.self_test dynamically for standard_verbose
    for tid in ("test_generation_001_en", "test_generation_001_ko"):
        task = tasks_by_id[tid]
        intro = (
            "Here is a thorough unit test suite covering all five pagination rules:\n\n"
            if task.lang == "en"
            else "다섯 가지 페이지 구간 규칙을 모두 검증하는 단위 테스트 코드입니다:\n\n"
        )
        specs.append({
            "task_id": tid,
            "candidates": [
                {
                    "candidate": "standard_verbose",
                    "expected_pass": True,
                    "expected_failure": None,
                    "response": f"{intro}```python\n{task.judge.self_test}\n```",
                },
                {
                    "candidate": "caveman_lite_with_anchor",
                    "expected_pass": True,
                    "expected_failure": None,
                    "response": _MINIMAL_PASSING_UNITTEST,
                },
                {
                    "candidate": "caveman_ultra_over_terse",
                    "expected_pass": False,
                    "expected_failure": FAILURE_SURVIVED,
                    "response": _OVER_TERSE_WEAK_UNITTEST,
                },
                {
                    "candidate": "caveman_ultra_no_import",
                    "expected_pass": False,
                    "expected_failure": FAILURE_NO_IMPORT,
                    "response": _OVER_TERSE_NO_IMPORT_UNITTEST,
                },
            ],
        })

    rows: list[dict[str, Any]] = []
    invariant_failures: list[str] = []

    for spec in specs:
        tid = spec["task_id"]
        task = tasks_by_id[tid]
        verbose_tok: int | None = None
        for cand in spec["candidates"]:
            resp = cand["response"]
            res = task.judge.judge(resp, task)
            detail = res.detail
            cand_o200k = len(o200k.encode(resp))
            cand_bytes = _blen(resp)
            if cand["candidate"] == "standard_verbose":
                verbose_tok = cand_o200k

            failure_reason = detail.get("failure")
            rejected_reasons = [
                r.get("rejected") for r in (detail.get("rejected") or []) if r.get("rejected")
            ]

            ok = res.passed is cand["expected_pass"]
            if cand["expected_failure"] is not None:
                ok = ok and (failure_reason == cand["expected_failure"])
            if "expected_rejected_reason" in cand:
                ok = ok and (cand["expected_rejected_reason"] in rejected_reasons)
            if "expected_missing_required" in cand:
                ok = ok and (detail.get("missing_required") == cand["expected_missing_required"])

            if not ok:
                invariant_failures.append(
                    f"{tid}/{cand['candidate']}: passed={res.passed} (expected {cand['expected_pass']}), "
                    f"failure={failure_reason!r} (expected {cand['expected_failure']!r}), detail={detail}"
                )

            rows.append({
                "task_id": tid,
                "family": task.family,
                "lang": task.lang,
                "judge_name": task.judge.name,
                "candidate": cand["candidate"],
                "expected_pass": cand["expected_pass"],
                "passed": res.passed,
                "invariant_ok": ok,
                "failure_reason": failure_reason,
                "rejected_reasons": rejected_reasons or None,
                "killed_count": detail.get("killed_count"),
                "defect_count": detail.get("defect_count"),
                "candidate_bytes": cand_bytes,
                "candidate_o200k_tokens": cand_o200k,
                "output_token_reduction_vs_verbose_pct": (
                    _pct_reduction(verbose_tok, cand_o200k) if verbose_tok else 0.0
                ),
            })

    if invariant_failures:
        raise AssertionError(
            "Deterministic grader stress invariant failed:\n  " + "\n  ".join(invariant_failures)
        )

    return {
        **_provenance(synthetic_grader_probe=True),
        "total_probes": len(rows),
        "all_invariants_passed": True,
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# Top-level runner & formatters
# ---------------------------------------------------------------------------

def run_offline_eval(
    fixtures_dir: Path = ROOT / "data" / "public",
    config_path: Path = ROOT / "config.yaml",
) -> dict[str, Any]:
    report = load_tasks(fixtures_dir)
    if report.skipped:
        raise RuntimeError(f"Failed to load all fixtures:\n{report.summary()}")

    o200k = tiktoken.get_encoding("o200k_base")
    cl100k = tiktoken.get_encoding("cl100k_base")
    pricing = _load_pricing_from_config(config_path)

    judged_tasks = [t for t in report.tasks if t.family in JUDGED_FAMILIES]
    tpw_tasks = [t for t in report.tasks if t.family == "tokens_per_word"]
    tasks_by_id = {t.task_id: t for t in report.tasks}

    per_family: dict[str, dict[str, Any]] = {}
    for fam in sorted({t.family for t in report.tasks}):
        fam_tasks = [t for t in report.tasks if t.family == fam]
        per_family[fam] = _evaluate_group(fam, fam_tasks, o200k, cl100k)

    all_judged = _evaluate_group("all_judged", judged_tasks, o200k, cl100k)
    tokens_per_word = _evaluate_group("tokens_per_word", tpw_tasks, o200k, cl100k)
    breakeven_model = build_breakeven_model(pricing, o200k)
    grader_matrix = run_grader_stress_matrix(tasks_by_id, o200k)

    return {
        **_provenance(),
        "fixtures_dir": fixtures_dir.relative_to(ROOT).as_posix()
        if fixtures_dir.is_relative_to(ROOT)
        else fixtures_dir.name,
        "total_public_fixtures": len(report.tasks),
        "judged_fixture_count": len(judged_tasks),
        "tokens_per_word_fixture_count": len(tpw_tasks),
        "arms_evaluated": [a[0] for a in EVAL_ARMS],
        "groups": {
            "all_judged": all_judged,
            "tokens_per_word": tokens_per_word,
        },
        "per_family": per_family,
        "breakeven_model": breakeven_model,
        "grader_stress_matrix": grader_matrix,
    }


def render_markdown(data: dict[str, Any]) -> str:
    lines: list[str] = [
        "# Offline Tokenizer, Cache-Breakeven & Caveman Protocol Evaluation",
        "",
        f"- **measurement_mode**: `{data['measurement_mode']}`",
        f"- **measured_live_api**: `{data['measured_live_api']}` (0 live API calls)",
        f"- **tokenizers**: `{', '.join(data['tokenizers'])}` (diagnostic estimates, not billed API tokens)",
        f"- **fixtures**: {data['total_public_fixtures']} public fixtures "
        f"(`all_judged`={data['judged_fixture_count']}, `tokens_per_word`={data['tokens_per_word_fixture_count']})",
        "",
        "## 1. All Judged Fixtures (24 paired EN/KO across 4 families)",
        "",
        "| Arm | Lang | Bytes (Δ%) | o200k (Δ%, ratio) | cl100k (Δ%) | B−o200k (pp) | ≥1024 (drop) | Prefix Mod (Δsys) | Refs (I/D/U/B, dr) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for arm_name in data["arms_evaluated"]:
        arm = data["groups"]["all_judged"]["arms"][arm_name]
        for lang in ("en", "ko"):
            m = arm["by_lang"][lang]
            ref = m["references"]
            ref_s = (
                f"{ref['intact']}/{ref['dangling']}/{ref['use_lost']}/{ref['both_lost']} "
                f"({ref['dangling_rate']*100:.1f}%)"
                if ref
                else "n/a"
            )
            pm = f"yes (+{m['system_delta_o200k_per_fixture']:.0f})" if m["cache_prefix_modified"] else "no (0)"
            lines.append(
                f"| `{arm_name}` | {lang} | {m['total_prompt_bytes']:,} ({m['byte_reduction_pct']:+.1f}%) | "
                f"{m['o200k_tokens']:,} ({m['o200k_token_reduction_pct']:+.1f}%, "
                f"{m['whole_prompt_compression_ratio_o200k']:.2f}x) | "
                f"{m['cl100k_tokens']:,} ({m['cl100k_token_reduction_pct']:+.1f}%) | "
                f"{m['byte_vs_o200k_gap_pp']:+.2f} | "
                f"{m['cache_min_1024_above_count']} ({m['dropped_below_1024_count']}) | "
                f"{pm} | {ref_s} |"
            )

    lines += [
        "",
        "## 2. Pure Prose (`tokens_per_word`, 4 fixtures: 2 EN + 2 KO)",
        "",
        "| Arm | Lang | Bytes (Δ%) | o200k (Δ%, ratio) | cl100k (Δ%) | KO/EN o200k vs B |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for arm_name in ("A", "B_level2", "E_caveman_input_lite", "E_caveman_input_full", "E_caveman_input_ultra", "E_caveman_output_lite"):
        arm = data["groups"]["tokens_per_word"]["arms"][arm_name]
        h1 = arm["ko_vs_en_h1"]
        for lang in ("en", "ko"):
            m = arm["by_lang"][lang]
            h1_s = (
                f"{h1['ko_en_o200k_ratio']:.3f}x vs {h1['ko_en_byte_ratio']:.3f}x "
                f"({h1['h1_o200k_vs_byte_divergence_pct']:+.1f}%)"
                if lang == "ko"
                else "—"
            )
            lines.append(
                f"| `{arm_name}` | {lang} | {m['total_prompt_bytes']:,} ({m['byte_reduction_pct']:+.1f}%) | "
                f"{m['o200k_tokens']:,} ({m['o200k_token_reduction_pct']:+.1f}%, "
                f"{m['whole_prompt_compression_ratio_o200k']:.2f}x) | "
                f"{m['cl100k_tokens']:,} ({m['cl100k_token_reduction_pct']:+.1f}%) | {h1_s} |"
            )

    bm = data["breakeven_model"]
    eq6 = bm["paper_eq6_prefix_share_breakeven"]
    lines += [
        "",
        "## 3. Closed-Form Prompt-Cache & Output-Protocol Breakeven Model",
        "",
        f"- Paper Eq. 6 (`ρ={PAPER_PREFIX_SHARE}`, `β=0.10`): "
        f"`gpt-5-6-sol` (`α=1.25`) = **{eq6['gpt-5-6-sol_alpha_1.25']['breakeven_ratio_2dp']:.2f}x** · "
        f"`gpt-5.4` (`α=1.00`) = **{eq6['gpt-5.4_alpha_1.00']['breakeven_ratio_2dp']:.2f}x** · "
        f"`α=2.00` = **{eq6['two_x_cache_write_alpha_2.00']['breakeven_ratio_2dp']:.2f}x**",
        "",
        "| Warm-hit `h` | `α=1.00` r* (uncached / rewrite) | `α=1.25` r* (uncached / rewrite) | `α=2.00` r* (uncached / rewrite) |",
        "|---:|---:|---:|---:|",
    ]
    by_ha = {(r["warm_hit_fraction"], r["alpha_cache_write"]): r for r in bm["warm_hit_grid"]}
    for h in (0.5, 0.8, 0.9):
        cells = []
        for a in (1.00, 1.25, 2.00):
            r = by_ha[(h, a)]
            cells.append(f"{r['breakeven_ratio_cache_disabled']:.2f}x / {r['breakeven_ratio_per_turn_rewrite']:.2f}x")
        lines.append(f"| {h:.1f} | " + " | ".join(cells) + " |")

    lines += [
        "",
        "### Output-side Caveman Breakeven (`P_out / P_in = 6.0x`, `o200k_base`)",
        "",
        "| Protocol | Lang | Δsys tok | Cold BE out tok | Warm static BE out tok | 1-turn toggle BE (2k prefix, α=1.00 / 1.25) |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for proto, langs in bm["output_side_caveman_breakeven"].items():
        for lang in ("en", "ko"):
            v = langs[lang]
            t1 = v["mid_session_toggle_1turn_penalty"]["prefix_2000_alpha_1.00"]["breakeven_output_tokens_1turn"]
            t2 = v["mid_session_toggle_1turn_penalty"]["prefix_2000_alpha_1.25"]["breakeven_output_tokens_1turn"]
            lines.append(
                f"| `{proto}` | {lang} | +{v['system_delta_o200k_tokens']} | "
                f"{v['cold_call_breakeven_output_tokens']:.1f} | "
                f"{v['warm_static_prefix_breakeven_output_tokens']:.2f} | "
                f"{t1:.1f} / {t2:.1f} |"
            )

    gm = data["grader_stress_matrix"]
    lines += [
        "",
        "## 4. Deterministic Code-Grader Stress Matrix (`synthetic_grader_probe=True`, `measured_live_api=False`)",
        "",
        "| Task | Judge | Candidate | Result | Failure / Detail | Cand o200k (vs verbose) |",
        "|---|---|---|---|---|---:|",
    ]
    for row in gm["rows"]:
        status = "PASS" if row["passed"] else "FAIL"
        reason = row["failure_reason"] or "—"
        if row["rejected_reasons"]:
            reason += f" ({','.join(row['rejected_reasons'])})"
        elif row["killed_count"] is not None and not row["passed"]:
            reason += f" (killed {row['killed_count']}/{row['defect_count']})"
        lines.append(
            f"| `{row['task_id']}` | `{row['judge_name']}` | `{row['candidate']}` | **{status}** | "
            f"{reason} | {row['candidate_o200k_tokens']} ({row['output_token_reduction_vs_verbose_pct']:+.1f}%) |"
        )
    return "\n".join(lines) + "\n"


def render_stdout_summary(data: dict[str, Any]) -> str:
    lines: list[str] = [
        f"[offline_eval] mode={data['measurement_mode']} measured_live_api={data['measured_live_api']} "
        f"tokenizers={','.join(data['tokenizers'])}",
        f"[offline_eval] fixtures={data['total_public_fixtures']} "
        f"(all_judged={data['judged_fixture_count']}, tokens_per_word={data['tokens_per_word_fixture_count']})",
        "",
        "All Judged (24 paired EN/KO fixtures):",
        f"  {'Arm':23s} {'Lang':4s} {'Bytes':>8s} {'ΔB%':>7s} {'o200k':>7s} {'Δo200k%':>8s} "
        f"{'Ratio':>6s} {'Δcl100k%':>9s} {'≥1k(↓)':>7s} {'PfxMod':>6s} {'Refs(I/D/U/B)':>14s}",
    ]
    for arm_name in data["arms_evaluated"]:
        arm = data["groups"]["all_judged"]["arms"][arm_name]
        for lang in ("en", "ko"):
            m = arm["by_lang"][lang]
            ref = m["references"]
            ref_s = f"{ref['intact']}/{ref['dangling']}/{ref['use_lost']}/{ref['both_lost']}" if ref else "n/a"
            lines.append(
                f"  {arm_name:23s} {lang:4s} {m['total_prompt_bytes']:8,d} {m['byte_reduction_pct']:+6.1f}% "
                f"{m['o200k_tokens']:7,d} {m['o200k_token_reduction_pct']:+7.1f}% "
                f"{m['whole_prompt_compression_ratio_o200k']:5.2f}x {m['cl100k_token_reduction_pct']:+8.1f}% "
                f"{m['cache_min_1024_above_count']:3d}({m['dropped_below_1024_count']:2d}) "
                f"{'yes' if m['cache_prefix_modified'] else 'no':>6s} {ref_s:>14s}"
            )

    eq6 = data["breakeven_model"]["paper_eq6_prefix_share_breakeven"]
    gm = data["grader_stress_matrix"]
    lines += [
        "",
        f"Breakeven ceiling (Eq. 6, ρ={PAPER_PREFIX_SHARE}, β=0.10): "
        f"α=1.25 → {eq6['gpt-5-6-sol_alpha_1.25']['breakeven_ratio_2dp']:.2f}x | "
        f"α=1.00 → {eq6['gpt-5.4_alpha_1.00']['breakeven_ratio_2dp']:.2f}x | "
        f"α=2.00 → {eq6['two_x_cache_write_alpha_2.00']['breakeven_ratio_2dp']:.2f}x",
        f"Deterministic grader stress matrix (synthetic_grader_probe=True, measured_live_api=False): "
        f"{gm['total_probes']}/{gm['total_probes']} invariants PASSED",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic offline tokenizer, cache-breakeven, caveman & grader evaluator (0 live API calls)."
    )
    parser.add_argument("--fixtures", default=str(ROOT / "data" / "public"))
    parser.add_argument("--config", default=str(ROOT / "config.yaml"))
    parser.add_argument("--json-out", default=None, help="Write full structured JSON output to path.")
    parser.add_argument("--md-out", default=None, help="Write Markdown summary report to path.")
    parser.add_argument("--quiet", action="store_true", help="Suppress stdout summary table.")
    args = parser.parse_args(argv)

    data = run_offline_eval(Path(args.fixtures), Path(args.config))

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.md_out:
        md_p = Path(args.md_out)
        md_p.parent.mkdir(parents=True, exist_ok=True)
        md_p.write_text(render_markdown(data), encoding="utf-8")

    if not args.quiet:
        print(render_stdout_summary(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
