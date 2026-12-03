# korean-token-compression-benchmark

[English](README.md) | **한국어**

프롬프트와 도구 출력 압축이 UTF-8 바이트가 아니라 **API 과금 토큰 청구액**을 실제로 줄이는지 한국어와 영어로 나눠 잰다.

1. **UTF-8 바이트와 API 청구 토큰은 언어·토크나이저에 따라 어긋나는데**, 시중 도구 다수가 바이트 절감률만 보고한다.
2. **한국어 프롬프트 압축의 다국어 논문은 2026-08 기준 arXiv 0건**이었다([`docs/RESEARCH.md`](docs/RESEARCH.md)).
3. **프롬프트 캐시를 깨거나 입력을 1,024토큰 최소 길이 아래로 내리면** 토큰을 줄이고도 청구액이 오른다(캐시 쓰기 1.25~2배 할증 또는 읽기 90% 할인 소실).

| 관측 축 | 출처 구분 및 조건 | 결과 |
|---|---|---|
| **바이트↔토큰 괴리** | `live_api_recorded` · `gpt-5-6-sol` & `gpt-5.4` · `tokenizer: unverified` · 2026-08-27 · n=96 | 실무형 혼합(한글 어절 37~40%) **+2.6%** vs 한국어 산문(94.9%) **+13.1%** — 같은 모델 안에서 5배 차이. |
| **통과 1건당 비용** | `live_api_recorded` · `gpt-5.4` · `tokenizer: unverified` · 6회 실행 · 2026-08-29 · n=972 | 캐시 미적용 디버깅 **영어 −5.8% / 한국어 −4.4%** vs 캐시 활성 테스트 생성 **영어 +4.2% / 한국어 +16.8%**(한국어 캐시 읽기 `26,624 → 0`, 청구 입력 토큰 **−21.5%**인데 입력 청구액 **+26.8%**). |
| **캐시 쓰기 절벽** | `live_api_recorded` · `gpt-5-6-sol` · `tokenizer: unverified` · 2026-08-30 · n=540 스윕 | 5단계(`3.29×`) 입력 비용 **−69.6%**에서 6단계(`6.08×`) **−66.0%**로 역전(+3.6%p); 웜 캐시 손익분기(논문 식 6, `ρ=0.8902`, `β=0.10`)는 **4.42×**(`α=1.25`)~**5.03×**(`α=1.00`) 필요. |
| **`caveman` 전보체 압축** | `offline_tokenizer_and_cost_model` · `o200k_base` · `실측 API 호출 0건` | 순수 산문 `full` 절감 **영어 +21.7%** vs **한국어 +5.9%**; 판정 fixture `full` 참조 끊김 **한국어 33.3%**(`11/6/0/1` I/D/U/B) vs **영어 11.1%**(`5/2/1/10`); 과축약 출력은 결정론적 코드 판정기 **6/6 실패**(`anchor_missing` / `missing_required` / `defect_survived`). |

![한국어·영어 과금 토큰 및 캐시 손익분기 파레토](docs/assets/paper/headline-pareto-ko-en.svg)

## 핵심 결과와 증명 경계

### 기록된 실측·오프라인 표본이 보여 주는 것

- **바이트 절감률과 총 청구액 절감률은 자가 다르다.** 캐시가 꺼진 `gpt-5.4` 실측(`tokenizer: unverified`, 2026-08-27, n=36)에서 옵션 B(도구 출력 압축, 구조 2단계)는 바이트 `12.6%`·청구 입력 토큰 `15.7%`를 줄였지만 출력 단가가 입력의 6배라 총 청구액 절감 상한은 **5.3%**에 그쳤다(관측된 통과 1건당 비용 **−2.1%**).
- **프롬프트 캐시가 압축의 손익 부호를 뒤집는다.** 같은 모델 `gpt-5.4` 6회 맞댐(`2026-08-29`, n=972)에서 캐시가 없는 디버깅은 양 언어 모두 통과 1건당 비용이 내렸지만, 캐시가 켜진 테스트 생성은 압축이 입력을 1,024토큰 미만으로 내려 캐시 읽기가 0이 되면서 비용이 오히려 올랐다.
- **강한 압축은 캐시 절벽과 참조 소실 벽에 동시에 걸린다.** 6단계 스윕(`gpt-5-6-sol`, `2026-08-30`, n=540)에서 5단계(`3.29×`)→6단계(`6.08×`)로 올리자 캐시 적중이 `6/9 → 0/9`로 끊기며 한국어 입력 비용이 `+3.6%p` 악화했다. 판정 fixture 24건 기준(`offline_tokenizer_and_cost_model`, `o200k_base`) 어느 옵션도 심각한 참조 소실 없이 `4.42×~5.03×` 손익분기 천장에 닿지 못한다.
- **영어 중심 전보체 압축은 한국어 효율이 낮고 근거 판정기를 깬다.** `offline_tokenizer_and_cost_model`(`실측 API 호출 0건`)에서 `caveman` `full`은 영어 산문을 한국어보다 3.7배 더 줄였고(`+21.7%` vs `+5.9%`, `o200k_base`), 한국어 판정 fixture에서 정의부 소실 끊김(`33.3%` vs `11.1%`)이 더 많이 발생했다. 합성 과축약 응답(`caveman_ultra_over_terse`)은 결정론적 코드 판정기를 `6/6` 실패했다(모듈 미임포트 프로브 `2/2` 포함 시 총 8건 기각).

### 지금 증명하지 않는 것

- **모델 간 통과율 비교:** 서로 다른 모델(`gpt-5.4` vs `gpt-5.4-mini`)의 통과율 비교는 보류한다. 코드 리뷰 계열이 모든 옵션에서 `0%`였고 판정기 관대함·뉘앙스 손실 경계가 닫히지 않았기 때문이다. 통과 1건당 비용은 같은 모델 맞댐에서 통과 수 분모가 고정된 조합만 인용한다.
- **서로 다른 토크나이저 계열 일반화:** 실측 배포 셋(`gpt-5-6-sol`, `gpt-5.4`, `gpt-5.4-mini`)은 모든 fixture에서 입력 토큰 수가 1토큰도 다르지 않았다(`tokenizer: unverified`). 다른 토크나이저 계열 차이는 실측하지 않았다.
- **날짜를 건너뛴 흔들림:** 6회 재실행 측정(`n=972`, 95% 반폭 `±3.5~6.9%p`, 이 표본에서 `±5%p` 이내로 좁히려면 `9~35회` 반복 필요)은 56분 창 안에서 수행됐으며 일간 프로바이더 변동은 측정하지 않았다.
- **`caveman` 옵션의 실측 API 통과율:** 이 릴리스의 `E_caveman_*` 수치는 전부 `offline_tokenizer_and_cost_model`(`o200k_base` / `cl100k_base`, `실측 API 호출 0건`)과 통제된 합성 판정 프로브(`20/20` 불변식)에서 나왔다. `E_caveman_*`의 실측 LLM 통과율은 측정하지 않았다.

### 빠른 안내

| 목적 | 이동 |
|---|---|
| 전체 실측 결과·표·부록 보기 | [`docs/PAPER.md`](docs/PAPER.md) (기계 가독판: [`docs/PAPER.agent.md`](docs/PAPER.agent.md)) |
| 60초 안에 결정론적 오프라인 검증 돌리기 | [`#빠른-시작`](#빠른-시작) |
| 직접 보유한 실측 API 엔드포인트로 실행하기 | [`#실측-api-실행`](#실측-api-실행) |
| 측정 지표·비교 가능 조건 확인하기 | [`docs/MEASUREMENT.md`](docs/MEASUREMENT.md) |
| 선행 압축 문헌과 프로바이더 캐시 정책 보기 | [`docs/RESEARCH.md`](docs/RESEARCH.md) |

> **실증 LLM 비용-효율 시리즈** — [`hyeonsangjeon/when-reasoning-pays-off`](https://github.com/hyeonsangjeon/when-reasoning-pays-off)와 같은 측정 원칙을 공유한다. 대리 길이 대신 API 과금 토큰, 결정론적 코드 판정기, 실측과 오프라인 근거의 명시적 분리, 그리고 증명하지 않는 범위의 전면 공개를 기준으로 삼는다.

## 빠른 시작

[`uv`](https://docs.astral.sh/uv/)만 있으면 된다([`.python-version`](.python-version)에 Python 3.12 고정, [`pyproject.toml`](pyproject.toml) 지원 범위 `>=3.11,<3.14`). **API 키 0개**, **네트워크 호출 0건**으로 끝난다.

```bash
make eval
```

`make eval`은 아래 네 단계를 결정론적으로 순서대로 실행한다(보통 30초 미만):

1. **전체 pytest 스위트(`228`개 테스트):** 하네스, 총 입력 토큰 복원, 단가 계산, 구조(`L1~L6`)·`caveman` 압축기, 참조 쌍 검사, 격리 테스트 실행, 집계·스윕·흔들림 리포트, OSS 위생 감사를 검증한다.
2. **압축기 자체 검증(`--check`):** `data/public/` 전체에서 `src.compressors.structural`과 `src.compressors.caveman`의 결정론성과 단조 바이트 감소를 확인한다.
3. **오프라인 토크나이저·캐시 손익분기·판정기 스트레스 평가** ([`tools/offline_eval.py`](tools/offline_eval.py)): 판정 fixture 24건과 순수 산문 `tokens_per_word` 4건(스모크 3건 포함 총 공개 fixture `31`건)을 `tiktoken:o200k_base`·`cl100k_base`로 14개 옵션에 걸쳐 평가하고, 논문 식 6 웜 캐시 손익분기(`α=1.25`에서 `4.42×`, `α=1.00`에서 `5.03×`, `α=2.00`에서 `3.24×`)와 결정론적 판정기 프로브 `20/20`(`Locations` v2, 격리 `GeneratedTests`)을 검증한다.
4. **그림·앵커 무결성 검사** ([`tools/check-paper-figures.py`](tools/check-paper-figures.py), [`tools/check-paper-anchors.py`](tools/check-paper-anchors.py)).

추가 오프라인 명령:

```bash
make test     # 228개 pytest 테스트만 실행
make charts   # 논문 SVG 및 헤드라인 파레토 그림 재생성 + 검증
make audit    # allowlist 기준 OSS 위생 감사 + 일반 사전 점검 실행
```

**`make eval`이 증명하는 것 vs 증명하지 않는 것:**

- **증명하는 것:** 압축기, 결정론적 코드 판정기, 격리 메타데이터, 오프라인 `o200k_base`/`cl100k_base` 절감 행렬, 식 6 손익분기 산식, SVG 그림, 문서 앵커가 회귀 없이 결정론적으로 재현된다.
- **증명하지 않는 것:** 실제 API 과금 토큰 수, 실제 캐시 적중률, 실제 LLM 통과율(`실측 API 호출 0건`).

## 실측 API 실행

엔드포인트 주소와 자격 증명은 저장소에 커밋하지 않는다. [`.env.sample`](.env.sample)을 `.env`(gitignore 대상)로 복사해 주소를 채우고([`config.yaml`](config.yaml)에 임의의 OpenAI 호환 프로바이더 추가 가능), 로그인한 뒤 실행한다.

```bash
cp .env.sample .env      # 엔드포인트 주소 채우기 (.env 커밋 금지)
make eval-live ARGS="--option A B --lang ko en"
```

[`scripts/run-benchmark.sh`](scripts/run-benchmark.sh)는 실행 직전에 Microsoft Entra ID 단기 토큰을 메모리 환경변수 `BENCH_API_KEY`로만 주입하며 파일에 기록하지 않는다. 직접 실행해도 같다.

```bash
scripts/run-benchmark.sh --option A B --lang ko en
```

### 오프라인 하네스 배선 점검 (`mock` 프로바이더)

엔드포인트 없이 러너와 JSONL 집계 배선만 확인할 때는 `.env`에 쓰지 말고 명령줄에서만 프로바이더 역할을 바꾼다.

```bash
BENCH_PRIMARY_PROVIDER=mock BENCH_TARGET_PROVIDER=mock \
  uv run --python 3.12 --with pyyaml python -m src.harness.runner \
  --option A --family smoke --repeats 1
uv run --python 3.12 --with pyyaml python -m src.report.aggregate <output.jsonl>
```

`mock` 실행 레코드는 `measurement_mode: "mock_wiring"`으로 표시되며 배선 확인 전용이다. 여기서 나온 토큰 수와 비용은 가짜 값이므로 벤치마크 결과로 인용하지 않는다.

## 실험 매트릭스

모든 옵션은 [`config.yaml`](config.yaml) 단일 원장에 고정해 한 번에 하나의 축만 움직이게 설계했다.

| 옵션 | 모델 역할 | 압축기 | 프롬프트 프로토콜 | 검증하는 축 |
|---|---|---|---|---|
| **옵션 A(무압축 기준선)** | `primary`, `target` | `passthrough` | `standard` | 무압축 기준 분모(같은 모델·같은 태스크끼리만 짝지음). |
| **옵션 B(도구 출력 압축)** | `target` | `structural`(`L2`) | `standard` | 단일 강도 CPU 도구 출력 압축(`system`·`instruction` 무수정으로 캐시 접두사 유지). |
| `B_level1`~`B_level6` | `primary`, `target` | `structural_l1`~`l6` | `standard` | 6단계 강도 스윕(`L1~L3` 무손실, `L4~L6` 손실); 압축비 대비 캐시 절벽·품질 변화 분리 측정. |
| **옵션 C(저비용 모델 대조군)** | `cheap` | `passthrough` | `standard` | 더 싼 모델 대조군(같은 태스크를 싼 모델로 실행; **상위 모델 재시도 아님**). |
| **옵션 D(B+C 병행)** | `cheap` | `passthrough` | `standard` | 옵션 A~C 결과 확인 뒤 2차 설계용 예약 슬롯. |
| `E_caveman_input_{lite,full,ultra}` | `target` | `caveman_{lite,full,ultra}` | `standard` | `tool_outputs` 전용 전보체 입력 압축(`ultra` 손실); 캐시 접두사 무수정. |
| `E_caveman_output_{lite,full,ultra}` | `target` | `passthrough` | `caveman_output_{lite,full,ultra}` | 시스템 프롬프트 기반 간결 응답 프로토콜; 캐시 접두사 변경(`protocol_system_delta_bytes` 기록). |
| `E_caveman_hybrid` | `target` | `structural_l2` | `caveman_output_lite` | 구조 2단계 입력 압축 + 전보체 출력 프로토콜 병행; 캐시 접두사 변경. |

## 측정 규칙과 레코드 출처 구분

상세 비교 규칙은 [`docs/MEASUREMENT.md`](docs/MEASUREMENT.md)에 있다. 모든 레코드와 요약 파일은 아래 불변식을 따른다.

- **`measurement_mode` 명시 분리:**
  - `live_api`(및 공개 요약 매니페스트 [`docs/assets/paper/recorded-live-summary.json`](docs/assets/paper/recorded-live-summary.json)의 `live_api_recorded`): 실제 API 호출. `raw_usage` 원본, `model`, `tokenizer`(미확인 시 `"unverified"`), 실행일, `harness`, `billing_mode`, `turn_count`를 함께 남긴다.
  - `offline_tokenizer_and_cost_model`(및 레코드 스키마의 `offline_tokenizer`): 로컬 진단 토크나이저(`o200k_base`/`cl100k_base`) 계측과 해석적 비용 식(`실측 API 호출 0건`). 과금 토큰과 섞지 않는다.
  - `mock_wiring`: `provider.type: mock` 배선 점검용 합성 출력. 실측치로 취급하지 않는다.
- **`usage` 원본 보존과 총 입력 복원:** 모든 실측 레코드는 프로바이더 `usage` 원본을 그대로 남기고, 캐시 브레이크포인트 이후 잔여분만 보고하는 프로바이더에서는 총 입력을 `cache_read + cache_write + input`으로 복원한다.
- **캐시 지표 추정 금지:** 캐시 읽기·쓰기 필드를 주지 않는 프로바이더는 `cached_tokens_source: "not_reported"`와 `null`로 기록한다(`0`이나 추정치를 채우지 않는다).
- **결정론적 코드 판정기 필수:** `require_judge: true`로 판정기 없는 fixture를 로드 단계에서 거부한다(`code_review`·`debugging`은 `Locations` v2, `test_generation`은 격리 `GeneratedTests`). `always_pass`는 `tokens_per_word`와 `smoke`에만 허용하며 통과율 분모에서 자동 제외한다.
- **참조 쌍 온전성과 통과율 분리:** 정의–사용 쌍 네 상태(`intact` / `dangling` / `use_lost` / `both_lost`)는 선행 진단 지표로만 기록하며 통과/실패와 섞지 않는다. 압축을 세게 걸면 양쪽이 다 사라져 `dangling_rate`가 다시 `0`으로 내려가므로 네 상태를 항상 함께 표기한다.

## 재현성 등급

| 등급 | 범위 | 실행 방법 | 보장 수준 |
|---|---|---|---|
| **Tier 1** | 공개 근거 및 오프라인 검증 | `make eval`, `make charts`, `make audit` | 자격 증명·네트워크 없이 228개 테스트, 오프라인 행렬, 20개 판정 프로브, SVG 그림([`docs/assets/paper/recorded-live-summary.json`](docs/assets/paper/recorded-live-summary.json) + 오프라인 계산)을 비트 단위로 동일하게 재현한다. |
| **Tier 2** | 동일 방법 실측 재실행 | `cp .env.sample .env && make eval-live ARGS="..."` | 보유한 OpenAI 호환 엔드포인트와 자격 증명으로 같은 fixture·압축기·단가 원장·결정론적 판정기를 그대로 재실행한다. |
| **Tier 3** | 실측 수치의 완전 동일 재현 | 보장 불가 | 프로바이더 배포가 `temperature=0.0`과 고정 `seed`에서도 비결정적이며(`gpt-5-6-sol`은 사용자 지정 `temperature` 거부), 출력 길이가 최대 2배 흔들리고 캐시 적중 수도 회차마다 달라진다. 반복 흔들림을 직접 재야 한다. |

## 실패 경로와 진단

- **자격 증명 누락(`make eval-live`, 종료 코드 `2`):** `.env`, `BENCH_PRIMARY_BASE_URL`, `OPENAI_API_KEY`가 없으면 즉시 실패하며 절대 `mock`으로 조용히 내려가지 않는다. [`scripts/run-benchmark.sh`](scripts/run-benchmark.sh) 역시 엔드포인트 누락이나 `az account show` 미인증 시 종료 코드 `2`를 반환한다.
- **공개 전 점검 종료 코드([`scripts/pre-release-scan.sh`](scripts/pre-release-scan.sh)):** `0` = 적발 없음, `1` = 적발 있음(릴리스 중단), `2` = 점검 불가(기본 모드에서 `BENCH_RELEASE_SCAN_PATTERNS` 누락 시 통과 대신 실패-닫힘). `make audit`이 호출하는 `--generic-only` 모드는 일반 위생·비밀값·개인경로·출처 검사만 돌리며 공개 릴리스 승인이 아님을 경고로 출력한다.
- **실행 격리와 Linux vs macOS(Darwin) 차이([`src/tasks/sandbox.py`](src/tasks/sandbox.py), [`SECURITY.md`](SECURITY.md)):** 모든 `GeneratedTests` 레코드는 실제 적용된 격리 계층을 `isolation_report()`로 싣는다. Linux는 `RLIMIT_AS`(`512 MB`, `memory_rlimit_enforced: true`)를 적용하지만 macOS(Darwin)는 커널이 `RLIMIT_AS`를 거부하므로 `rlimit_as`를 빼고 `memory_rlimit_enforced: false`와 `platform_notes`를 기록한다. 네트워크 차단은 커널 네임스페이스가 아닌 프로세스 내부 파이썬 가드(`network_boundary: "in_process_python_guard (not a kernel namespace)"`)이며, 가드 거부는 `sandbox_denied_on_reference`로 별도 기록한다.
- **OSS 위생 게이트(`make audit`):** [`tools/audit_oss.py`](tools/audit_oss.py) `--allowlist-only`(비밀값, 개인 경로, 비합성 이메일, 금지 디렉터리, fixture `source.origin`, allowlist 마크다운 상대 링크)와 `scripts/pre-release-scan.sh --generic-only`를 순서대로 실행한다.

## 공개 배포 방식과 저장소 구성

이 공개 저장소는 [`scripts/release-public.sh`](scripts/release-public.sh)가 명시적 파일 allowlist(`RELEASE_PATHS`)로 찍어 내는 **단방향 감사 릴리스 스냅샷**이다.

```text
작업 저장소 태그  ->  공개 전 자동 점검  ->  공개 저장소 단일 커밋 스냅샷
```

개발 이력, 내부 설계 문서, 실측 원본 JSONL, 일회성 개발 스크립트는 비공개 작업 저장소에 남고 공개 스냅샷에 들어가지 않는다. 이슈와 Pull Request는 여기서 받으며 검증을 거쳐 다음 감사 릴리스 스냅샷에 반영된다.

```text
.python-version             uv 워크플로용 Python 3.12 고정
Makefile                    실행 타깃: eval, test, charts, audit, eval-live
pyproject.toml              패키지 메타데이터, 선택 의존성, pytest 설정
requirements.txt            최소 런타임 의존성(PyYAML)
config.yaml                 단일 실험 원장(모델·단가·옵션)
.env.sample                 엔드포인트 환경변수 서식(.env 커밋 금지)
README.md / README.ko.md    영어·한국어 문서
CONTRIBUTING.md             기여 규칙, 압축기·fixture 불변식
SECURITY.md                 보안 취약점 비공개 제보 및 격리 위협 모델
LICENSE                     MIT(코드·문서) + CC0-1.0 fixture 고지
data/public/                한국어·영어 짝 공개·합성 fixture + 스키마 안내
src/
  compressors/              구조 압축(L1~L6), caveman(lite/full/ultra), 선택 LLMLingua-2
  harness/                  OpenAI 호환 클라이언트, 단가 계산, usage 원본, JSONL 레코드
  tasks/                    태스크 로더, 언어 분포 측정, Locations v2, 격리 GeneratedTests, 참조 쌍
  report/                   집계기(비용·토큰비·흔들림·압축 스윕)
tests/                      결정론적 pytest 테스트 228개
tools/                      공개 검증·차트 스크립트 6종(offline_eval, headline-pareto, paper-figures, checks, audit_oss)
scripts/                    run-benchmark.sh, pre-release-scan.sh, release-public.sh
docs/
  PAPER.md                  실측 결과·표·부록 전체(기계 가독판: docs/PAPER.agent.md)
  MEASUREMENT.md            측정 지표, 비교 조건, 출처 분리 원칙
  RESEARCH.md               선행 압축 문헌 및 프로바이더 캐시 정책 조사
  assets/paper/             재현 가능한 SVG 그림 + SHA-256 색인 recorded-live-summary.json
```

fixture 형식과 언어 분포 검사(`python -m src.tasks.language_mix data/public --lang ko`)는 [`data/public/README.md`](data/public/README.md)에 적혀 있다.

## 기여·보안·라이선스

- **기여 안내:** 압축기·fixture 불변식과 PR 체크리스트는 [`CONTRIBUTING.md`](CONTRIBUTING.md)를 따른다.
- **보안 및 격리 위협 모델:** 비공개 취약점 제보 절차와 외부 모델 대량 평가 시 컨테이너 격리 권고는 [`SECURITY.md`](SECURITY.md)를 참조한다.
- **라이선스:** 코드와 문서는 **MIT 라이선스**([`LICENSE`](LICENSE))를 따른다. `data/public/` 아래 태스크 fixture는 파일별 `source.license` 필드에 명시된 조건을 따르며, 이 스냅샷의 fixture는 전부 **CC0-1.0**(퍼블릭 도메인 기증)이다.
