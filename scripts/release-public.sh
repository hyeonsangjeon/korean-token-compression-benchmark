#!/usr/bin/env bash
# 공개 저장소 릴리스.
#
# 작업 저장소(private)와 공개 저장소는 별개다. 같은 저장소를 나중에 공개로 돌리는
# "토글" 모델이 아니다 — 작업 저장소에는 비공개 흔적이 계속 쌓이므로 그 전환은
# 성립하지 않는다. 대신 **private → public 단방향 릴리스**를 한다.
#
#   작업 저장소에서 태그  →  공개 전 자동 점검  →  공개 저장소에 squash 1커밋
#
# 히스토리는 넘기지 않는다. 공개 저장소의 커밋 하나가 릴리스 하나다. 공개 저장소에
# 직접 커밋하지 않는다 — 이슈·PR 은 받되 작업 저장소에 반영한 뒤 다음 릴리스로 나간다.
#
# 사용:
#   scripts/release-public.sh v0.1.0              # 점검만 (기본값, 아무것도 내보내지 않는다)
#   scripts/release-public.sh v0.1.0 --push       # 실제 릴리스
#
# 환경변수:
#   BENCH_PUBLIC_REMOTE            공개 저장소 (기본값 아래 PUBLIC_REMOTE_DEFAULT)
#   BENCH_RELEASE_SCAN_PATTERNS    금칙어 목록 경로 (pre-release-scan.sh 참조)
#
# 기본이 점검만인 이유: 공개는 되돌릴 수 없다. 지운 뒤에도 캐시와 색인에 남는다.
# 내보내는 동작은 --push 를 명시적으로 적었을 때만 한다.
set -euo pipefail

PUBLIC_REMOTE_DEFAULT="https://github.com/hyeonsangjeon/korean-token-compression-benchmark.git"
PUBLIC_REMOTE="${BENCH_PUBLIC_REMOTE:-$PUBLIC_REMOTE_DEFAULT}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# 공개 대상. **allowlist 다** — 새로 만든 파일은 여기 적기 전까지 나가지 않는다.
# denylist 로 두면 새 파일이 기본적으로 공개되어, 빠뜨린 것이 곧 유출이 된다.
RELEASE_PATHS=(
  README.md
  README.ko.md
  LICENSE
  CONTRIBUTING.md
  SECURITY.md
  Makefile
  pyproject.toml
  .python-version
  config.yaml
  .env.sample
  .gitignore
  requirements.txt
  docs/MEASUREMENT.md
  docs/RESEARCH.md
  docs/PAPER.md
  docs/PAPER.agent.md
  docs/assets/paper
  src
  tests
  data/public
  tools/offline_eval.py
  tools/headline-pareto.py
  tools/paper-figures.py
  tools/check-paper-figures.py
  tools/check-paper-anchors.py
  tools/audit_oss.py
  scripts/run-benchmark.sh
  scripts/pre-release-scan.sh
  scripts/release-public.sh
)
# 공개 판정 기준:
#   `tests/` 와 재현 가능한 공개 검증·시각화 도구 6종(`tools/offline_eval.py`,
#   `tools/headline-pareto.py`, `tools/paper-figures.py`,
#   `tools/check-paper-figures.py`, `tools/check-paper-anchors.py`,
#   `tools/audit_oss.py`)은 클론한 공개 스냅샷에서 `make eval`, `make test`,
#   `make charts`, `make audit` 를 바로 실행할 수 있도록 위 allowlist 에 포함한다.
#
# 계속 공개하지 않는 것과 이유:
#   CLAUDE.md                작업 세션용 내부 지침
#   docs/BOARD.md            내부 운영 규칙
#   docs/METHODOLOGY.md      내부 상세 설계 원본 (공개판은 docs/MEASUREMENT.md)
#   docs/BRIEFING*.md        특정 수신처 대상 공유 문서
#   docs/TOOL-GUIDE*.md      내부 환경 실행 안내 및 실패 사례 기록
#   docs/private/            비공개 배경 문서 (gitignore)
#   docs/internal/           비공개 내부 문서 및 대조 분석 (gitignore 가 아니라
#                            이 allowlist 에 없다는 것이 유일한 차단이므로 주의)
#   docs/external-research/  외부 참고 자료 사본
#   dist/                    내부 배포용 빌드 산출물
#   results/                 실측 원본 JSONL 및 회차별 작업 기록
#   tools/ (위 6종 외)       재채점·문서 빌드·일회성 실험용 개발 스크립트
#
# 공개 문서에서 위 비공개 경로를 직접 링크하지 않는다 — 공개 스냅샷에 없는 경로는
# 404 가 된다. 필요할 때는 "작업 저장소 기록"으로 표기한다.
#
# 릴리스는 **그대로 찍어 내는 스냅샷**이고 중간에 문구를 바꾸는 단계가 없다.
# 그래서 위 목록에 있는 파일은 작업 저장소에서부터 공개해도 되는 상태여야 한다.
# "나갈 때 지우면 된다"는 전제를 두지 않는다.

TAG="${1:-}"
MODE="${2:-}"
if [[ -z "$TAG" ]]; then
  echo "사용: $0 <태그> [--push]" >&2
  exit 2
fi
if [[ -n "$MODE" && "$MODE" != "--push" ]]; then
  echo "[release] 알 수 없는 인자: $MODE (쓸 수 있는 것: --push)" >&2
  exit 2
fi
PUSH=0
[[ "$MODE" == "--push" ]] && PUSH=1

# ------------------------------------------------------------- 1. 전제 확인
echo "[release] 1) 작업 저장소 상태"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "[release] 작업 트리가 깨끗하지 않다. 커밋하거나 되돌린 뒤 다시 실행한다." >&2
  git status --short >&2
  exit 2
fi
if git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
  echo "[release] 태그 $TAG 가 이미 있다. 릴리스는 태그 하나에 한 번이다." >&2
  exit 2
fi
HEAD_SHA="$(git rev-parse --short HEAD)"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
echo "   $BRANCH @ $HEAD_SHA"
echo

# --------------------------------------------------------- 2. 릴리스 트리 구성
echo "[release] 2) 릴리스 트리 구성 (allowlist ${#RELEASE_PATHS[@]}개 항목)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

missing=()
for path in "${RELEASE_PATHS[@]}"; do
  if [[ ! -e "$path" ]]; then
    missing+=("$path")
    continue
  fi
  mkdir -p "$STAGE/$(dirname "$path")"
  cp -R "$path" "$STAGE/$(dirname "$path")/"
done
# __pycache__ 는 소스가 아니다. 트리에 남으면 점검 대상만 늘린다.
find "$STAGE" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
find "$STAGE" -name '*.pyc' -delete 2>/dev/null || true

if (( ${#missing[@]} )); then
  echo "   [주의] allowlist 에 있는데 없는 경로: ${missing[*]}"
fi
echo "   → $STAGE"
# 여기서도 `head` 를 쓰지 않는다 — 파일이 40개를 넘으면 SIGPIPE 로 릴리스가
# 점검에 닿기도 전에 끝난다 (pre-release-scan.sh 머리글 참조).
find "$STAGE" -type f | sed "s|^$STAGE/|   + |" | sort | sed -n '1,40p'
total="$(find "$STAGE" -type f | wc -l | tr -d ' ')"
(( total > 40 )) && echo "   … 외 $((total - 40))개 파일"
echo

# ------------------------------------------------------------- 3. 공개 전 점검
echo "[release] 3) 공개 전 자동 점검"
if ! "$REPO_ROOT/scripts/pre-release-scan.sh" "$STAGE"; then
  echo >&2
  echo "[release] 점검에서 걸렸다. 릴리스를 중단한다." >&2
  echo "[release] 작업 저장소에서 고친 뒤 다시 실행한다 — 릴리스 트리를 직접 손보지 않는다." >&2
  exit 1
fi
echo

# ------------------------------------------------------------------ 4. 반영
if (( ! PUSH )); then
  cat <<EOF
[release] 점검만 하고 끝낸다 (기본 동작). 아무것도 내보내지 않았다.

  실제로 릴리스하려면:
    $0 $TAG --push

  그때 하는 일:
    - 작업 저장소에 태그 $TAG 를 만들고 origin 에 올린다
    - 공개 저장소($PUBLIC_REMOTE)에 위 트리를 **커밋 1개**로 올린다
    - 히스토리는 넘기지 않는다

  공개는 되돌릴 수 없다. 지운 뒤에도 캐시와 색인에 남는다.
EOF
  exit 0
fi

echo "[release] 4) 태그"
git tag -a "$TAG" -m "release $TAG"
git push origin "$TAG"
echo "   $TAG → origin"
echo

echo "[release] 5) 공개 저장소 반영 (squash 1커밋)"
PUBLIC_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE" "$PUBLIC_DIR"' EXIT

# 공개 저장소를 얕게 받아서 **작업 트리 내용만** 릴리스 트리로 갈아 끼운다.
# 히스토리를 넘기지 않으므로 private 쪽 커밋 메시지도 함께 가지 않는다.
git clone --depth 1 "$PUBLIC_REMOTE" "$PUBLIC_DIR" 2>/dev/null \
  || git init -q "$PUBLIC_DIR"
(
  cd "$PUBLIC_DIR"
  git rm -rq --ignore-unmatch . 2>/dev/null || true
  # .git 을 제외한 잔여 파일 정리 (추적되지 않던 것 포함)
  find . -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
  cp -R "$STAGE"/. .
  git add -A
  if git diff --cached --quiet; then
    echo "   바뀐 것이 없다. 커밋하지 않는다."
    exit 0
  fi
  git commit -q -m "release $TAG

작업 저장소 $BRANCH @ $HEAD_SHA 의 스냅샷이다.
공개 저장소는 릴리스 단위 스냅샷만 담는다 — 히스토리는 작업 저장소에 있다.
이 저장소에 직접 커밋하지 않는다. 이슈와 PR 은 받되 작업 저장소에 반영한 뒤
다음 릴리스로 나간다."
  git branch -M main
  git push -u origin main
  echo "   $PUBLIC_REMOTE ← 커밋 1개"
)
echo
echo "[release] $TAG 완료."
