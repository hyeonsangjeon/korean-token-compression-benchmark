"""무압축 통과. 옵션 A(baseline)와 C(모델만 교체)가 쓴다.

A와 B가 정확히 같은 코드 경로를 타되 압축기만 다르도록 하기 위해 존재한다.
"압축 없음"도 명시적인 압축기로 두면 경로 차이로 인한 오염이 없다.
"""

from __future__ import annotations

from .base import CompressionResult, register


class PassthroughCompressor:
    name = "passthrough"

    def compress(self, text: str, kind: str = "text") -> CompressionResult:
        return CompressionResult(text=text, detail={"kind": kind, "noop": True})


@register("passthrough")
def _factory() -> PassthroughCompressor:
    return PassthroughCompressor()
