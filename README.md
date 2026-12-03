# korean-token-compression-benchmark

**English** | [한국어](README.ko.md)

Measure whether prompt and tool-output compression actually reduces your **API billable-token cost** across Korean and English — not UTF-8 byte counts.

1. **UTF-8 bytes and API billed tokens diverge** by language and tokenizer, yet most compression tools report byte reductions.
2. **Korean prompt compression had 0 arXiv multilingual papers** as of 2026-08 ([`docs/RESEARCH.md`](docs/RESEARCH.md)), leaving multilingual cost effects unmeasured.
3. **Breaking prompt cache or pushing input below the 1,024-token cache minimum** turns token cuts into higher bills (1.25–2× cache-write surcharge or a lost 90% read discount).

| Signal | Provenance & Scope | Result |
|---|---|---|
| **Byte-to-token gap** | `live_api_recorded` · `gpt-5-6-sol` & `gpt-5.4` · `tokenizer: unverified` · 2026-08-27 · n=96 | **+2.6%** on mixed dev tasks (37–40% KO words) vs **+13.1%** on KO-heavy prose (94.9% KO words) — 5× swing inside the same model. |
| **Cost per passed task** | `live_api_recorded` · `gpt-5.4` · `tokenizer: unverified` · 6 runs · 2026-08-29 · n=972 | **−5.8% EN / −4.4% KO** on cold debugging vs **+4.2% EN / +16.8% KO** on warm test generation (KO cache read fell `26,624 → 0`, raising input bill **+26.8%** despite **−21.5%** billed input tokens). |
| **Cache-write cliff** | `live_api_recorded` · `gpt-5-6-sol` · `tokenizer: unverified` · 2026-08-30 · n=540 sweep | Level 5 (`3.29×`) cut input cost **−69.6%**, then level 6 (`6.08×`) *worsened* to **−66.0%** (+3.6pp); closed-form warm-cache break-even (Eq. 6, `ρ=0.8902`, `β=0.10`) requires **4.42×** (`α=1.25`) to **5.03×** (`α=1.00`). |
| **`caveman` telegraphic compression** | `offline_tokenizer_and_cost_model` · `o200k_base` · `0 live API calls` | Pure-prose `full` cuts **+21.7% EN** vs **+5.9% KO**; judged-fixture `full` triggers **33.3% KO** (`11/6/0/1` I/D/U/B) vs **11.1% EN** (`5/2/1/10`) reference dangling; ultra-terse outputs fail deterministic code graders **6/6** (`anchor_missing` / `missing_required` / `defect_survived`). |

![Korean vs English billable-token and cache-breakeven Pareto](docs/assets/paper/headline-pareto-ko-en.svg)

## Key findings and scope boundaries

### What the recorded cohort shows

- **Bytes and total bills move on different scales.** On cold `gpt-5.4` runs (`tokenizer: unverified`, 2026-08-27, n=36), structural level 2 cut `12.6%` bytes and `15.7%` billed input tokens, yet total-bill savings topped out at **5.3%** because output tokens cost 6× input tokens (and observed cost per passed task moved **−2.1%**).
- **Prompt cache flips the sign of tool-output compression.** In the 6-run paired `gpt-5.4` comparison (`2026-08-29`, n=972), cold debugging saved cost per passed task in both languages, whereas warm test generation raised it because compression dropped inputs below the 1,024-token cache minimum and zeroed cache reads.
- **Aggressive compression hits a cache cliff and a reference-dangling wall.** In the 6-level sweep (`gpt-5-6-sol`, `2026-08-30`, n=540), crossing from level 5 (`3.29×`) to level 6 (`6.08×`) lost cache reads (`6/9 → 0/9`) and increased KO input cost by `+3.6pp`. Across all 24 judged fixtures (`offline_tokenizer_and_cost_model`, `o200k_base`), no arm reaches the `4.42×–5.03×` warm-cache break-even ceiling without severe reference loss.
- **English-tuned telegraphic compression under-performs on Korean and breaks anchor graders.** Under `offline_tokenizer_and_cost_model` (`0 live API calls`), `caveman` `full` cuts English prose 3.7× as much as Korean (`+21.7%` vs `+5.9%` `o200k_base`) and causes higher definition-loss dangling in Korean judged fixtures (`33.3%` vs `11.1%`). Over-terse candidate answers fail deterministic code graders `6/6` (`caveman_ultra_over_terse`, plus `2/2` `does_not_import_module` probes).

### What this benchmark does NOT prove

- **Cross-model pass rates:** Pass rates across different models (`gpt-5.4` vs `gpt-5.4-mini`) are withheld; unresolved judge limits remain (`code_review` scored `0%` across options, and grader leniency or nuance loss is not bounded). Cost per passed task is cited only for same-model paired arms where pass denominators stayed fixed.
- **Cross-family tokenizer generalization:** All three live deployments (`gpt-5-6-sol`, `gpt-5.4`, `gpt-5.4-mini`) returned identical input token counts on every fixture (`tokenizer: unverified`). Cross-family tokenizer divergence is not measured in live runs.
- **Multi-day provider variance:** The 6-run repeatability measurement (`n=972`, 95% half-width `±3.5–6.9pp`, implying `9–35` repeats to narrow within `±5pp` in this cohort) ran inside a 56-minute window and does not measure day-over-day drift.
- **Live API pass rates for `caveman` arms:** Every `E_caveman_*` number in this release comes from `offline_tokenizer_and_cost_model` (`o200k_base` / `cl100k_base`, `0 live API calls`) and controlled synthetic grader probes (`20/20` invariants). Live LLM pass rates for `E_caveman_*` are not measured.

### Quick navigation

| Goal | Where to go |
|---|---|
| Inspect full findings, tables, and appendices | [`docs/PAPER.md`](docs/PAPER.md) (machine-readable: [`docs/PAPER.agent.md`](docs/PAPER.agent.md)) |
| Run deterministic offline verification in <60s | [`#quickstart`](#quickstart) |
| Run against a live API endpoint | [`#live-api-runs`](#live-api-runs) |
| Inspect metric rules and comparability boundaries | [`docs/MEASUREMENT.md`](docs/MEASUREMENT.md) |
| Read prior literature and provider cache policies | [`docs/RESEARCH.md`](docs/RESEARCH.md) |

> **Empirical LLM Cost-Efficiency Series** — Companion benchmark to [`hyeonsangjeon/when-reasoning-pays-off`](https://github.com/hyeonsangjeon/when-reasoning-pays-off). Both repositories follow the same measurement discipline: provider-billed tokens over proxy lengths, deterministic code graders, strict separation of live vs offline evidence, and explicit non-claims.

## Quickstart

Requires only [`uv`](https://docs.astral.sh/uv/) (Python 3.12 pinned in [`.python-version`](.python-version), supported `>=3.11,<3.14` in [`pyproject.toml`](pyproject.toml)). Needs **zero API keys** and **zero network access**:

```bash
make eval
```

`make eval` runs four deterministic checks end-to-end (typically `<30s`):

1. **Full test suite (`228` pytest tests)** covering the harness, total-input token reconstruction, pricing, structural (`L1–L6`) and `caveman` compressors, reference-pair tracking, sandboxed test execution, report aggregators, and OSS hygiene checks.
2. **Compressor self-checks (`--check`)** verifying determinism and monotonic byte reduction for both `src.compressors.structural` and `src.compressors.caveman` across `data/public/`.
3. **Offline tokenizer, cache-breakeven, and grader stress evaluation** ([`tools/offline_eval.py`](tools/offline_eval.py)): evaluates all 14 arms across 24 judged EN/KO fixtures and 4 pure-prose `tokens_per_word` fixtures (`31` public fixtures total including 3 smoke fixtures) using `tiktoken:o200k_base` and `cl100k_base`, verifies Paper Eq. 6 warm-cache break-even ceilings (`4.42×` at `α=1.25`, `5.03×` at `α=1.00`, `3.24×` at `α=2.00`), and runs `20/20` deterministic grader stress probes (`Locations` v2 and sandboxed `GeneratedTests`).
4. **Figure and anchor integrity checks** ([`tools/check-paper-figures.py`](tools/check-paper-figures.py), [`tools/check-paper-anchors.py`](tools/check-paper-anchors.py)).

Additional offline targets:

```bash
make test     # Run the 228 pytest tests only
make charts   # Regenerate all paper SVGs + headline Pareto chart and validate them
make audit    # Run allowlist OSS hygiene audit + generic pre-release scan
```

**What `make eval` proves vs does NOT prove:**

- **Proves:** Compressors, deterministic code judges, sandbox isolation metadata, offline `o200k_base`/`cl100k_base` reduction matrices, Eq. 6 break-even math, SVG figures, and paper anchors reproduce deterministically with zero regressions.
- **Does NOT prove:** Live provider billable token counts, live cache-hit rates, or live LLM task pass rates (`0 live API calls`).

## Live API runs

Endpoints and credentials are never committed. Copy [`.env.sample`](.env.sample) to `.env` (gitignored), configure your OpenAI-compatible or Azure AI Foundry endpoints (and any custom provider in [`config.yaml`](config.yaml)), authenticate, and run:

```bash
cp .env.sample .env      # Fill endpoint URLs (never commit .env)
make eval-live ARGS="--option A B --lang ko en"
```

[`scripts/run-benchmark.sh`](scripts/run-benchmark.sh) mints a short-lived Microsoft Entra ID token into `BENCH_API_KEY` in process memory immediately before invoking `src.harness.runner` and never writes tokens to disk. You can also call it directly:

```bash
scripts/run-benchmark.sh --option A B --lang ko en
```

### Offline harness wiring check (mock provider)

To verify the runner and JSONL aggregator without endpoints, override the provider role on the command line only (never write `mock` into `.env`):

```bash
BENCH_PRIMARY_PROVIDER=mock BENCH_TARGET_PROVIDER=mock \
  uv run --python 3.12 --with pyyaml python -m src.harness.runner \
  --option A --family smoke --repeats 1
uv run --python 3.12 --with pyyaml python -m src.report.aggregate <output.jsonl>
```

Records produced by `mock` carry `measurement_mode: "mock_wiring"` and verify harness wiring only — token counts and costs are synthetic and must never be reported as benchmark results.

## Experimental matrix

All options are declared in a single ledger ([`config.yaml`](config.yaml)) so each arm moves one controlled axis at a time:

| Option | Model role(s) | Compressor | Prompt protocol | Axis tested |
|---|---|---|---|---|
| `A` | `primary`, `target` | `passthrough` | `standard` | Uncompressed baseline denominator (paired within same model & task). |
| `B` | `target` | `structural` (`L2`) | `standard` | Single-point CPU tool-output compression (`system` & `instruction` untouched to preserve cache prefix). |
| `B_level1`–`B_level6` | `primary`, `target` | `structural_l1`–`l6` | `standard` | 6-step strength sweep (`L1–L3` lossless, `L4–L6` lossy); isolates compression ratio vs cache cliff & quality. |
| `C` | `cheap` | `passthrough` | `standard` | Lower-cost model control (runs same tasks on cheaper model; **not** escalation). |
| `D` | `cheap` | `passthrough` | `standard` | Reserved placeholder for phase-2 combined B+C design after A–C analysis. |
| `E_caveman_input_{lite,full,ultra}` | `target` | `caveman_{lite,full,ultra}` | `standard` | Telegraphic compression on `tool_outputs` only (`ultra` lossy); cache prefix untouched. |
| `E_caveman_output_{lite,full,ultra}` | `target` | `passthrough` | `caveman_output_{lite,full,ultra}` | Concise output via system-prompt protocol; mutates cache prefix (`protocol_system_delta_bytes` logged). |
| `E_caveman_hybrid` | `target` | `structural_l2` | `caveman_output_lite` | Combined structural tool-output compression + terse output protocol; mutates cache prefix. |

## Measurement rules and record provenance

Full comparability rules live in [`docs/MEASUREMENT.md`](docs/MEASUREMENT.md). Every record and summary enforces these invariants:

- **Explicit `measurement_mode` separation:**
  - `live_api` (and `live_api_recorded` in [`docs/assets/paper/recorded-live-summary.json`](docs/assets/paper/recorded-live-summary.json)): live API calls with unmodified `raw_usage`, `model`, `tokenizer` (`"unverified"` whenever unconfirmed), execution date, `harness`, `billing_mode`, and `turn_count`.
  - `offline_tokenizer_and_cost_model` (and `offline_tokenizer` in the record schema): local diagnostic tokenizer counts (`o200k_base` / `cl100k_base`) and closed-form cost equations (`0 live API calls`). Never mixed with billed tokens.
  - `mock_wiring`: synthetic outputs from `provider.type: mock` for wiring verification only.
- **Raw `usage` preserved & total input reconstructed:** Every live record keeps the provider's raw `usage` payload and reconstructs total input as `cache_read + cache_write + input` when providers report only post-breakpoint residual input tokens.
- **No fabricated cache metrics:** Providers that omit cached-input or cache-write fields are recorded as `cached_tokens_source: "not_reported"` with `null` counts — never `0` or estimates.
- **Deterministic code judges required:** `require_judge: true` rejects fixtures lacking a valid judge at load time (`Locations` v2 for `code_review`/`debugging`; sandboxed `GeneratedTests` execution for `test_generation`). `always_pass` is restricted to `tokens_per_word` and `smoke` fixtures and excluded from pass-rate denominators.
- **Reference-pair integrity stays separate from pass rate:** Definition–usage pairs (`intact` / `dangling` / `use_lost` / `both_lost`) are logged as a leading diagnostic and never mixed into pass/fail grading; all four states are reported together because aggressive loss drops both sides and drives `dangling_rate` back toward `0`.

## Reproducibility tiers

| Tier | Scope | How to run | Guarantee |
|---|---|---|---|
| **Tier 1** | Public evidence & offline verification | `make eval`, `make charts`, `make audit` | Bit-exact deterministic offline metrics, 228 tests, 20 grader probes, and SVGs (regenerated from [`docs/assets/paper/recorded-live-summary.json`](docs/assets/paper/recorded-live-summary.json) + live offline computation). |
| **Tier 2** | Same-method live rerun | `cp .env.sample .env && make eval-live ARGS="..."` | Same fixtures, compressors, pricing ledger, and deterministic judges against your own credentials and OpenAI-compatible endpoints. |
| **Tier 3** | Exact live-run reproduction | Not guaranteed | Provider responses remain non-deterministic even with `temperature=0.0` and fixed `seed` (`gpt-5-6-sol` rejects custom `temperature`), output lengths vary up to 2×, and cache hits fluctuate across runs. Measure repeat variance directly. |

## Failure modes and diagnostics

- **Missing live credentials (`make eval-live`, exit `2`):** Fails closed when `.env`, `BENCH_PRIMARY_BASE_URL`, and `OPENAI_API_KEY` are absent; never silently falls back to `mock`. [`scripts/run-benchmark.sh`](scripts/run-benchmark.sh) also exits `2` on missing endpoint vars or an inactive `az account show` session.
- **Pre-release scan exit codes ([`scripts/pre-release-scan.sh`](scripts/pre-release-scan.sh)):** `0` = no findings; `1` = findings detected (release blocked); `2` = scan could not run (for example, default mode invoked without `BENCH_RELEASE_SCAN_PATTERNS` — fails closed rather than passing silently). `--generic-only` (invoked by `make audit`) runs generic hygiene, secret, PII, and fixture-origin checks only and warns explicitly that it is not release approval.
- **Sandbox isolation & Darwin vs Linux differences ([`src/tasks/sandbox.py`](src/tasks/sandbox.py), [`SECURITY.md`](SECURITY.md)):** Every `GeneratedTests` record embeds `isolation_report()`. Linux enforces `RLIMIT_AS` (`512 MB`, `memory_rlimit_enforced: true`); macOS (Darwin) rejects `RLIMIT_AS`, so `rlimit_as` is omitted with `memory_rlimit_enforced: false` and explicit `platform_notes`. Network blocking uses an in-process Python guard (`network_boundary: "in_process_python_guard (not a kernel namespace)"`), not a kernel namespace, and guard rejections are recorded separately as `sandbox_denied_on_reference`.
- **OSS hygiene gate (`make audit`):** Runs [`tools/audit_oss.py`](tools/audit_oss.py) `--allowlist-only` (secrets, personal paths, non-synthetic emails, prohibited directories, fixture `source.origin`, and allowlisted Markdown relative links) followed by `scripts/pre-release-scan.sh --generic-only`.

## Release model and repository layout

This public repository distributes **one-way audited release snapshots** generated by [`scripts/release-public.sh`](scripts/release-public.sh) from an explicit file allowlist (`RELEASE_PATHS`):

```text
working repository tag  ->  pre-release scan  ->  single-commit public snapshot
```

Development history, internal working notes, raw API response dumps, and one-off dev utilities remain in the private working repository and do not ship. Issues and pull requests are welcome here and enter the next audited release snapshot after verification.

```text
.python-version             Pinned Python 3.12 for uv workflows
Makefile                    Targets: eval, test, charts, audit, eval-live
pyproject.toml              Package metadata, optional extras, pytest settings
requirements.txt            Minimal runtime dependency (PyYAML)
config.yaml                 Single-source experiment ledger (models, pricing, options)
.env.sample                 Endpoint variable template (never commit .env)
README.md / README.ko.md    English and Korean documentation
CONTRIBUTING.md             Contribution, compressor, and fixture invariants
SECURITY.md                 Vulnerability reporting and sandbox threat model
LICENSE                     MIT (code/docs) + CC0-1.0 fixture notice
data/public/                Paired KO/EN synthetic/public fixtures + schema README
src/
  compressors/              Structural (L1–L6), caveman (lite/full/ultra), optional LLMLingua-2
  harness/                  OpenAI-compatible client, pricing, raw usage, JSONL records
  tasks/                    Task loader, language-mix meter, Locations v2, sandboxed GeneratedTests, reference pairs
  report/                   Aggregators (cost, fertility, variance, compression sweep)
tests/                      228 deterministic pytest tests
tools/                      6 public verification & chart scripts (offline_eval, headline-pareto, paper-figures, checks, audit_oss)
scripts/                    run-benchmark.sh, pre-release-scan.sh, release-public.sh
docs/
  PAPER.md                  Full findings & appendices (machine-readable: docs/PAPER.agent.md)
  MEASUREMENT.md            Metric definitions, comparability rules, and provenance policy
  RESEARCH.md               Prior compression literature & provider cache-policy survey
  assets/paper/             Reproducible SVGs + SHA-256-indexed recorded-live-summary.json
```

Fixture schema and language-mix checks (`python -m src.tasks.language_mix data/public --lang ko`) are documented in [`data/public/README.md`](data/public/README.md).

## Contributing, security, and license

- **Contributing:** See [`CONTRIBUTING.md`](CONTRIBUTING.md) for compressor invariants, fixture schema requirements, and the PR checklist.
- **Security & sandbox threat model:** See [`SECURITY.md`](SECURITY.md) for private vulnerability reporting and container recommendations when executing untrusted generated code at scale.
- **License:** Code and documentation are licensed under the **MIT License** ([`LICENSE`](LICENSE)). Task fixtures under `data/public/` declare their own terms in `source.license`; all fixtures in this snapshot are **CC0-1.0** (public domain dedication).

