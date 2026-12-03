"""단가 테이블 기반 비용 환산.

단가는 config에만 있다. 미설정이면 None을 돌려주고 0으로 채우지 않는다
(0으로 채우면 "무료"와 "모름"이 리포트에서 구분되지 않는다).

여기서 나오는 값은 토큰량 비교를 위한 환산치이지 과금 정책 산출물이 아니다.

입력 토큰은 **세 갈래로 나뉘어** 각기 다른 단가를 받는다.

    총 입력 = 캐시 읽기 + 캐시 쓰기 + 나머지

- **캐시 읽기**(`cached_tokens`) — 할인 단가. 보통 기본 입력가의 10분의 1 수준
- **캐시 쓰기**(`cache_write_tokens`) — **할증** 단가. 조사한 프로바이더에서
  기본 입력가의 1.25~2배다. 압축이 프롬프트 접두사를 바꾸면 캐시가 깨지고 그 다음
  호출의 입력이 통째로 여기로 들어온다. 이 항을 빼고 계산하면 압축의 숨은 손실이
  비용 수치에서 사라지고, 냉 호출(캐시가 없는 첫 호출) 비용도 과소 계상된다
- **나머지** — 기본 입력가

단가가 `None`인 갈래는 그 항을 분리하지 않고 **기본 입력가로 청구된 것으로 본다.**
config.yaml 이 `cache_write_per_1m: null` 을 "할증 메터가 존재하지 않음 = 할증
없음(기본 입력가)"이라는 뜻으로 쓰고 있어서다 (추정 금지 규칙에 따라 확인된 경우에만
값을 적는다). 단가를 모르는 것과 할증이 없는 것을 여기서 구분하지 않는다는 뜻이므로,
새 프로바이더를 넣을 때는 config 쪽에 어느 쪽인지 반드시 주석으로 남긴다.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import Pricing


@dataclass(frozen=True)
class CostBreakdown:
    """비용을 갈래별로 쪼갠 값. 총액만 보면 캐시 쓰기 할증이 안 보인다."""

    total_usd: float
    input_usd: float
    cached_input_usd: float
    cache_write_usd: float
    output_usd: float
    # 실제로 각 단가를 적용받은 토큰 수. 클램프 후의 값이라 합이 총 입력과 같다.
    input_tokens_at_base: int
    cached_tokens_billed: int
    cache_write_tokens_billed: int


def cost_breakdown(
    pricing: Pricing,
    input_tokens: int | None,
    output_tokens: int | None,
    cached_tokens: int | None = None,
    cache_write_tokens: int | None = None,
) -> CostBreakdown | None:
    """갈래별 비용. 계산에 필요한 값이 하나라도 없으면 None.

    ``input_tokens`` 는 **총 입력**이어야 한다. 일부 프로바이더가 캐시 브레이크포인트
    이후 잔여분만 돌려주는데, 그 복원은 usage.py 가 이미 끝낸 뒤 여기로 들어온다.
    """
    if not pricing.is_configured:
        return None
    if input_tokens is None or output_tokens is None:
        return None
    if pricing.input_per_1m is None or pricing.output_per_1m is None:
        return None

    remaining = max(0, input_tokens)

    # 캐시 읽기. 별도 단가가 설정된 경우에만 분리한다. 캐시가 not_reported면
    # cached_tokens는 None이고 이 분기를 타지 않는다.
    cached_billed = 0
    cached_usd = 0.0
    if cached_tokens is not None and pricing.cached_input_per_1m is not None:
        cached_billed = max(0, min(cached_tokens, remaining))
        remaining -= cached_billed
        cached_usd = cached_billed * pricing.cached_input_per_1m / 1_000_000

    # 캐시 쓰기. 할증 단가가 설정된 경우에만 분리한다. 분리하지 않으면 아래
    # 기본 입력가 항에 그대로 남는다 (= 할증 없음).
    write_billed = 0
    write_usd = 0.0
    if cache_write_tokens is not None and pricing.cache_write_per_1m is not None:
        write_billed = max(0, min(cache_write_tokens, remaining))
        remaining -= write_billed
        write_usd = write_billed * pricing.cache_write_per_1m / 1_000_000

    input_usd = remaining * pricing.input_per_1m / 1_000_000
    output_usd = max(0, output_tokens) * pricing.output_per_1m / 1_000_000

    return CostBreakdown(
        total_usd=round(input_usd + cached_usd + write_usd + output_usd, 8),
        input_usd=round(input_usd, 8),
        cached_input_usd=round(cached_usd, 8),
        cache_write_usd=round(write_usd, 8),
        output_usd=round(output_usd, 8),
        input_tokens_at_base=remaining,
        cached_tokens_billed=cached_billed,
        cache_write_tokens_billed=write_billed,
    )


def estimate_cost_usd(
    pricing: Pricing,
    input_tokens: int | None,
    output_tokens: int | None,
    cached_tokens: int | None = None,
    cache_write_tokens: int | None = None,
) -> float | None:
    """billable token × 단가. 계산에 필요한 값이 하나라도 없으면 None."""
    breakdown = cost_breakdown(
        pricing, input_tokens, output_tokens, cached_tokens, cache_write_tokens
    )
    return None if breakdown is None else breakdown.total_usd
