# Security Policy

> **한국어 요약.** 보안 취약점, 비밀값·자격 증명 유출, 비공개 데이터 혼입 제보는
> 공개 이슈에 올리지 말고 이 저장소의 **GitHub Private Vulnerability Reporting
> (Security Advisories)** 으로 비공개 제보해 달라. `GeneratedTests` 판정기가 쓰는
> 실행 격리(`src/tasks/sandbox.py`)는 커널 보안 경계가 아니므로 아래 위협 모델과
> 플랫폼별 한계(Linux vs. macOS Darwin)를 반드시 확인하고 사용한다.

## Supported Scope

This policy covers the latest published snapshot of
`korean-token-compression-benchmark`:

- Benchmark harness, configuration loader, and reporting code (`src/`).
- Execution sandbox and deterministic graders
  ([`src/tasks/sandbox.py`](src/tasks/sandbox.py),
  [`src/tasks/generated_tests.py`](src/tasks/generated_tests.py)).
- Release, scanning, and benchmark wrapper scripts (`scripts/`).
- Public/synthetic task fixtures (`data/public/`).

Reports in scope include:

1. Arbitrary code execution, sandbox bypasses, command injection, or path
   traversal in the harness or graders.
2. Accidental exposure of secrets, credentials, private endpoint hostnames,
   personal identifiable information (PII), or non-public third-party data in a
   published snapshot.
3. Vulnerabilities in dependency configuration or release hygiene scripts.

## Reporting a Vulnerability Privately

**Do not** disclose suspected security vulnerabilities, leaked credentials, or
data-governance issues in public GitHub issues, pull requests, or discussions.

Use **GitHub Private Vulnerability Reporting (Security Advisories)** on this
repository:

1. Open the repository **Security** tab on GitHub.
2. Select **Advisories** -> **Report a vulnerability**.
3. Include:
   - Affected file paths and line numbers (or release tag).
   - Minimal reproduction steps and observed impact.
   - Execution environment (`OS / architecture`, Python version, whether run
     inside a container or directly on a host).
   - If reporting an accidental secret or data leak, identify the file and line
     number without pasting live secrets into public logs.

Maintainers triage private advisories and coordinate fixes via the working
repository before publishing a clean release snapshot. If a live credential was
exposed in a public snapshot, **rotate or revoke the credential immediately**—a
follow-up snapshot cannot purge external mirrors or caches.

## Credential, Secret, and Data Hygiene

The benchmark enforces strict separation between code and secrets:

- **No committed secrets or live endpoints.** `.env` is gitignored. Never commit
  `.env`, API keys, bearer tokens, JWTs, PEM private keys, or live private
  endpoint hostnames. [`config.yaml`](config.yaml) references credentials and
  endpoints exclusively via `${ENV_VAR}` placeholders, and
  [`.env.sample`](.env.sample) contains placeholder values only.
- **Short-lived in-memory tokens.**
  [`scripts/run-benchmark.sh`](scripts/run-benchmark.sh) loads endpoint URLs
  from `.env` and mints a short-lived Microsoft Entra ID access token via
  `az account get-access-token` directly into the `BENCH_API_KEY` environment
  variable immediately before invoking the runner. Tokens are kept in process
  memory only and are never written to disk; only the expiration timestamp is
  logged.
- **Fail-closed pre-release scanning.**
  [`scripts/pre-release-scan.sh`](scripts/pre-release-scan.sh) enforces five
  checks before any public snapshot is exported:
  1. **Restricted-term scan** using an external or gitignored pattern list
     (`BENCH_RELEASE_SCAN_PATTERNS`). Running default mode without a valid
     pattern file exits `2` (fail-closed) rather than passing silently.
  2. **Private/raw directory exclusion** (private working directories and raw
     API response dump directories).
  3. **External data path exclusion & fixture origin gate** ensuring every
     fixture JSON under `data/` sets `source.origin` to `"synthetic"` or
     `"public"` only.
  4. **Secret detection** covering `.env`, JWTs, OpenAI/Anthropic/GitHub/Google/
     AWS/Slack keys and tokens, PEM private keys, and live Azure OpenAI /
     Cognitive Services endpoint URLs (redacted in output).
  5. **Personal path and PII detection** covering macOS, Linux, and Windows
     user home directory paths and non-synthetic email addresses (redacted in
     output).
- Running `scripts/pre-release-scan.sh --generic-only` (used by `make audit`)
  runs checks 2–5 only and prints explicit warnings that it is **not** public
  release approval. Automated scanning detects mechanical patterns only and does
  not replace human review.
- **Allowlist-only snapshot export.**
  [`scripts/release-public.sh`](scripts/release-public.sh) builds each public
  release from an explicit `RELEASE_PATHS` allowlist without private git
  history, defaulting to dry-run inspection unless `--push` is passed.

## Execution Sandbox Threat Model (`src/tasks/sandbox.py`)

The `GeneratedTests` judge executes model-generated Python `unittest` code
against reference and defect-injected implementations using `run_isolated()` in
[`src/tasks/sandbox.py`](src/tasks/sandbox.py).

**Design premise:** `src/tasks/sandbox.py` provides **accident containment** for
public/synthetic fixtures (preventing infinite loops, runaway disk writes,
accidental credential reads, or unintended outbound requests from breaking a
benchmark run). It is **not a hardened kernel security boundary** against
hostile or intentionally adversarial code. Every execution records the exact
enforced layers in `ExecResult.isolation` (`isolation_report()`), so unapplied
layers are never misrepresented as enforced.

### What IS Isolated / Enforced

| Layer | Mechanism in `src/tasks/sandbox.py` | Scope & Default Limit |
|---|---|---|
| Working directory | `tempfile.mkdtemp(prefix="bench-exec-")` | Isolated temp dir, deleted on exit (unless `keep_dir` is set manually). |
| Environment allowlist | `_child_env(workdir)` | Passes only `PATH=/usr/bin:/bin`, `HOME`/`TMPDIR` (temp dir), `LC_ALL`/`LANG=C.UTF-8`, `PYTHONIOENCODING=utf-8`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONHASHSEED=0`, `PYTHONWARNINGS=ignore`. Strips `BENCH_*`, cloud credentials, and proxy vars. |
| Interpreter flags | `python -E -s -S -B` | Ignores `PYTHON*` env vars, skips user site and installed `site-packages` (stdlib-only reproducibility), suppresses `.pyc` files. |
| Wall-clock timeout | Parent `communicate(timeout=...)` + `os.setsid()` + `os.killpg(..., SIGKILL)` | Default `15.0s`; terminates the entire child process group on timeout. |
| CPU time | `RLIMIT_CPU` | Default `5s` soft / `6s` hard; kernel terminates CPU-bound loops. |
| File write size | `RLIMIT_FSIZE` | Default `4 MB` maximum size per file. |
| Core dumps | `RLIMIT_CORE` | Hard-set to `0` bytes. |
| Process / thread cap | `RLIMIT_NPROC` | Default `1` (disabled only when `max_processes=0`). Counts across the invoking UID; acts as a ceiling rather than a standalone block. |
| Memory address space (Linux) | `RLIMIT_AS` | Default `512 MB` enforced on Linux (`rlimit_as` in `layers`, `memory_rlimit_enforced: true`). |
| In-process network & process guards | `_sandbox_guard.py` imported before target script | Replaces `socket.socket` (`_DeniedSocket`), DNS/socket helpers, `os.fork*`, `os.posix_spawn*`, `os.system`, `os.popen`, `os.exec*`, `_posixsubprocess.fork_exec`, and `subprocess.Popen` to raise `SandboxDenied` (`sandbox_denied`), tracked separately as `sandbox_denied_on_reference`. |
| Output truncation | `_clip()` | Default `2000` chars per stream (`stdout`/`stderr`), recording omitted char counts. |

### Known Non-Kernel Boundaries & Platform Limitations

1. **In-process Python network and process guards are not kernel boundaries.**
   When kernel network namespaces (`unshare -rn`) are unavailable in the host
   environment, `src/tasks/sandbox.py` relies on `_sandbox_guard.py` inside the
   child Python process and explicitly records
   `"network_boundary": "in_process_python_guard (not a kernel namespace)"` in
   every result record. Adversarial code using `ctypes`, C extensions, or direct
   syscalls can bypass Python-level attribute patching.
2. **macOS (Darwin) does not enforce `RLIMIT_AS`.**
   Darwin virtual address space semantics reject `resource.setrlimit(RLIMIT_AS)`
   with `ValueError`/`OSError`. On `darwin`, `src/tasks/sandbox.py` attempts a
   best-effort `RLIMIT_DATA` fallback, omits `rlimit_as` from `layers`, and
   records `"memory_rlimit_enforced": false` together with an explicit note in
   `platform_notes` inside `isolation_report()`. OS-level `memory_mb` capping is
   not guaranteed on macOS.
3. **No filesystem namespace, chroot, or seccomp filter.**
   The child executes under the invoking user's OS permissions without mount
   isolation or syscall filtering. Host files readable by that user remain
   accessible unless isolated externally.
4. **File count is not capped.**
   `RLIMIT_FSIZE` limits bytes per individual file, not the number of files
   created in the temporary working directory.

### Running Untrusted Models at Scale

When evaluating external, untrusted, or third-party models at scale—especially
on `test_generation` tasks that execute generated code—wrap the benchmark inside
an ephemeral **Linux container or VM**:

- Disable container networking (`--network=none`) for offline grading/sandbox
  runs, or separate API-calling steps from sandbox grading steps.
- Mount the root filesystem read-only (`--read-only`) with a size-bounded
  `tmpfs` for temporary working directories.
- Run as an unprivileged non-root UID with all Linux capabilities dropped
  (`--cap-drop=ALL`) and `--security-opt=no-new-privileges`.
- Enforce cgroup memory, CPU, and PID limits at the container/VM boundary.
- Never bind-mount `.env`, cloud CLI credentials, SSH keys, or sensitive host
  directories into a container that executes model-generated code.
