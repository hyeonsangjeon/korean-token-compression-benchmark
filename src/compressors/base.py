"""압축기 인터페이스와 레지스트리.

옵션 B의 제약(설계 문서 §4.1):

- **CPU 기반.** 압축을 위해 모델을 호출하면 절감액을 그 호출이 먹는다.
- **결정론적.** 같은 입력 → 같은 출력. 재현 불가능한 결과는 결과가 아니다.
- **tool 출력 구간에만 적용.** 시스템 프롬프트를 건드리면 prompt cache 접두사가
  깨져서 압축 이득이 캐시 손실로 상쇄될 수 있다.

압축기는 이 세 조건을 지키는 한 무엇이든 등록할 수 있다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol


@dataclass
class CompressionResult:
    text: str
    detail: dict[str, Any] = field(default_factory=dict)


class Compressor(Protocol):
    """kind: json | log | html | code | text — 입력 형태별 선별 처리를 위한 힌트."""

    name: str

    def compress(self, text: str, kind: str = "text") -> CompressionResult: ...


_REGISTRY: dict[str, Callable[[], Compressor]] = {}


def register(name: str) -> Callable[[Callable[[], Compressor]], Callable[[], Compressor]]:
    def decorator(factory: Callable[[], Compressor]) -> Callable[[], Compressor]:
        _REGISTRY[name] = factory
        return factory

    return decorator


def get_compressor(name: str) -> Compressor:
    try:
        return _REGISTRY[name]()
    except KeyError:
        known = ", ".join(sorted(_REGISTRY)) or "(없음)"
        raise KeyError(f"압축기 {name!r} 미등록. 사용 가능: {known}") from None


def available() -> list[str]:
    return sorted(_REGISTRY)
