"""결정론적 판정기.

설계 문서 §6의 우선순위대로 위쪽을 먼저 쓴다. LLM judge는 여기 없다 —
필요해지면 judge 모델·프롬프트·버전을 결과에 남기는 별도 모듈로 추가하고,
judge 자체 비용은 벤치마크 비용 집계에서 분리한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .base import Judge, JudgeResult, Task
from .generated_tests import GeneratedTests
from .generated_tests import build as _build_generated_tests
from .locations import Locations
from .locations import build as _build_locations

__all__ = [
    "IncludesAll", "IncludesAny", "RegexAll", "AlwaysPass", "Locations", "GeneratedTests",
    "JudgeSpecError", "build_judge", "available",
]


class JudgeSpecError(ValueError):
    """판정기 타입은 아는데 스펙이 잘못됐다.

    타입을 모르는 것(``build_judge`` 가 None 을 내는 경우)과 구분한다. 전자는
    「이 fixture 는 판정기가 없다」이고 이쪽은 **저장소의 오류**다. 같은 자리에서
    조용히 건너뛰면 fixture 하나가 표에서 사라진 채로 실행이 끝난다.
    """


@dataclass
class IncludesAll:
    """정답 키(파일:라인, 결함 ID 등)가 전부 응답에 있는지."""

    keys: tuple[str, ...]
    case_sensitive: bool = False
    name: str = "includes_all"

    def judge(self, response_text: str, task: Task) -> JudgeResult:
        haystack = response_text if self.case_sensitive else response_text.lower()
        missing = [
            k for k in self.keys
            if (k if self.case_sensitive else k.lower()) not in haystack
        ]
        return JudgeResult(
            passed=not missing,
            detail={"missing": missing, "required": list(self.keys)},
        )


@dataclass
class IncludesAny:
    keys: tuple[str, ...]
    case_sensitive: bool = False
    name: str = "includes_any"

    def judge(self, response_text: str, task: Task) -> JudgeResult:
        haystack = response_text if self.case_sensitive else response_text.lower()
        hits = [
            k for k in self.keys
            if (k if self.case_sensitive else k.lower()) in haystack
        ]
        return JudgeResult(passed=bool(hits), detail={"hits": hits, "candidates": list(self.keys)})


@dataclass
class RegexAll:
    patterns: tuple[str, ...]
    name: str = "regex_all"

    def judge(self, response_text: str, task: Task) -> JudgeResult:
        unmatched = [p for p in self.patterns if not re.search(p, response_text, re.MULTILINE)]
        return JudgeResult(
            passed=not unmatched,
            detail={"unmatched": unmatched, "required": list(self.patterns)},
        )


@dataclass
class AlwaysPass:
    """배선 검증 전용. 실제 벤치마크 태스크에는 쓰지 않는다.

    이 판정기를 쓴 레코드는 judge.name이 'always_pass'로 남으므로 리포트에서
    걸러낼 수 있다.
    """

    name: str = "always_pass"

    def judge(self, response_text: str, task: Task) -> JudgeResult:
        return JudgeResult(passed=bool(response_text.strip()), detail={"smoke": True})


_BUILDERS = {
    "includes_all": lambda s: IncludesAll(
        keys=tuple(s["keys"]), case_sensitive=bool(s.get("case_sensitive", False))
    ),
    "includes_any": lambda s: IncludesAny(
        keys=tuple(s["keys"]), case_sensitive=bool(s.get("case_sensitive", False))
    ),
    "regex_all": lambda s: RegexAll(patterns=tuple(s["patterns"])),
    # 위치 판정 v2 — 표기 유연화 + 줄 허용 오차 + 코드 앵커. 설계 근거는
    # locations.py 머리글, 도입 사유는 METHODOLOGY §9.3-10/12.
    "locations": _build_locations,
    # 실행 기반 — 생성된 테스트를 격리해서 **실제로 돌린다.** 올바른 구현에서 전부
    # 통과하고 심어 둔 결함 구현을 전부 잡아야 통과다. 근거는 generated_tests.py 머리글.
    "run_generated_tests": _build_generated_tests,
    "always_pass": lambda s: AlwaysPass(),
}


def build_judge(spec: dict[str, Any] | None) -> Judge | None:
    """fixture의 judge 스펙을 판정기로. 스펙이 없거나 타입을 모르면 None.

    타입은 아는데 스펙이 잘못됐으면 ``JudgeSpecError`` 를 낸다 — 그 fixture 는
    조용히 빠지면 안 되기 때문이다.
    """
    if not spec:
        return None
    kind = spec.get("type", "")
    builder = _BUILDERS.get(kind)
    if builder is None:
        return None
    try:
        return builder(spec)
    except JudgeSpecError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise JudgeSpecError(f"{kind} 스펙이 잘못됐다: {exc}") from exc


def available() -> list[str]:
    return sorted(_BUILDERS)
