#!/usr/bin/env bash
# 벤치마크 실행 래퍼.
#
# 하는 일은 두 가지뿐이다.
#   1. 엔드포인트 환경변수를 .env 에서 읽어 온다 (.env 는 gitignore 대상이다)
#   2. Microsoft Entra ID 액세스 토큰을 **실행 직전에** 발급해 BENCH_API_KEY 로 넘긴다
#
# 토큰을 파일에 쓰지 않는다. 셸 변수로만 들고 있다가 자식 프로세스 환경으로 넘긴다.
# 토큰 수명이 약 1시간이라 매 실행마다 새로 발급한다.
#
# 사용:
#   scripts/run-benchmark.sh --option A --lang ko en
#   scripts/run-benchmark.sh --option A C --family smoke --repeats 1
#   BENCH_MODULE=src.report.aggregate scripts/run-benchmark.sh results/<run>.jsonl
#
# 인터프리터와 진입점은 환경변수로 바꿀 수 있다. 인증 절차를 복사한 스크립트를 하나 더
# 만들지 않으려는 것이다 — 토큰을 다루는 곳이 둘이 되면 그 중 하나가 먼저 틀어진다.
#   BENCH_PYTHON  실행할 파이썬 (기본 python3). 무거운 의존성을 별도 가상환경에 둔
#                 확인 실행에 쓴다. 예: .venv-llmlingua/bin/python
#   BENCH_SCRIPT  모듈(-m) 대신 실행할 스크립트 경로. 지정하면 BENCH_MODULE 을 무시한다
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# ---------------------------------------------------------------- 엔드포인트
# 리소스 주소는 저장소에 커밋하지 않는다. .env 는 gitignore 되어 있고,
# 채워야 할 항목의 형태는 .env.sample 에 있다.
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

missing=()
for var in BENCH_PRIMARY_BASE_URL BENCH_CHEAP_BASE_URL BENCH_OPEN_WEIGHT_BASE_URL; do
  [[ -n "${!var:-}" ]] || missing+=("$var")
done
if (( ${#missing[@]} )); then
  echo "[run-benchmark] 엔드포인트 환경변수 없음: ${missing[*]}" >&2
  echo "[run-benchmark] .env.sample 을 .env 로 복사해서 채운다. .env 는 커밋되지 않는다." >&2
  exit 2
fi

# ------------------------------------------------------------------- 인증
if ! az account show >/dev/null 2>&1; then
  echo "[run-benchmark] Azure CLI 로그인이 없다. 'az login' 후 다시 실행한다." >&2
  exit 2
fi

# accessToken 과 expiresOn 을 한 번에 받아서, 토큰은 변수로만 두고 만료 시각만 찍는다.
_token_json="$(az account get-access-token \
  --resource https://cognitiveservices.azure.com \
  --query '{t:accessToken, e:expiresOn}' -o json)"

BENCH_API_KEY="$(printf '%s' "$_token_json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["t"])')"
_expires="$(printf '%s' "$_token_json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["e"])')"
unset _token_json
export BENCH_API_KEY

if [[ -z "$BENCH_API_KEY" ]]; then
  echo "[run-benchmark] 토큰 발급 실패." >&2
  exit 2
fi

echo "[run-benchmark] Entra ID 토큰 발급됨 (만료 $_expires). 긴 실행은 만료 전에 끝나야 한다." >&2

# ------------------------------------------------------------------- 실행
PY="${BENCH_PYTHON:-python3}"
if [[ -n "${BENCH_SCRIPT:-}" ]]; then
  echo "[run-benchmark] $PY $BENCH_SCRIPT" >&2
  exec "$PY" "$BENCH_SCRIPT" "$@"
fi
MODULE="${BENCH_MODULE:-src.harness.runner}"
exec "$PY" -m "$MODULE" "$@"
