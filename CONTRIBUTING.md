# Contributing

> **한국어 요약.** 공개 저장소는 개발 이력 없이 감사된 단일 커밋 스냅샷만 배포한다.
> 이슈와 Pull Request 는 공개 저장소에서 받으며, 검증을 거친 변경은 작업 저장소에
> 반영한 뒤 다음 릴리스 스냅샷으로 나간다. 모든 기여는 `uv` 기반 검증(`make test`,
> `make eval`, `make audit`), 결정론적 판정기·압축기 불변식, 그리고
> 공개/합성 데이터 및 미실측 수치 금지 원칙을 따라야 한다.

This repository measures the **billable-token** cost effect of prompt and
tool-output compression across Korean and English workloads. Every contribution
must preserve reproducibility, strict separation of measurement axes, and zero
leakage of confidential data or credentials.

## Release Snapshot Architecture

The public repository distributes **one-way audited release snapshots**, not a
live mirror of private development history:

```text
working repository tag  ->  pre-release scan  ->  single-commit public snapshot
```

- Each public commit corresponds to one release created by
  [`scripts/release-public.sh`](scripts/release-public.sh) from an explicit file
  allowlist (`RELEASE_PATHS`).
- Development commit history, internal working notes, and raw API response logs
  are excluded from public snapshots.
- **Issues and Pull Requests are welcome.** Maintainers review and test
  contributions, integrate accepted changes into the working repository, and
  publish them in the next audited snapshot release.
- Relative Markdown links in public documentation must target allowlisted files
  only.

## Local Setup & Verification

Supported Python versions: **3.11–3.13** (`requires-python = ">=3.11,<3.14"` in
`pyproject.toml`, pinned to **3.12** in `.python-version` and `Makefile`).

Install [`uv`](https://docs.astral.sh/uv/) and run the standard verification
targets defined in `Makefile`:

```bash
# 1. Run full pytest suite (Python 3.12 via uv)
make test

# 2. Run deterministic offline evaluation (pytest, compressor checks,
#    offline evaluation, and paper figure/anchor checks)
make eval

# 3. Regenerate paper SVGs and Pareto chart, then validate SVGs
make charts

# 4. Run OSS hygiene audit and generic pre-release scan
make audit
```

### Offline Harness Wiring Check (No API Credentials)

Verify the runner and aggregator end-to-end without network calls by overriding
the provider role on the command line:

```bash
BENCH_PRIMARY_PROVIDER=mock BENCH_TARGET_PROVIDER=mock \
  uv run --python 3.12 --with pyyaml python -m src.harness.runner \
  --option A --family smoke --repeats 1
```

Never place `mock` provider overrides inside `.env`; keep them scoped to the
command line so mock runs are never confused with live runs.

### Live API Runs (Optional)

Live runs require copying [`.env.sample`](.env.sample) to `.env` (gitignored),
configuring endpoints, and signing in for short-lived runtime tokens:

```bash
make eval-live ARGS="--option A --lang ko en"
```

`make eval-live` exits with status `2` when `.env` and credentials are missing;
it never falls back silently to `mock`.

## Contributing a Compressor or Prompt Protocol

Compressors live under `src/compressors/` and implement the `Compressor`
protocol defined in [`src/compressors/base.py`](src/compressors/base.py):

```python
class Compressor(Protocol):
    name: str
    def compress(self, text: str, kind: str = "text") -> CompressionResult: ...
```

Register new implementations with `@register("<name>")` and import the module in
[`src/harness/runner.py`](src/harness/runner.py) so it is discoverable by
[`config.yaml`](config.yaml).

### Required Invariants

1. **Zero extra LLM API calls (CPU execution).** Option B (tool-output
   compression) runs locally on CPU without calling external LLM endpoints. If a
   local encoder model is used (as in
   [`src/compressors/llmlingua2.py`](src/compressors/llmlingua2.py)), measure
   and report wall-clock latency (`total_ms`) and memory overhead alongside
   token reduction.
2. **Deterministic output.** Identical `(text, kind)` inputs must produce
   byte-for-byte identical outputs across runs. Provide a self-check CLI
   (`--check`) or unit tests verifying repeatability.
3. **Safe failure & explicit loss markers.**
   - Return input unchanged on malformed input (for example, invalid JSON).
   - Lossless compression levels must satisfy round-trip invariance.
   - Lossy levels must never invent characters, must mark every truncation or
     dropped row explicitly (such as `..+N` or `shown=k`), and must decrease
     byte length monotonically as strength increases.
4. **Kind filtering & ASCII headers.** Respect `tool_outputs[].kind`
   (`json | log | html | code | text`). Do not silently drop or renumber lines
   in `code` or stack-trace `text` segments when line-based graders depend on
   exact line numbers. Use language-neutral ASCII structural headers (such as
   `#table ...`) so Korean prompts do not incur extra Korean header tokens that
   bias Korean/English comparisons.
5. **Orthogonal axis separation.**
   - Option B modifies **only** `tool_outputs` and never alters `system` or
     `instruction`, preserving the prompt-cache prefix.
   - If contributing a prompt-style or output-conciseness protocol (a separate
     experimental axis from tool-output compression), add it as a distinct
     protocol or option rather than mixing it into Option B so input
     compression, output style, and model choice remain independently
     attributable.
6. **Unit tests.** Add focused pytest tests covering determinism, `kind`
   filtering, parse-failure fallback, and edge cases, then verify with
   `make test` and `make eval`.

## Contributing a Task Fixture

Task fixtures live under `data/public/<family>/*.json` (one file per task and
language). Follow the schema in [`data/public/README.md`](data/public/README.md).

### Mandatory Requirements

1. **Deterministic code judge.** Every fixture must define a `judge` block
   (`locations`, `run_generated_tests`, `includes_all`, `includes_any`, or
   `regex_all`). Fixtures without a valid judge—or fixtures whose judge fails
   `validate(task)`—are rejected at load time by
   [`src/tasks/registry.py`](src/tasks/registry.py).
   - `always_pass` is restricted to `tokens_per_word` and `smoke` wiring
     fixtures and is excluded automatically from pass-rate denominators.
   - For `run_generated_tests` fixtures, provide `module`, `source_from`,
     `defects[]` (each `old` string appearing exactly once in the uncompressed
     source, with a non-empty `why`), and a `self_test` reference suite. Verify
     without calling an API:
     ```bash
     uv run --python 3.12 --with pyyaml python -m src.tasks.generated_tests --check data/public
     ```
2. **Explicit provenance and license.** Every fixture must declare `source`:
   - `source.origin`: **`"synthetic"` or `"public"` ONLY.** Any other value
     (or missing field) fails [`scripts/pre-release-scan.sh`](scripts/pre-release-scan.sh)
     and `make audit`.
   - `source.license`: explicit SPDX identifier (for example, `CC0-1.0`).
   - `source.generated_by` and `source.real_identifiers` (`"none"` for synthetic
     fixtures).
3. **Paired Korean/English discipline & language-mix verification.**
   - Submit matched `ko` and `en` pairs sharing a task prefix (`<id>_ko`,
     `<id>_en`) with equivalent semantics and task ordering. Record
     `meta.derived_from` when one side is translated from the other.
   - Keep answer-line labels aligned with the judge specification (`수정 대상:` /
     `Needs fix:`, `원인 지점:` / `Root cause:`).
   - Measure Korean prose vs. tool-output language mix after edits:
     ```bash
     uv run --python 3.12 python -m src.tasks.language_mix data/public --lang ko
     ```
   - Leave `tokens_per_word` Korean fixtures pure Korean as documented in
     [`data/public/README.md`](data/public/README.md).
   - Check both uncompressed and compressed token counts relative to the
     1,024-token prompt-cache threshold so cache behavior is not altered
     unintentionally.
4. **Reference pairs (optional).** If declaring `reference_pairs`, every
   definition and usage string must appear verbatim in the uncompressed
   `tool_outputs` (enforced on load by
   [`src/tasks/references.py`](src/tasks/references.py)).

## Data & Measurement Integrity Rules

Every PR and artifact must satisfy these non-negotiable rules (see
[`docs/MEASUREMENT.md`](docs/MEASUREMENT.md)):

- **Zero confidential data or secrets.** Do not commit proprietary,
  confidential, or non-public third-party data, production logs, `.env` files,
  API keys, bearer tokens, JWTs, private keys, live private endpoint hostnames,
  personal home directory paths (macOS, Linux, or Windows user profiles), or
  real personal email addresses.
- **Zero fabricated live API numbers.** Never invent, extrapolate, or blend
  offline estimates or mock runs into live benchmark results. Every record must
  keep its provenance separated via `measurement_mode`:
  - `offline_tokenizer` — local tokenizer counts and deterministic offline
    checks (not provider-billed tokens).
  - `mock_wiring` — synthetic outputs from `provider.type: mock` used solely to
    verify harness wiring.
  - `live_api` — actual API calls with preserved `raw_usage`, `model`,
    `tokenizer` (use `"unverified"` when the tokenizer name is not confirmed),
    `run_ts`, `harness`, `billing_mode`, and `turn_count`.
- **Never fabricate cache metrics.** If a provider does not report cached-input
  or cache-write tokens, record `cached_tokens_source: "not_reported"` and
  `null` token counts. Never write `0` or an estimate for missing cache fields.
- **Preserve raw usage and total-input reconstruction.** Store `raw_usage`
  unmodified and reconstruct total input tokens
  (`cache_read + cache_write + input`) when a provider reports only residual
  input tokens after a cache breakpoint.
- **No retroactive figure edits.** When a grader specification changes, report
  rescore results side-by-side with explicit grader names rather than
  overwriting previously published numbers.

## Pull Request Checklist

Before opening a pull request:

- [ ] `make test` passes.
- [ ] `make eval` passes.
- [ ] `make audit` passes with zero blocking findings.
- [ ] New or modified `test_generation` fixtures pass
      `python -m src.tasks.generated_tests --check data/public`.
- [ ] New or modified Korean fixtures were checked with
      `python -m src.tasks.language_mix data/public --lang ko`.
- [ ] Every fixture sets `source.origin` to `"synthetic"` or `"public"` and
      declares an explicit `source.license`.
- [ ] No `.env`, credentials, live endpoint URLs, personal paths, real email
      addresses, or confidential data appear in the diff.
- [ ] Any benchmark numbers include `measurement_mode`, `model`, `tokenizer`,
      execution date, and grader name.

## Licensing

- Code and documentation contributions are licensed under the **MIT License**
  ([`LICENSE`](LICENSE)).
- Task fixtures under `data/public/` are not covered by the repository MIT
  license; each fixture declares its own license in `source.license` (all
  fixtures in this snapshot use `CC0-1.0`).
