"""로컬 토크나이저 — **진단용 전용**.

billable token은 API usage에서만 온다. 여기서 나오는 수치는 절대 결과 지표로
승격하지 않으며, 레코드에서도 ``local_token_estimate``라는 별도 이름으로만 남는다.

용도: 한국어에서 byte·로컬 추정·실제 청구 토큰이 얼마나 어긋나는지 진단.
"""

from __future__ import annotations

from typing import Callable

_CACHE: dict[str, Callable[[str], int] | None] = {}


def _build(spec: str) -> Callable[[str], int] | None:
    """``tiktoken:<enc>`` / ``hf:<repo>`` / ``none`` 을 카운터 함수로."""
    if not spec or spec == "none":
        return None

    kind, _, ref = spec.partition(":")

    if kind == "tiktoken":
        try:
            import tiktoken
        except ImportError:
            return None
        try:
            enc = tiktoken.get_encoding(ref or "cl100k_base")
        except Exception:
            return None
        return lambda text: len(enc.encode(text))

    if kind == "hf":
        try:
            from transformers import AutoTokenizer
        except ImportError:
            return None
        try:
            tok = AutoTokenizer.from_pretrained(ref)
        except Exception:
            return None
        return lambda text: len(tok.encode(text))

    return None


def get_counter(spec: str) -> Callable[[str], int] | None:
    """카운터를 만들 수 없으면 None. 실패를 조용히 0으로 바꾸지 않는다."""
    if spec not in _CACHE:
        _CACHE[spec] = _build(spec)
    return _CACHE[spec]


def count_local(spec: str, text: str) -> int | None:
    counter = get_counter(spec)
    return None if counter is None else counter(text)


def byte_length(text: str) -> int:
    """UTF-8 바이트 수. 한국어는 음절당 3바이트라 토큰과 크게 어긋난다 — 대조용."""
    return len(text.encode("utf-8"))
