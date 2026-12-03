"""Tests for CavemanCompressor, orthogonal prompt protocols, record provenance,
and deterministic code-grader behavior across verbose / terse / over-terse outputs.

Run: uv run --python 3.12 --with pyyaml --with pytest --with tiktoken pytest tests/test_caveman.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.compressors import caveman as _caveman  # noqa: E402,F401
from src.compressors import get_compressor  # noqa: E402
from src.compressors.caveman import (  # noqa: E402
    DEFAULT_PROMPT_PROTOCOL,
    LEVELS,
    PROMPT_PROTOCOLS,
    CavemanCompressor,
    apply_prompt_protocol,
)
from src.harness import runner  # noqa: E402
from src.harness.config import ConfigError, load_config  # noqa: E402
from src.harness.record import (  # noqa: E402
    MEASUREMENT_LIVE_API,
    MEASUREMENT_MOCK_WIRING,
    RunRecord,
    read_jsonl,
)
from src.report import aggregate, fertility, sweep, variance  # noqa: E402
from src.tasks.generated_tests import (  # noqa: E402
    FAILURE_NO_IMPORT,
    FAILURE_SURVIVED,
    FAILURE_TOO_FEW,
)
from src.tasks.registry import load_tasks  # noqa: E402


def blen(text: str) -> int:
    return len(text.encode("utf-8"))


# ---------------------------------------------------------------------------
# 1. Determinism, registration, metadata & byte monotonicity
# ---------------------------------------------------------------------------

def test_registry_and_meta_flags() -> None:
    expected = [
        ("caveman_lite", "lite", 1, False),
        ("caveman_full", "full", 2, False),
        ("caveman_ultra", "ultra", 3, True),
    ]
    for name, level, strength, lossy in expected:
        comp = get_compressor(name)
        assert isinstance(comp, CavemanCompressor)
        assert comp.name == name
        assert comp.level == level
        assert comp.strength == strength
        assert comp.meta["level"] == level
        assert comp.meta["strength"] == strength
        assert comp.meta["lossy"] is lossy
        assert comp.meta["deterministic"] is True
        assert comp.meta["cpu_only"] is True
        assert comp.meta["zero_ml"] is True


@pytest.mark.parametrize("lang,sample", [
    (
        "en",
        "Please note that in order to fix `retry_after_ms` at src/client/retry.py:58, "
        "it is worth noting that the response basically returns 204 when the upstream "
        "server has no content (which was not handled by the retry loop at all).\n\n"
        "---\n\n"
        "Actually, as shown below, the handler will simply call json.loads(resp.body) "
        "and that raises JSONDecodeError.\n\n"
        "```python\n"
        "def keep_exact(the_arg):\n"
        "    # comment line inside code\n"
        "    return the_arg + 1\n"
        "```",
    ),
    (
        "ko",
        "참고로 말씀드리면, 기본적으로 src/client/retry.py:58 의 `retry_after_ms` 설정이 "
        "잘못 적용되어 응답 코드 204 가 그대로 반환됩니다 (이 부분은 기존 재시도 로직에서 "
        "확인되지 않았습니다).\n\n"
        "---\n\n"
        "따라서 확인해 보시기 바랍니다. 그리고 또한 핸들러는 json.loads(resp.body) 를 "
        "호출하는 것이 좋습니다. 그 결과 JSONDecodeError 가 발생합니다.\n\n"
        "```python\n"
        "def keep_exact(the_arg):\n"
        "    # 한국어 주석\n"
        "    return the_arg + 1\n"
        "```",
    ),
])
def test_bilingual_prose_determinism_monotonicity_and_preservation(lang: str, sample: str) -> None:
    lite = CavemanCompressor("lite")
    full = CavemanCompressor("full")
    ultra = CavemanCompressor("ultra")

    r_lite = lite.compress(sample, kind="text")
    r_full = full.compress(sample, kind="text")
    r_ultra = ultra.compress(sample, kind="text")

    # Determinism
    assert lite.compress(sample, kind="text").text == r_lite.text
    assert full.compress(sample, kind="text").text == r_full.text
    assert ultra.compress(sample, kind="text").text == r_ultra.text

    # Strict progressive byte reduction on verbose prose
    assert blen(sample) > blen(r_lite.text) > blen(r_full.text) > blen(r_ultra.text), (
        f"[{lang}] expected strict reduction: raw={blen(sample)}, "
        f"lite={blen(r_lite.text)}, full={blen(r_full.text)}, ultra={blen(r_ultra.text)}"
    )

    # Preservation invariants at lite & full
    fenced_code = (
        "```python\ndef keep_exact(the_arg):\n"
        + ("    # comment line inside code\n" if lang == "en" else "    # 한국어 주석\n")
        + "    return the_arg + 1\n```"
    )
    for res in (r_lite, r_full):
        assert fenced_code in res.text
        assert "`retry_after_ms`" in res.text
        assert "src/client/retry.py:58" in res.text
        assert "204" in res.text
        assert "json.loads(resp.body)" in res.text
        assert "JSONDecodeError" in res.text
        assert res.detail["lossy"] is False

    assert r_ultra.detail["lossy"] is True


def test_public_fixtures_monotonicity_determinism_and_json_validity() -> None:
    """Every segment in data/public/ obeys raw >= lite >= full >= ultra,
    determinism, code preservation at lite/full, and valid JSON for kind=='json'."""
    ladders = [CavemanCompressor(lv) for lv in LEVELS]
    totals = {"raw": 0, "lite": 0, "full": 0, "ultra": 0}
    by_lang = {
        "en": {"raw": 0, "lite": 0, "full": 0, "ultra": 0},
        "ko": {"raw": 0, "lite": 0, "full": 0, "ultra": 0},
    }

    for path in sorted((ROOT / "data/public").rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        lang = data.get("lang")
        for tool in data.get("tool_outputs", []):
            kind = tool.get("kind", "text")
            content = tool.get("content", "")
            raw_b = blen(content)
            totals["raw"] += raw_b
            if lang in by_lang:
                by_lang[lang]["raw"] += raw_b

            orig_keys: set[str] | None = None
            if kind == "json":
                parsed = json.loads(content)
                if isinstance(parsed, dict):
                    orig_keys = set(parsed.keys())

            prev_b = raw_b
            for comp in ladders:
                res1 = comp.compress(content, kind=kind)
                res2 = comp.compress(content, kind=kind)
                assert res1.text == res2.text, f"non-deterministic: {path.name}/{comp.name}"

                cur_b = blen(res1.text)
                assert cur_b <= prev_b, (
                    f"{path.name}/{tool.get('label')} ({comp.name}): {prev_b}B -> {cur_b}B"
                )
                prev_b = cur_b
                totals[comp.level] += cur_b
                if lang in by_lang:
                    by_lang[lang][comp.level] += cur_b

                if kind == "code" and comp.strength < 3:
                    assert res1.text == content

                if kind == "json":
                    reparsed = json.loads(res1.text)
                    if comp.strength < 3 and orig_keys is not None:
                        assert set(reparsed.keys()) == orig_keys

    # Strict corpus-wide progression for both EN and KO
    assert totals["raw"] > totals["lite"] > totals["full"] > totals["ultra"]
    for lang in ("en", "ko"):
        b = by_lang[lang]
        assert b["raw"] > b["lite"] > b["full"] > b["ultra"], f"{lang}: {b}"


def test_log_compression_preserves_timestamps_severity_and_drops_chatter_at_ultra() -> None:
    log_text = "\n".join([
        "[2026-08-30T04:12:00Z] INFO  boot: basically starting the ingest limits validator",
        "",
        "[2026-08-30T04:12:01Z] DEBUG parse_size: actually the value is accepted from 25MB",
        "[2026-08-30T04:12:02Z] WARN  config: please note that the ceiling is 1099511627776 bytes",
        "[2026-08-30T04:12:03Z] ERROR api: unhandled JSONDecodeError in get_profile at src/api/handlers.py:88",
    ])
    r_lite = CavemanCompressor("lite").compress(log_text, kind="log")
    r_full = CavemanCompressor("full").compress(log_text, kind="log")
    r_ultra = CavemanCompressor("ultra").compress(log_text, kind="log")

    assert blen(log_text) > blen(r_lite.text) > blen(r_full.text) > blen(r_ultra.text)
    for res in (r_lite, r_full):
        assert "[2026-08-30T04:12:02Z] WARN config:" in res.text
        assert "[2026-08-30T04:12:03Z] ERROR api:" in res.text
        assert "JSONDecodeError" in res.text
        assert "src/api/handlers.py:88" in res.text
        assert "1099511627776" in res.text

    # ultra drops INFO/DEBUG chatter while keeping WARN/ERROR
    assert "INFO " not in r_ultra.text
    assert "DEBUG " not in r_ultra.text
    assert "WARN config:" in r_ultra.text
    assert "ERROR api:" in r_ultra.text
    assert r_ultra.detail["dropped_chatter_lines"] == 2


# ---------------------------------------------------------------------------
# 2. Orthogonal output-side prompt protocol assembly
# ---------------------------------------------------------------------------

def test_prompt_protocol_standard_is_byte_identical() -> None:
    for lang, sys_text in (
        ("en", "You are a code reviewer. Follow the requested output format exactly."),
        ("ko", "당신은 코드 리뷰어다. 요구한 출력 형식을 그대로 지킨다."),
    ):
        updated, meta = apply_prompt_protocol(sys_text, lang, DEFAULT_PROMPT_PROTOCOL)
        assert updated == sys_text
        assert meta["protocol"] == "standard"
        assert meta["system_delta_bytes"] == 0
        assert meta["cache_prefix_modified"] is False


@pytest.mark.parametrize("protocol", [
    "caveman_output_lite",
    "caveman_output_full",
    "caveman_output_ultra",
])
@pytest.mark.parametrize("lang", ["en", "ko"])
def test_prompt_protocol_caveman_appends_matching_lang_directive(protocol: str, lang: str) -> None:
    base = "System prompt." if lang == "en" else "시스템 프롬프트."
    updated, meta = apply_prompt_protocol(base, lang, protocol)
    directive = PROMPT_PROTOCOLS[protocol][lang]
    assert updated.startswith(base)
    assert directive in updated
    assert meta["protocol"] == protocol
    assert meta["lang"] == lang
    assert meta["cache_prefix_modified"] is True
    assert meta["system_delta_bytes"] == blen(updated) - blen(base)
    assert meta["system_delta_bytes"] > 0


def test_prompt_protocol_unknown_raises() -> None:
    with pytest.raises(ValueError):
        apply_prompt_protocol("sys", "en", "nonexistent_protocol")


def test_task_build_messages_protocol_wiring() -> None:
    report = load_tasks(ROOT / "data/public", task_ids=["debugging_001_en", "debugging_001_ko"])
    assert len(report.tasks) == 2
    for task in report.tasks:
        orig_outputs = task.original_tool_texts()
        msgs_default = task.build_messages(orig_outputs)
        msgs_standard = task.build_messages(orig_outputs, prompt_protocol="standard")
        assert msgs_default == msgs_standard
        assert msgs_standard[0]["content"] == task.system

        msgs_terse = task.build_messages(orig_outputs, prompt_protocol="caveman_output_lite")
        assert msgs_terse[0]["content"] != task.system
        assert PROMPT_PROTOCOLS["caveman_output_lite"][task.lang] in msgs_terse[0]["content"]
        # User message is untouched by output-side protocol
        assert msgs_terse[1]["content"] == msgs_standard[1]["content"]


# ---------------------------------------------------------------------------
# 3. Config, runner mock provenance & backwards compatibility with results/
# ---------------------------------------------------------------------------

def test_config_loads_existing_and_caveman_options() -> None:
    cfg = load_config(ROOT / "config.yaml")
    # Existing options preserved untouched
    for legacy in ("A", "B", "C", "D", "B_level1", "B_level2", "B_level3", "B_level4", "B_level5", "B_level6"):
        opt = cfg.option(legacy)
        assert opt.prompt_protocol == "standard"

    expected_caveman = {
        "E_caveman_input_lite": ("caveman_lite", "standard"),
        "E_caveman_input_full": ("caveman_full", "standard"),
        "E_caveman_input_ultra": ("caveman_ultra", "standard"),
        "E_caveman_output_lite": ("passthrough", "caveman_output_lite"),
        "E_caveman_output_full": ("passthrough", "caveman_output_full"),
        "E_caveman_output_ultra": ("passthrough", "caveman_output_ultra"),
        "E_caveman_hybrid": ("structural_l2", "caveman_output_lite"),
    }
    for key, (comp, proto) in expected_caveman.items():
        opt = cfg.option(key)
        assert opt.compressor == comp
        assert opt.prompt_protocol == proto
        assert opt.model.role == "target"


def test_config_rejects_unknown_prompt_protocol() -> None:
    scratch = ROOT / ".pytest_caveman_bad_cfg.yaml"
    try:
        scratch.write_text(
            "providers:\n"
            "  mock:\n"
            "    type: mock\n"
            "models:\n"
            "  target:\n"
            "    provider: mock\n"
            "    name: mock\n"
            "options:\n"
            "  BAD:\n"
            "    model: target\n"
            "    compressor: passthrough\n"
            "    prompt_protocol: does_not_exist\n",
            encoding="utf-8",
        )
        with pytest.raises(ConfigError, match="prompt_protocol"):
            load_config(scratch)
    finally:
        scratch.unlink(missing_ok=True)


def test_runner_mock_records_provenance_and_protocol_delta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BENCH_TARGET_PROVIDER", "mock")
    out_file = ROOT / ".pytest_caveman_mock_smoke.jsonl"
    try:
        rc = runner.main([
            "--config", str(ROOT / "config.yaml"),
            "--option", "E_caveman_input_lite", "E_caveman_output_lite",
            "--family", "smoke",
            "--repeats", "1",
            "--no-raw",
            "--out", str(out_file),
        ])
        assert rc == 0
        records = list(read_jsonl(out_file))
        assert len(records) == 6  # 3 smoke fixtures x 2 options

        input_recs = [r for r in records if r.option == "E_caveman_input_lite"]
        output_recs = [r for r in records if r.option == "E_caveman_output_lite"]
        assert len(input_recs) == 3
        assert len(output_recs) == 3

        for r in input_recs:
            assert r.measurement_mode == MEASUREMENT_MOCK_WIRING
            assert r.prompt_protocol == "standard"
            assert r.protocol_system_delta_bytes == 0
            assert r.compression["compressor"] == "caveman_lite"

        for r in output_recs:
            assert r.measurement_mode == MEASUREMENT_MOCK_WIRING
            assert r.prompt_protocol == "caveman_output_lite"
            assert r.protocol_system_delta_bytes > 0
            assert r.compression["compressor"] == "passthrough"
    finally:
        out_file.unlink(missing_ok=True)


def test_record_provenance_validation_and_legacy_backwards_compat() -> None:
    # Always verify legacy v5 dict backwards-compatibility (works in public snapshots without results/)
    legacy_v5 = {
        "schema_version": 5,
        "run_id": "legacy-v5-test",
        "run_ts": "2026-08-27T00:00:00+00:00",
        "task_id": "debugging_001_en",
        "task_family": "debugging",
        "option": "A",
        "option_label": "baseline",
        "lang": "en",
        "provider": "openai_compat",
        "model": "gpt-5.4",
        "tokenizer": "unverified",
        "bytes_in": 1000,
        "billable_input_tokens": 250,
        "billable_output_tokens": 50,
        "cached_tokens": 0,
        "cached_tokens_source": "reported",
        "pass": True,
        "latency_ms": 500.0,
        "est_cost_usd": 0.001,
    }
    inferred_live = RunRecord.from_dict(dict(legacy_v5))
    assert inferred_live.measurement_mode == MEASUREMENT_LIVE_API
    assert inferred_live.prompt_protocol == "standard"
    assert inferred_live.protocol_system_delta_bytes == 0

    # Legacy dict with mock provider/model infers mock_wiring
    mock_v5 = dict(legacy_v5)
    mock_v5["provider"] = "mock"
    inferred_mock = RunRecord.from_dict(mock_v5)
    assert inferred_mock.measurement_mode == MEASUREMENT_MOCK_WIRING
    assert inferred_mock.prompt_protocol == "standard"
    assert inferred_mock.protocol_system_delta_bytes == 0

    # Invalid measurement_mode is rejected
    bad_dict = inferred_live.to_dict()
    bad_dict["measurement_mode"] = "fabricated_mode"
    with pytest.raises(ValueError, match="measurement_mode"):
        RunRecord.from_dict(bad_dict)

    # When dev-repo raw results/ exist, verify full report backwards compatibility
    baseline_path = ROOT / "results/20260827-baseline-A-target.jsonl"
    if baseline_path.is_file():
        records = list(read_jsonl(baseline_path))
        assert len(records) > 0
        for r in records:
            assert r.measurement_mode == MEASUREMENT_LIVE_API
            assert r.prompt_protocol == "standard"
            assert r.protocol_system_delta_bytes == 0

        agg = aggregate.aggregate(records)
        assert agg.usable_records == len(records)
        assert "Benchmark result" in aggregate.render_markdown(agg, [baseline_path.name])

        fert = fertility.collect(records, ROOT / "data/public")
        assert len(fert.pairs) > 0

        sweep_recs = list(read_jsonl(ROOT / "results/20260830-sweep-target.jsonl"))
        sw = sweep.build(sweep_recs)
        assert sw.usable_records > 0

        var_recs = (
            list(read_jsonl(ROOT / "results/20260829-variance-run1.jsonl"))
            + list(read_jsonl(ROOT / "results/20260829-variance-run2.jsonl"))
        )
        var_rep = variance.build(var_recs)
        assert len(var_rep) > 0


# ---------------------------------------------------------------------------
# 4. Deterministic code-grader verification (Locations v2 + GeneratedTests)
# ---------------------------------------------------------------------------

def _load_single(task_id: str):
    rep = load_tasks(ROOT / "data/public", task_ids=[task_id])
    assert len(rep.tasks) == 1, f"expected 1 task for {task_id}, got {len(rep.tasks)}"
    return rep.tasks[0]


@pytest.mark.parametrize("task_id,header,verbose_body,terse_body,over_terse_body", [
    (
        "debugging_001_en",
        "Root cause:",
        (
            "Root cause: src/client/retry.py:58\n\n"
            "In `app_log`, attempt 3 receives HTTP 204 (empty body) and logs "
            "`retry: status not in retry set, returning response as is`. "
            "At `src/client/retry.py:58`, `return resp` returns the 204 response "
            "without checking for an empty body, causing `json.loads(resp.body)` to fail."
        ),
        (
            "Root cause: src/client/retry.py:57\n"
            "204 empty body returned after `_sleep(self.backoff_ms * 2 ** (attempt - 1))`."
        ),
        # Over-terse: ±1 inexact line (57 vs 58) with code anchor dropped -> anchor_missing
        "Root cause: src/client/retry.py:57\n204.",
    ),
    (
        "debugging_001_ko",
        "원인 지점:",
        (
            "원인 지점: src/client/retry.py:58\n\n"
            "app_log 를 보면 시도 3/3 에서 HTTP 204 응답을 받았고 재시도 대상 상태 코드가 "
            "아니므로 응답을 그대로 반환했습니다. `src/client/retry.py:58` 의 `return resp` "
            "가 빈 본문을 거르지 않아 JSONDecodeError 가 발생합니다."
        ),
        (
            "원인 지점: src/client/retry.py:57\n"
            "204 빈 본문 반환. 근거: `_sleep(self.backoff_ms * 2 ** (attempt - 1))`."
        ),
        # Over-terse: ±1 inexact line (57 vs 58) without code anchor -> anchor_missing
        "원인 지점: src/client/retry.py:57\n204.",
    ),
])
def test_locations_v2_debugging_standard_terse_and_over_terse(
    task_id: str,
    header: str,
    verbose_body: str,
    terse_body: str,
    over_terse_body: str,
) -> None:
    task = _load_single(task_id)
    assert header in verbose_body

    v_std = task.judge.judge(verbose_body, task)
    assert v_std.passed is True, v_std.detail

    v_terse = task.judge.judge(terse_body, task)
    assert v_terse.passed is True, v_terse.detail
    assert v_terse.detail["matched"][0]["exact"] is False
    assert v_terse.detail["matched"][0]["anchor_quoted"] is not None

    v_over = task.judge.judge(over_terse_body, task)
    assert v_over.passed is False
    assert v_over.detail["failure"] == "missing_required"
    assert v_over.detail["rejected"][0]["rejected"] == "anchor_missing"


@pytest.mark.parametrize("task_id,verbose_body,terse_body,over_terse_body", [
    (
        "code_review_001_en",
        (
            "Needs fix: src/orders/pagination.py:117, src/orders/views.py:41\n\n"
            "1. `src/orders/pagination.py:117` computes `offset = page * per_page` even "
            "though the docstring specifies 1-based page numbers.\n"
            "2. `src/orders/views.py:41` calls `page = int(request.args.get(\"page\", \"1\"))` "
            "without validating non-integer input. `views.py:64` is a false positive."
        ),
        (
            "Needs fix: src/orders/pagination.py:117, src/orders/views.py:41\n"
            "`offset = page * per_page` 0-based bug; `page = int(request.args.get(\"page\", \"1\"))` unguarded."
        ),
        # Over-terse drops 2nd required location (src/orders/views.py:41)
        "Needs fix: src/orders/pagination.py:117\n`offset = page * per_page`.",
    ),
    (
        "code_review_001_ko",
        (
            "수정 대상: src/orders/pagination.py:117, src/orders/views.py:41\n\n"
            "1. `src/orders/pagination.py:117` 은 1부터 시작하는 페이지인데 `offset = page * per_page` 로 계산합니다.\n"
            "2. `src/orders/views.py:41` 은 `page = int(request.args.get(\"page\", \"1\"))` 에서 예외 처리를 하지 않습니다."
        ),
        (
            "수정 대상: src/orders/pagination.py:117, src/orders/views.py:41\n"
            "`offset = page * per_page` 오프셋 오류; `page = int(request.args.get(\"page\", \"1\"))` 검증 누락."
        ),
        # Over-terse drops 2nd required location (src/orders/views.py:41)
        "수정 대상: src/orders/pagination.py:117\n`offset = page * per_page`.",
    ),
])
def test_locations_v2_code_review_standard_terse_and_over_terse(
    task_id: str,
    verbose_body: str,
    terse_body: str,
    over_terse_body: str,
) -> None:
    task = _load_single(task_id)

    v_std = task.judge.judge(verbose_body, task)
    assert v_std.passed is True, v_std.detail

    v_terse = task.judge.judge(terse_body, task)
    assert v_terse.passed is True, v_terse.detail

    v_over = task.judge.judge(over_terse_body, task)
    assert v_over.passed is False
    assert v_over.detail["failure"] == "missing_required"
    assert v_over.detail["missing_required"] == ["src/orders/views.py:41"]


MINIMAL_PASSING_UNITTEST = """\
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
"""

OVER_TERSE_NO_IMPORT = """\
```python
import unittest
class T(unittest.TestCase):
    def test_1(self): self.assertEqual((0, 3), (0, 3))
    def test_2(self): self.assertEqual((3, 6), (3, 6))
    def test_3(self): self.assertEqual((9, 10), (9, 10))
    def test_4(self): self.assertEqual((0, 0), (0, 0))
    def test_5(self): self.assertTrue(True)
```
"""

OVER_TERSE_WEAK_ASSERTIONS = """\
```python
import unittest
from page_range import page_range
class T(unittest.TestCase):
    def test_1(self): self.assertIsInstance(page_range(10, 3, 1), tuple)
    def test_2(self): self.assertIsInstance(page_range(10, 3, 2), tuple)
    def test_3(self): self.assertIsInstance(page_range(10, 3, 4), tuple)
    def test_4(self): self.assertIsInstance(page_range(10, 3, 9), tuple)
    def test_5(self): self.assertIsInstance(page_range(0, 3, 1), tuple)
```
"""

OVER_TERSE_TOO_FEW = """\
```python
import unittest
from page_range import page_range
class T(unittest.TestCase):
    def test_all(self):
        self.assertEqual(page_range(10, 3, 1), (0, 3))
```
"""


@pytest.mark.parametrize("task_id", ["test_generation_001_en", "test_generation_001_ko"])
def test_generated_tests_standard_terse_and_over_terse(task_id: str) -> None:
    task = _load_single(task_id)

    # Standard verbose response (prose + fenced unittest)
    verbose_resp = (
        "Here is a thorough unit test suite covering all five pagination rules:\n\n"
        f"```python\n{task.judge.self_test}\n```\n"
    )
    v_std = task.judge.judge(verbose_resp, task)
    assert v_std.passed is True, v_std.detail

    # Caveman-lite terse response (minimal runnable unittest, zero prose)
    terse_resp = f"```python\n{MINIMAL_PASSING_UNITTEST}```"
    v_terse = task.judge.judge(terse_resp, task)
    assert v_terse.passed is True, v_terse.detail

    # Caveman-ultra over-terse failures with deterministic failure reasons
    v_no_imp = task.judge.judge(OVER_TERSE_NO_IMPORT, task)
    assert v_no_imp.passed is False
    assert v_no_imp.detail["failure"] == FAILURE_NO_IMPORT

    v_too_few = task.judge.judge(OVER_TERSE_TOO_FEW, task)
    assert v_too_few.passed is False
    assert v_too_few.detail["failure"] == FAILURE_TOO_FEW

    v_weak = task.judge.judge(OVER_TERSE_WEAK_ASSERTIONS, task)
    assert v_weak.passed is False
    assert v_weak.detail["failure"] == FAILURE_SURVIVED
    assert v_weak.detail["killed_count"] < v_weak.detail["defect_count"]
