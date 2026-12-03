"""Focused tests for tools/offline_eval.py, tools/headline-pareto.py,
and docs/assets/paper/recorded-live-summary.json cross-verification.

Run: uv run --python 3.12 --with pyyaml --with pytest --with tiktoken pytest tests/test_offline_eval.py -q
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import offline_eval  # noqa: E402


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_offline_eval_provenance_determinism_and_invariants() -> None:
    run1 = offline_eval.run_offline_eval()
    run2 = offline_eval.run_offline_eval()
    assert run1 == run2, "offline_eval must be strictly deterministic"

    # Explicit offline provenance on top-level and every nested section
    for section in (
        run1,
        run1["groups"]["all_judged"],
        run1["groups"]["tokens_per_word"],
        run1["breakeven_model"],
        run1["grader_stress_matrix"],
        *run1["per_family"].values(),
    ):
        assert section["measurement_mode"] == "offline_tokenizer_and_cost_model"
        assert section["measured_live_api"] is False
        assert section["live_api_calls"] == 0
        assert section["tokenizers"] == ["tiktoken:o200k_base", "tiktoken:cl100k_base"]

    assert run1["judged_fixture_count"] == 24
    assert run1["tokens_per_word_fixture_count"] == 4
    assert len(run1["arms_evaluated"]) == 14

    judged_arms = run1["groups"]["all_judged"]["arms"]
    for input_only in (
        "A",
        "B_level1", "B_level2", "B_level3", "B_level4", "B_level5", "B_level6",
        "E_caveman_input_lite", "E_caveman_input_full", "E_caveman_input_ultra",
    ):
        assert judged_arms[input_only]["cache_prefix_modified"] is False
        for lang in ("en", "ko"):
            assert judged_arms[input_only]["by_lang"][lang]["system_delta_o200k_tokens"] == 0

    for output_arm in (
        "E_caveman_output_lite",
        "E_caveman_output_full",
        "E_caveman_output_ultra",
        "E_caveman_hybrid",
    ):
        assert judged_arms[output_arm]["cache_prefix_modified"] is True
        for lang in ("en", "ko"):
            assert judged_arms[output_arm]["by_lang"][lang]["system_delta_o200k_tokens"] > 0

    # Reference integrity: None on tokens_per_word (no declared pairs), populated on all_judged
    tpw_a = run1["groups"]["tokens_per_word"]["arms"]["A"]
    assert tpw_a["by_lang"]["en"]["references"] is None
    assert tpw_a["by_lang"]["ko"]["references"] is None

    for lossless_arm in ("A", "B_level1", "B_level2", "B_level3", "E_caveman_input_lite", "E_caveman_hybrid"):
        for lang in ("en", "ko"):
            ref = judged_arms[lossless_arm]["by_lang"][lang]["references"]
            assert ref is not None
            assert ref["dangling"] == 0
            assert ref["intact"] == ref["total_pairs"] == 18

    # Lossy arms trigger reference loss and cache-min (<1,024) drops
    assert judged_arms["B_level5"]["by_lang"]["ko"]["references"]["dangling"] > 0
    assert judged_arms["E_caveman_input_ultra"]["by_lang"]["ko"]["references"]["dangling"] > 0
    assert judged_arms["B_level2"]["by_lang"]["ko"]["dropped_below_1024_count"] > 0
    assert judged_arms["B_level6"]["by_lang"]["ko"]["dropped_below_1024_count"] == 6

    # Closed-form cache-breakeven cost model invariants
    bm = run1["breakeven_model"]
    eq6 = bm["paper_eq6_prefix_share_breakeven"]
    assert eq6["gpt-5-6-sol_alpha_1.25"]["breakeven_ratio_2dp"] == 4.42
    assert eq6["gpt-5.4_alpha_1.00"]["breakeven_ratio_2dp"] == 5.03
    assert len(bm["warm_hit_grid"]) == 9  # 3 warm-hit fractions x 3 alpha values
    assert bm["output_to_input_price_ratio"] == 6.0

    # Grader stress matrix
    gm = run1["grader_stress_matrix"]
    assert gm["synthetic_grader_probe"] is True
    assert gm["measured_live_api"] is False
    assert gm["all_invariants_passed"] is True
    assert gm["total_probes"] == 20
    by_cand = {}
    for row in gm["rows"]:
        by_cand.setdefault(row["candidate"], []).append(row)
    assert all(r["passed"] is True for r in by_cand["standard_verbose"])
    assert all(r["passed"] is True for r in by_cand["caveman_lite_with_anchor"])
    assert all(r["passed"] is False for r in by_cand["caveman_ultra_over_terse"])
    assert all(r["failure_reason"] is not None for r in by_cand["caveman_ultra_over_terse"])


def test_offline_eval_cli_outputs() -> None:
    scratch_json = ROOT / ".pytest_offline_eval_out.json"
    scratch_md = ROOT / ".pytest_offline_eval_out.md"
    try:
        rc = offline_eval.main([
            "--json-out", str(scratch_json),
            "--md-out", str(scratch_md),
            "--quiet",
        ])
        assert rc == 0
        payload = json.loads(scratch_json.read_text(encoding="utf-8"))
        assert payload["measurement_mode"] == "offline_tokenizer_and_cost_model"
        assert payload["measured_live_api"] is False
        md = scratch_md.read_text(encoding="utf-8")
        assert "offline_tokenizer_and_cost_model" in md
        assert "synthetic_grader_probe=True" in md
    finally:
        scratch_json.unlink(missing_ok=True)
        scratch_md.unlink(missing_ok=True)


def test_headline_pareto_live_cross_verification_and_drift_detection() -> None:
    hp = _load_module("headline_pareto", "tools/headline-pareto.py")
    has_dev_results = (ROOT / "results" / "20260829-variance-run1.jsonl").is_file()
    manifest, verified = hp.load_and_verify_live_summary()
    if has_dev_results:
        assert verified is True, "Dev repo results/*.jsonl must cross-verify against recorded-live-summary.json"
    else:
        assert verified is False, "Public snapshot without raw results/*.jsonl should load locked manifest cleanly"
    assert manifest["measurement_mode"] == "live_api_recorded"
    assert manifest["measured_live_api"] is True
    assert manifest["tokenizer"] == "unverified"
    assert len(manifest["source_files"]) == 14
    assert all(len(item["sha256"]) == 64 for item in manifest["source_files"])

    # Verify fallback when results/ directory does not exist (public release snapshot mode)
    manifest_pub, verified_pub = hp.load_and_verify_live_summary(
        results_dir=ROOT / ".nonexistent_results_dir_for_test"
    )
    assert verified_pub is False
    assert manifest_pub == manifest

    # Verify drift detection fails closed when manifest diverges from results/*.jsonl (dev repo)
    if has_dev_results:
        tampered_path = ROOT / ".pytest_tampered_live_manifest.json"
        try:
            tampered = json.loads(json.dumps(manifest))
            tampered["variance_6run"]["paired_B_vs_A_same_model"]["debugging_en"]["cost_per_passed_delta_pct"] = -99.9
            tampered_path.write_text(json.dumps(tampered), encoding="utf-8")
            with pytest.raises(ValueError, match="Drift detected"):
                hp.load_and_verify_live_summary(manifest_path=tampered_path)
        finally:
            tampered_path.unlink(missing_ok=True)


def test_check_paper_figures_validates_headline_pareto_and_catches_missing_provenance() -> None:
    chk = _load_module("check_paper_figures", "tools/check-paper-figures.py")
    pareto_svg = ROOT / "docs/assets/paper/headline-pareto-ko-en.svg"
    assert pareto_svg.is_file()
    assert chk.check_headline_pareto(str(pareto_svg)) is True

    # Tampered copy stripping provenance badge must fail validation
    bad_svg = ROOT / ".pytest_bad_pareto.svg"
    try:
        raw = pareto_svg.read_text(encoding="utf-8")
        bad_svg.write_text(raw.replace("0 LIVE API CALLS", "REDACTED"), encoding="utf-8")
        assert chk.check_headline_pareto(str(bad_svg)) is False
    finally:
        bad_svg.unlink(missing_ok=True)
