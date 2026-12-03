"""프로바이더 응답의 ``usage`` 필드에서 billable token을 뽑아낸다.

원칙 두 가지:

1. **추정하지 않는다.** 응답에 없는 수치는 None으로 남긴다. 로컬 토크나이저로
   빈칸을 메우면 "API가 청구한 토큰"이라는 지표의 의미가 사라진다.
2. **원본을 버리지 않는다.** 여기서 뽑아낸 정규화 값과 별개로, raw usage 객체는
   레코드에 통째로 보존된다. 프로바이더마다 필드명이 달라서 지금 버리면 복구 불가.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# 프로바이더별 입력/출력 토큰 필드명 변종. 앞에 있는 것을 우선 채택한다.
_INPUT_KEYS = ("prompt_tokens", "input_tokens")
_OUTPUT_KEYS = ("completion_tokens", "output_tokens")

# 캐시 히트(읽기) 토큰 경로. (컨테이너 키, 리프 키) 또는 (리프 키,) 형태.
_CACHED_PATHS: tuple[tuple[str, ...], ...] = (
    ("prompt_tokens_details", "cached_tokens"),
    ("input_tokens_details", "cached_tokens"),
    ("cache_read_input_tokens",),
    ("prompt_cache_hit_tokens",),
    ("cached_tokens",),
)

# 캐시 쓰기 토큰 경로. 압축이 접두사를 바꿔 캐시를 깨면 손실이 여기서 나타난다
# (캐시 쓰기는 기본 입력가의 1.25~2배로 청구된다). 절감률만 보면 안 보이는 비용이라
# 반드시 별도로 수집한다.
_CACHE_WRITE_PATHS: tuple[tuple[str, ...], ...] = (
    ("cache_creation_input_tokens",),
    ("cache_write_tokens",),
    ("prompt_tokens_details", "cache_write_tokens"),
    ("input_tokens_details", "cache_write_tokens"),
)

# 이 필드들이 있으면 input_tokens 는 "총 입력"이 아니라 마지막 캐시 브레이크포인트
# 이후의 잔여분이라는 뜻이다. 총량 = read + write + input_tokens.
_PARTIAL_INPUT_MARKERS = ("cache_read_input_tokens", "cache_creation_input_tokens")

REPORTED = "reported"
NOT_REPORTED = "not_reported"


@dataclass(frozen=True)
class UsageView:
    """usage에서 읽어낸 정규화 값. 없는 값은 None."""

    input_tokens: int | None
    output_tokens: int | None
    cached_tokens: int | None
    cached_source: str
    cache_write_tokens: int | None = None
    input_is_total: bool = True
    input_field: str | None = None
    output_field: str | None = None
    cached_field: str | None = None
    cache_write_field: str | None = None

    @property
    def is_complete(self) -> bool:
        """집계에 쓸 수 있는 레코드인지. 입출력 둘 다 있어야 한다."""
        return self.input_tokens is not None and self.output_tokens is not None


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _pick(usage: dict[str, Any], keys: tuple[str, ...]) -> tuple[int | None, str | None]:
    for key in keys:
        found = _as_int(usage.get(key))
        if found is not None:
            return found, key
    return None, None


def _pick_path(
    usage: dict[str, Any], paths: tuple[tuple[str, ...], ...]
) -> tuple[int | None, str | None]:
    for path in paths:
        node: Any = usage
        for part in path:
            if not isinstance(node, dict):
                node = None
                break
            node = node.get(part)
        found = _as_int(node)
        if found is not None:
            return found, ".".join(path)
    return None, None


def read_usage(raw_usage: Any) -> UsageView:
    """응답의 usage 객체를 UsageView로 변환한다.

    usage 자체가 없거나 매핑이 아니면 전 필드 None + cached_source=not_reported.
    """
    if not isinstance(raw_usage, dict):
        return UsageView(None, None, None, NOT_REPORTED)

    input_tokens, input_field = _pick(raw_usage, _INPUT_KEYS)
    output_tokens, output_field = _pick(raw_usage, _OUTPUT_KEYS)
    cached_tokens, cached_field = _pick_path(raw_usage, _CACHED_PATHS)
    cache_write_tokens, cache_write_field = _pick_path(raw_usage, _CACHE_WRITE_PATHS)

    # 캐시 필드를 아예 안 주는 프로바이더와 "이번엔 0 히트"를 구분한다.
    # 전자는 not_reported, 후자는 reported + 0. 추정치로 메우지 않는다.
    cached_source = REPORTED if cached_tokens is not None else NOT_REPORTED

    # 일부 프로바이더의 input_tokens 는 마지막 캐시 브레이크포인트 이후 잔여분만 센다.
    # 그대로 쓰면 캐시가 잘 맞을수록 입력 토큰이 작아 보여서 압축 효과와 구분되지 않는다.
    # 총량 = cache_read + cache_creation + input_tokens 로 되돌린다.
    input_is_total = True
    if (
        input_field == "input_tokens"
        and input_tokens is not None
        and any(marker in raw_usage for marker in _PARTIAL_INPUT_MARKERS)
    ):
        input_tokens = input_tokens + (cached_tokens or 0) + (cache_write_tokens or 0)
        input_is_total = False

    return UsageView(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
        cached_source=cached_source,
        cache_write_tokens=cache_write_tokens,
        input_is_total=input_is_total,
        input_field=input_field,
        output_field=output_field,
        cached_field=cached_field,
        cache_write_field=cache_write_field,
    )
