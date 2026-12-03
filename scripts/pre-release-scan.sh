#!/usr/bin/env bash
# 공개 전 자동 점검.
#
# 릴리스 트리에 나가면 안 되는 것이 남아 있는지 본다. 통과가 곧 "공개해도 안전"이라는
# 보증은 아니고, **기계가 잡을 수 있는 것만** 잡는다. 사람 검토를 대체하지 않는다.
#
# 보는 것 다섯 가지:
#   1. 금칙어 스캔 — 조직명·제품명·인명·외부에서 받은 수치 (--generic-only 에서만 생략)
#   2. 비공개 문서 디렉터리가 트리에 남아 있는지
#   3. 외부에서 받은 데이터가 섞여 있는지 (fixture 출처 검사 포함)
#   4. 비밀값 (.env, JWT, OpenAI/Anthropic/GitHub/Google/AWS/Slack 키, 개인키, 실주소)
#   5. 개인 경로(/Users, /home, Windows Users)와 비합성 이메일 주소
#
# **금칙어 목록은 이 저장소에 커밋하지 않는다.** 패턴 자체가 감추려는 정보라서,
# 저장소에 넣으면 점검 대상을 점검 도구가 유출한다. 목록은 저장소 밖(또는
# gitignore 된 경로)에 두고 경로만 환경변수로 넘긴다.
#
#   BENCH_RELEASE_SCAN_PATTERNS=/path/to/patterns.txt scripts/pre-release-scan.sh
#
# 지정이 없으면 docs/private/release-scan-patterns.txt 를 본다 (gitignore 대상).
# **목록을 못 찾으면 통과가 아니라 실패다.** 조용히 통과하는 점검은 점검이 아니다.
#
# CI 나 비공개 금칙어 목록이 없는 환경에서는 `--generic-only` 로 2~5번 일반 위생
# 검사만 돌릴 수 있다. 이 모드는 1번 고객·조직 금칙어 검사를 건너뛰므로 **절대
# 공개 릴리스 승인으로 취급하지 않는다.** 실제 릴리스(`scripts/release-public.sh`)는
# 항상 기본 전체 모드로 실행한다.
#
# 목록 형식: 한 줄에 확장 정규식(grep -E) 하나. `#` 로 시작하는 줄과 빈 줄은 건너뛴다.
#
# 적발 목록을 20건에서 자를 때 `head` 를 쓰지 않는다. `head` 는 세다 만 뒤 파이프를
# 닫아 앞 단계에 SIGPIPE 를 보내고, `pipefail` 이 그 141 을 파이프라인 상태로 올리며,
# `set -e` 가 거기서 스크립트를 끝낸다 — **적발이 20건을 넘는 순간 점검이 중단되고
# 나머지 검사(2~5)를 아예 안 한다.** 걸린 게 많을수록 덜 보는 점검이 된다.
# `sed -n '1,20p'` 는 입력을 끝까지 읽으므로 앞 단계가 죽지 않는다.
#
# 사용:
#   scripts/pre-release-scan.sh                       # 전체 점검 (작업 트리, 실패-닫힘)
#   scripts/pre-release-scan.sh <릴리스-트리-경로>    # 전체 점검 (릴리스 트리)
#   scripts/pre-release-scan.sh --generic-only [트리] # 일반 위생 검사만 (2~5번, 릴리스 승인 아님)
#
# 두 모드가 보는 파일 집합이 다르다.
#
#   작업 트리 — git 이 추적하는 파일과, 추적하지 않지만 gitignore 되지도 않은 파일.
#     **gitignore 된 경로는 보지 않는다.** 커밋될 수 없는 파일은 릴리스 트리로
#     넘어갈 수 없으므로 점검 대상이 아니다. 빼기 전에는 가상환경의 설치 패키지
#     11만여 개까지 훑어서 적발이 수백 건씩 나왔고, **진짜 적발이 그 아래 묻혔다.**
#     덜 보게 하려는 완화가 아니라 못 보게 되던 것을 고치는 것이다.
#
#     대신 이 모드는 gitignore 된 파일 안의 비밀값을 보지 못한다. 그건 이 점검이
#     아니라 "토큰 값을 어떤 파일에도 적지 않는다"는 운영 규칙이 막는다.
#     `.env` 와 `docs/private/` 가 있는지는 파일 목록과 무관하게 아래 2·4 가
#     그대로 본다.
#
#   릴리스 트리 — 있는 파일을 전부 본다. 거기 있는 것은 전부 나갈 것이므로
#     예외를 두지 않는다. 릴리스 트리는 git 저장소가 아니라서 자동으로 이쪽이다.
#
# 종료 코드: 0 = 걸린 것 없음 / 1 = 걸린 것 있음 / 2 = 점검을 수행하지 못함
#
# 주의: 적발 출력에는 감추려던 문자열이 그대로 찍힌다. 이 출력을 공개 위치
# (이슈, 로그 수집기, 채팅)에 붙여 넣지 않는다.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GENERIC_ONLY=0
TREE_ARG=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --generic-only)
      GENERIC_ONLY=1
      shift
      ;;
    -h|--help)
      cat <<EOF
사용: $0 [--generic-only] [TREE]

  기본 모드      : 1~5번 전체 점검 (BENCH_RELEASE_SCAN_PATTERNS 또는
                   docs/private/release-scan-patterns.txt 필수; 없으면 종료 코드 2)
  --generic-only : 2~5번 일반 위생·비밀값·개인경로·이메일 점검만 실행
                   (1번 비공개 금칙어 스캔을 생략하므로 릴리스 승인이 아님)
EOF
      exit 0
      ;;
    -*)
      echo "[scan] 알 수 없는 옵션: $1" >&2
      exit 2
      ;;
    *)
      if [[ -n "$TREE_ARG" ]]; then
        echo "[scan] 대상 트리는 하나만 지정할 수 있다: $1" >&2
        exit 2
      fi
      TREE_ARG="$1"
      shift
      ;;
  esac
done

TREE="${TREE_ARG:-$REPO_ROOT}"

if [[ ! -d "$TREE" ]]; then
  echo "[scan] 점검할 디렉터리가 없다: $TREE" >&2
  exit 2
fi
TREE="$(cd "$TREE" && pwd)"

PATTERNS=""
PATTERNS_IN_TREE=""
if (( ! GENERIC_ONLY )); then
  PATTERNS="${BENCH_RELEASE_SCAN_PATTERNS:-$REPO_ROOT/docs/private/release-scan-patterns.txt}"
  if [[ ! -f "$PATTERNS" ]]; then
    cat >&2 <<EOF
[scan] 금칙어 목록을 찾지 못했다: $PATTERNS

  목록이 없으면 점검을 **수행한 것이 아니다.** 통과로 처리하지 않는다.
  목록은 저장소 밖 또는 gitignore 된 경로에 두고 경로를 넘긴다.

    BENCH_RELEASE_SCAN_PATTERNS=/path/to/patterns.txt $0 $TREE

  CI 등에서 일반 위생 검사(2~5번)만 돌리려면 --generic-only 를 명시한다
  (이 모드는 릴리스 승인이 아니다).

  형식: 한 줄에 확장 정규식 하나. '#' 주석과 빈 줄은 무시한다.
EOF
    exit 2
  fi
  # 목록 파일이 점검 대상 트리 안에 있으면 자기 자신을 적발한다 — 목록에 적힌 것이
  # 곧 금칙어이므로 반드시 걸린다. 의미 없는 적발이라 대상에서 뺀다.
  # (릴리스 트리에는 애초에 목록이 없어야 정상이다.)
  PATTERNS_ABS="$(cd "$(dirname "$PATTERNS")" && pwd)/$(basename "$PATTERNS")"
  [[ "$PATTERNS_ABS" == "$TREE/"* ]] && PATTERNS_IN_TREE="$PATTERNS_ABS"
fi

echo "[scan] 대상 트리 : $TREE"
if (( GENERIC_ONLY )); then
  echo "[scan] 모드      : --generic-only (일반 위생 검사 2~5번만 실행)"
  echo "[scan] [경고] 비공개 고객·조직 금칙어 스캔(1번)을 건너뛰었다."
  echo "[scan] [경고] 이 통과는 공개 릴리스 승인이 아니다. 실제 릴리스 전에는"
  echo "[scan] [경고] BENCH_RELEASE_SCAN_PATTERNS 를 지정해 전체 점검을 실행해야 한다."
else
  echo "[scan] 금칙어 목록: $PATTERNS (내용은 출력하지 않는다)"
fi
echo

findings=0

# 점검 대상 트리가 그 자체로 git 저장소의 최상위일 때만 git 목록을 쓴다.
# **최상위일 때만인 것이 중요하다.** 릴리스 트리를 저장소 안에 만들면 그 디렉터리는
# 대개 gitignore 되어 있고, 그러면 git 목록이 0개를 내면서 아무것도 안 보고
# 통과한다. 조용히 통과하는 점검은 점검이 아니므로 그런 트리는 find 로 간다.
GIT_MODE=""
if TREE_TOP="$(git -C "$TREE" rev-parse --show-toplevel 2>/dev/null)" \
   && [[ "$TREE_TOP" == "$TREE" ]]; then
  GIT_MODE="1"
fi

# 점검 대상에서 뺄 경로. .git 은 히스토리라 릴리스 트리에 없어야 정상이지만,
# 작업 트리를 그대로 점검할 때 히스토리 전체를 훑으면 시간만 쓰고 의미가 없다.
# (히스토리는 애초에 공개 저장소로 넘어가지 않는다 — squash 1커밋이다.)
# `-c core.quotepath=false` 로 한글 파일명이 8진 이스케이프되어 누락되는 문제를 막는다.
_files() {
  if [[ -n "$GIT_MODE" ]]; then
    # --cached 는 지운 뒤 아직 커밋하지 않은 파일도 낸다. 없는 파일을 grep 에
    # 넘기면 세는 수가 실제와 어긋나므로 여기서 거른다.
    git -C "$TREE" -c core.quotepath=false ls-files --cached --others --exclude-standard \
      | while IFS= read -r rel; do
          local full="$TREE/$rel"
          [[ -f "$full" ]] && printf '%s\n' "$full"
        done
  else
    find "$TREE" \
      -path "$TREE/.git" -prune -o \
      -name '__pycache__' -prune -o \
      -name '*.pyc' -prune -o \
      -type f -print
  fi \
    | { [[ -n "$PATTERNS_IN_TREE" ]] && grep -vxF "$PATTERNS_IN_TREE" || cat; }
}

# macOS BSD xargs 와 Linux GNU xargs 모두에서 공백·한글 경로와 빈 입력을 안전하게 처리한다.
_xargs_grep() {
  _files | tr '\n' '\0' | xargs -0 -r grep "$@" 2>/dev/null || true
}

_strip_tree_prefix() {
  awk -v pfx="$TREE/" 'index($0, pfx) == 1 { print substr($0, length(pfx) + 1); next } { print }'
}

file_count="$(_files | wc -l | tr -d ' ')"
if [[ "$file_count" -eq 0 ]]; then
  echo "[scan] 점검할 파일이 하나도 없다: $TREE" >&2
  echo "       빈 목록을 통과로 처리하지 않는다." >&2
  exit 2
fi
if [[ -n "$GIT_MODE" ]]; then
  echo "[scan] 파일 목록 : git 추적 + 미추적 $file_count 개 (gitignore 된 경로는 보지 않는다)"
else
  echo "[scan] 파일 목록 : 트리 전체 $file_count 개"
fi
echo

# ------------------------------------------------------- 1. 금칙어 스캔
echo "1) 금칙어 스캔"
if (( GENERIC_ONLY )); then
  echo "   [경고] --generic-only 모드: 비공개 고객·조직 금칙어 스캔을 생략했다 (릴리스 승인 아님)"
else
  pattern_no=0
  while IFS= read -r pattern; do
    [[ -z "$pattern" || "$pattern" == \#* ]] && continue
    pattern_no=$((pattern_no + 1))
    # -I 로 바이너리를 건너뛴다. 매치가 없으면 grep 이 1을 내므로 || true 로 받는다.
    hits="$(_xargs_grep -InHiE -- "$pattern")"
    if [[ -n "$hits" ]]; then
      count="$(printf '%s\n' "$hits" | wc -l | tr -d ' ')"
      echo "   [적발] 패턴 #$pattern_no — $count 건"
      printf '%s\n' "$hits" | _strip_tree_prefix | sed -n '1,20p' | sed 's/^/      /'
      [[ "$count" -gt 20 ]] && echo "      … 외 $((count - 20))건"
      findings=$((findings + count))
    fi
  done < "$PATTERNS"
  if [[ "$pattern_no" -eq 0 ]]; then
    echo "[scan] 목록에 유효한 패턴이 하나도 없다: $PATTERNS" >&2
    exit 2
  fi
  echo "   패턴 $pattern_no 개 적용"
fi
echo

# ------------------------------------------------- 2. 비공개 문서 디렉터리
echo "2) 비공개 문서 디렉터리"
for dir in docs/private results/raw; do
  if [[ -e "$TREE/$dir" ]]; then
    echo "   [적발] $dir 가 트리에 남아 있다"
    findings=$((findings + 1))
  fi
done
echo "   확인: docs/private, results/raw"
echo

# ------------------------------------------------------- 3. 외부 수신 데이터
echo "3) 외부 수신 데이터"
for dir in data/external data/private data/customer; do
  if [[ -e "$TREE/$dir" ]]; then
    echo "   [적발] $dir 가 트리에 있다 — 외부 수신 데이터 경로다"
    findings=$((findings + 1))
  fi
done
# fixture 는 출처를 스스로 밝히게 되어 있다. 합성·공개가 아닌 것이 섞이면 여기서 걸린다.
if [[ -d "$TREE/data" ]]; then
  bad_origin="$(
    find "$TREE/data" -name '*.json' -type f -print0 \
      | xargs -0 -r python3 -c '
import json, sys
allowed = {"synthetic", "public"}
for path in sys.argv[1:]:
    try:
        data = json.loads(open(path, encoding="utf-8").read())
    except Exception as exc:
        print(f"{path}\tJSON 파싱 실패: {exc}")
        continue
    if not isinstance(data, dict) or "task_id" not in data:
        continue
    origin = (data.get("source") or {}).get("origin")
    if origin not in allowed:
        print(f"{path}\tsource.origin={origin!r} (허용: synthetic, public)")
' 2>/dev/null || true
  )"
  if [[ -n "$bad_origin" ]]; then
    echo "   [적발] 출처가 합성·공개가 아닌 fixture:"
    printf '%s\n' "$bad_origin" | _strip_tree_prefix | sed 's/^/      /'
    findings=$((findings + $(printf '%s\n' "$bad_origin" | wc -l | tr -d ' ')))
  fi
fi
echo "   확인: data/external, data/private, data/customer, fixture source.origin"
echo

# ------------------------------------------------------------- 4. 비밀값
echo "4) 비밀값"
if [[ -e "$TREE/.env" ]]; then
  echo "   [적발] .env 가 트리에 있다"
  findings=$((findings + 1))
fi
# JWT, OpenAI/Anthropic/GitHub/Google/AWS/Slack 토큰·키, PEM 개인키, Azure 실주소.
# .env.sample 의 <resource-name> 자리표시자와 이 스크립트의 정규식 리터럴 자체는 걸리지 않는다.
# 출력 시 원문 비밀값을 노출하지 않고 파일:줄 번호만 표시한다.
SECRET_REGEX='eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}|sk-ant-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16}|xox[baprs]-[0-9A-Za-z-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|https://[a-z0-9][a-z0-9-]*\.(openai|cognitiveservices)\.azure\.com'
secret_hits="$(_xargs_grep -InHE -- "$SECRET_REGEX")"
if [[ -n "$secret_hits" ]]; then
  secret_count="$(printf '%s\n' "$secret_hits" | wc -l | tr -d ' ')"
  echo "   [적발] 토큰/키/개인키/실제 엔드포인트로 보이는 문자열 — $secret_count 건:"
  printf '%s\n' "$secret_hits" \
    | _strip_tree_prefix \
    | awk -F: '{ print $1 ":" $2 ": [REDACTED_SECRET]" }' \
    | sed -n '1,20p' \
    | sed 's/^/      /'
  [[ "$secret_count" -gt 20 ]] && echo "      … 외 $((secret_count - 20))건"
  findings=$((findings + secret_count))
fi
echo "   확인: .env, JWT, OpenAI/Anthropic/GitHub/Google/AWS/Slack 키, 개인키, Azure 실주소"
echo

# ----------------------------------------------------- 5. 개인 경로 및 PII
echo "5) 개인 경로 및 PII"
PERSONAL_PATH_REGEX='/Users/[A-Za-z0-9._-]+|/home/[a-z][a-z0-9._-]+|C:\\Users\\[A-Za-z0-9._-]+'
path_hits="$(_xargs_grep -InHE -- "$PERSONAL_PATH_REGEX")"
if [[ -n "$path_hits" ]]; then
  path_count="$(printf '%s\n' "$path_hits" | wc -l | tr -d ' ')"
  echo "   [적발] 개인 홈 경로로 보이는 문자열 — $path_count 건:"
  printf '%s\n' "$path_hits" \
    | _strip_tree_prefix \
    | awk -F: '{ print $1 ":" $2 ": [REDACTED_PERSONAL_PATH]" }' \
    | sed -n '1,20p' \
    | sed 's/^/      /'
  [[ "$path_count" -gt 20 ]] && echo "      … 외 $((path_count - 20))건"
  findings=$((findings + path_count))
fi

# 이메일 후보를 찾은 뒤 합성·표준 자리표시자 도메인은 제외하고 비합성 이메일만 적발한다.
EMAIL_REGEX='[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'
email_candidates="$(_xargs_grep -InHE -- "$EMAIL_REGEX")"
email_hits=""
if [[ -n "$email_candidates" ]]; then
  email_hits="$(
    printf '%s\n' "$email_candidates" | python3 -c '
import re, sys

email_re = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
synthetic_exact = {
    "example.com",
    "example.org",
    "example.test",
    "example.net",
    "users.noreply.github.com",
    "noreply.github.com",
    "localhost",
}
synthetic_suffixes = (
    ".example.com",
    ".example.org",
    ".example.test",
    ".example.net",
    ".users.noreply.github.com",
    ".localhost",
)

for raw_line in sys.stdin:
    line = raw_line.rstrip("\r\n")
    parts = line.split(":", 2)
    if len(parts) < 3:
        continue
    fpath, lineno, content = parts
    non_synthetic = 0
    for m in email_re.finditer(content):
        dom = m.group(0).split("@", 1)[1].lower().rstrip(".")
        if dom in synthetic_exact or dom.endswith(synthetic_suffixes):
            continue
        non_synthetic += 1
    if non_synthetic:
        print(f"{fpath}:{lineno}: [REDACTED_EMAIL] ({non_synthetic} match)")
'
  )"
fi
if [[ -n "$email_hits" ]]; then
  email_count="$(printf '%s\n' "$email_hits" | wc -l | tr -d ' ')"
  echo "   [적발] 비합성 이메일 주소로 보이는 문자열 — $email_count 건:"
  printf '%s\n' "$email_hits" | _strip_tree_prefix | sed -n '1,20p' | sed 's/^/      /'
  [[ "$email_count" -gt 20 ]] && echo "      … 외 $((email_count - 20))건"
  findings=$((findings + email_count))
fi
echo "   확인: /Users/*, /home/*, Windows Users 경로, 비합성 이메일"
echo

# --------------------------------------------------------------- 결과
if (( findings > 0 )); then
  echo "[scan] 적발 $findings 건 — 릴리스하지 않는다."
  if (( ! GENERIC_ONLY )); then
    echo "[scan] 1번 출력에는 감추려던 문자열이 포함될 수 있다. 공개 위치에 붙여 넣지 않는다."
  fi
  exit 1
fi

if (( GENERIC_ONLY )); then
  echo "[scan] 일반 위생 검사(2~5번) 통과 — 걸린 것 없음."
  echo "[scan] [주의] --generic-only 실행은 비공개 고객·조직 금칙어 스캔(1번)을 생략했다."
  echo "[scan] [주의] 공개 릴리스 승인이 아니다. 실제 릴리스 전 전체 점검을 반드시 실행한다."
else
  echo "[scan] 걸린 것 없음."
  echo "[scan] 기계가 잡을 수 있는 것만 봤다. 사람 검토를 대체하지 않는다."
fi
exit 0
