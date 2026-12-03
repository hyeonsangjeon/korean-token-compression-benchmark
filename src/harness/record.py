"""실행 기록 스키마.

1 실행 = 1 레코드 = JSONL 한 줄. 모든 레코드에 model / tokenizer / run_ts 가
반드시 들어간다 (없으면 결과로 인정하지 않는다는 것이 repo 규칙).

버전 2 (2026-08-27): 실행 하네스 · 턴 수 · 과금 방식 세 필드를 추가했다.
셋 다 압축 효과 측정치를 뒤집을 수 있는 변수라 결과에 함께 남긴다.

버전 3 (2026-08-27): ``cost_breakdown`` 과 ``total_ms`` 를 추가했다. est_cost_usd 가
캐시 쓰기 할증을 반영하기 시작하면서 총액 하나만으로는 어느 갈래에서 나온 비용인지
검산할 수 없게 됐고, 전체 소요 시간은 압축과 재시도를 포함해야 지표가 성립한다.

버전 4 (2026-08-27): ``attempts`` · ``attempt_log`` · ``task_total_tokens`` 를 추가했다.
호출 한 번의 usage 만 남기면 재시도로 나간 청구분이 결과에서 사라진다. 설계 문서 §5 의
보고 단위는 호출이 아니라 **태스크**이고, 멀티턴 태스크가 생기면 그 차이가 커진다.

버전 5 (2026-08-29): ``reference_integrity`` 를 추가했다. 압축이 참조 대상(정의부)을
끊었는지 세는 축이며 **통과/실패와 섞지 않는다.** 끊긴 참조가 늘 오답이 되지는 않아서
통과율에 섞으면 신호가 사라지고, 압축률을 더 올렸을 때 터질 지점을 미리 보여주는
선행 지표라 따로 남아 있어야 한다 (설계 문서 §4).

버전 6: ``measurement_mode`` · ``prompt_protocol`` · ``protocol_system_delta_bytes`` 를
추가했다. 실측(`live_api`)과 배선 검증(`mock_wiring`)·오프라인 추정(`offline_tokenizer`)이
레코드 수준에서 절대 섞이지 않게 출처를 명시하고, 출력 측 간결 응답 프로토콜이 시스템
프롬프트(캐시 접두사)에 몇 바이트를 더했는지 기록한다.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

SCHEMA_VERSION = 6

# 실행 하네스: 태스크를 어떤 클라이언트 경로로 모델에 보냈는가.
# 값은 열거형이 아니다 — 새 하네스는 문자열을 추가하면 된다.
HARNESS_DIRECT_SDK = "none"      # OpenAI 호환 SDK/HTTP 직접 호출. 이 하네스의 기본 경로

# 과금 방식. 리포트가 이 값에 따라 다른 열을 낸다 (종량제는 비용, 예약 처리량은 처리량).
BILLING_PAYGO = "paygo"          # 종량제
BILLING_PTU = "ptu"              # 예약 처리량 단위
BILLING_MODES = (BILLING_PAYGO, BILLING_PTU)

# 측정 출처 구분. 실측 API 응답과 모의 배선 검증·오프라인 추정치를 레코드 단위로 갈라 둔다.
MEASUREMENT_LIVE_API = "live_api"
MEASUREMENT_MOCK_WIRING = "mock_wiring"
MEASUREMENT_OFFLINE_TOKENIZER = "offline_tokenizer"
MEASUREMENT_MODES = (
    MEASUREMENT_LIVE_API,
    MEASUREMENT_MOCK_WIRING,
    MEASUREMENT_OFFLINE_TOKENIZER,
)

# 명세상 필드명은 `pass` 이지만 파이썬 예약어라 dataclass에서는 `passed` 로 두고
# 직렬화할 때만 되돌린다. 리더 쪽도 이 매핑을 통해서만 읽는다.
_FIELD_ALIASES = {"passed": "pass"}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class CompressionInfo:
    """압축 전후 대조. 옵션 A/C에서는 compressor='passthrough'로 값이 동일하다."""

    compressor: str
    original_bytes: int
    compressed_bytes: int
    segments: int = 0
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def byte_saving_rate(self) -> float | None:
        if self.original_bytes <= 0:
            return None
        return 1.0 - (self.compressed_bytes / self.original_bytes)


@dataclass
class RunRecord:
    """§5.2 스키마 + 사후 복구용 부가 필드."""

    # --- 식별 -------------------------------------------------------------
    run_id: str
    run_ts: str
    task_id: str
    option: str          # A | B | C | D
    lang: str            # ko | en

    # --- 측정 대상 --------------------------------------------------------
    model: str
    tokenizer: str

    # --- 지표 -------------------------------------------------------------
    bytes_in: int
    billable_input_tokens: int | None
    billable_output_tokens: int | None
    cached_tokens: int | None
    cached_tokens_source: str          # reported | not_reported
    passed: bool | None                # 직렬화 시 "pass"
    latency_ms: float | None
    # 공개 단가 × 청구 토큰. 입력은 캐시 읽기(할인) · 캐시 쓰기(할증) · 나머지로
    # 갈라져 각기 다른 단가를 받는다 (pricing.py 참조).
    est_cost_usd: float | None

    # --- 부가 ------------------------------------------------------------
    schema_version: int = SCHEMA_VERSION

    # --- 실행 조건 (스키마 v2) ---------------------------------------------
    # 셋 다 "압축이 얼마나 이득인가"를 뒤집을 수 있는 변수다. 결과에 안 남기면
    # 서로 다른 조건의 수치가 한 표에서 비교된다.
    #
    # harness — 태스크를 모델에 보낸 클라이언트 경로. 일부 에이전트 클라이언트는
    #   도구 출력을 이미 크게 줄여서 보내기 때문에, 게이트웨이 계층 압축의 추가
    #   효과가 하네스 종류에 따라 달라진다. 1차 실측은 전부 "none"(직접 호출).
    harness: str = HARNESS_DIRECT_SDK
    # turn_count — 이 레코드가 담는 실행의 모델 호출 턴 수. 압축이 행동 궤적을
    #   바꾸면 턴 수와 태스크당 총 토큰이 늘 수 있다. 단발 호출 태스크는 1.
    turn_count: int = 1
    # billing_mode — 종량제인지 예약 처리량인지. 예약 처리량에서는 압축의 가치가
    #   비용 절감이 아니라 같은 용량 안의 처리량으로 나타나서, 통과 1건당 비용을
    #   종량제 단가로만 계산하면 어긋난다.
    billing_mode: str = BILLING_PAYGO

    # 캐시 쓰기. 압축이 접두사를 바꿔 캐시를 깨면 기본 입력가의 1.25~2배가 여기로 잡힌다.
    # 절감률만 보면 안 보이는 손실이라 별도 필드로 남긴다.
    cache_write_tokens: int | None = None
    # billable_input_tokens 가 프로바이더 원본 그대로인지, 캐시 분을 합산해 복원한 값인지.
    input_tokens_is_raw: bool = True
    task_family: str | None = None
    provider: str | None = None
    option_label: str | None = None
    local_token_estimate: int | None = None
    bytes_out: int | None = None
    # 프로바이더가 보고한 종료 사유. "length"는 출력 토큰 상한에 걸렸다는 뜻이고,
    # 그 상태의 낮은 통과율은 품질이 아니라 설정 문제다. 반드시 남긴다.
    finish_reason: str | None = None
    # 요청에 실제로 실린 생성 파라미터. 배포마다 받는 필드가 달라 옵션 간 값이 다를 수
    # 있고, 그 차이 자체가 결과 해석에 필요하다 (예: temperature 0 거부).
    generation: dict[str, Any] | None = None
    # 전체 소요 시간 (스키마 v3). latency_ms 는 성공한 호출의 HTTP 왕복만 재므로
    # 압축 시간도 재시도로 흘려보낸 시간도 안 들어간다. 설계 문서 §5 의 지표는
    # "compression, retry를 포함한 end-to-end latency" 이고 그게 이 값이다.
    total_ms: float | None = None
    # est_cost_usd 를 갈래별로 쪼갠 값 (스키마 v3). 총액만 남기면 캐시 쓰기 할증이
    # 얼마였는지 사후에 검산할 수 없다 — 단가를 나중에 고쳐도 이 값으로 되짚는다.
    cost_breakdown: dict[str, Any] | None = None
    # 이 레코드를 만드는 데 프로바이더를 몇 번 불렀는가 (스키마 v4). 재시도가 있었으면
    # 2 이상이다. 위의 billable_* 는 **성공한 마지막 시도 한 번**의 값이므로, 이 값이
    # 1보다 크면 그 둘만으로는 실제 청구액을 설명할 수 없다.
    attempts: int | None = None
    # 시도별 기록 (스키마 v4). 시도마다 결과·상태코드·왕복 시간·usage 원본이 남는다.
    # 실패한 시도의 usage 는 대개 None 인데, 그건 0이 아니라 **못 셌다**는 뜻이다.
    attempt_log: list[dict[str, Any]] | None = None
    # 태스크 하나가 실제로 청구시킨 토큰 합 (스키마 v4). 실패한 재시도까지 포함하며,
    # usage 를 안 준 호출은 합산하지 않고 그 횟수만 남긴다 (추정 금지 원칙).
    # 단발 호출이 한 번에 성공하면 billable_* 와 같은 값이다 — 그때도 기록한다.
    task_total_tokens: dict[str, Any] | None = None
    compression: dict[str, Any] | None = None
    # 참조 쌍(정의–사용) 축 (스키마 v5). **판정과 별개다.** 압축된 도구 출력에서
    # 정의부가 살아남았는지만 센다. 쌍을 선언하지 않은 fixture 는 None 이다 —
    # 0 으로 적으면 「끊김이 없었다」와 「애초에 재지 않았다」가 같은 모양이 된다.
    reference_integrity: dict[str, Any] | None = None
    # 측정 출처와 출력 측 프로토콜 (스키마 v6).
    # measurement_mode 는 live_api | mock_wiring | offline_tokenizer 중 하나다.
    measurement_mode: str = MEASUREMENT_LIVE_API
    prompt_protocol: str = "standard"
    protocol_system_delta_bytes: int = 0
    judge: dict[str, Any] | None = None
    raw_usage: Any = None              # 프로바이더 usage 원본 — 정규화 금지
    raw_ref: str | None = None         # results/raw/ 안의 응답 전문 파일명
    error: str | None = None

    def __post_init__(self) -> None:
        if self.measurement_mode not in MEASUREMENT_MODES:
            raise ValueError(
                f"알 수 없는 measurement_mode {self.measurement_mode!r}. "
                f"허용: {', '.join(MEASUREMENT_MODES)}"
            )

    @property
    def is_usable(self) -> bool:
        """집계에 넣을 수 있는 레코드인지.

        판정기 결과가 없거나 billable token이 없으면 결과로 치지 않는다.
        """
        return (
            self.error is None
            and self.passed is not None
            and self.billable_input_tokens is not None
            and self.billable_output_tokens is not None
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for src, dst in _FIELD_ALIASES.items():
            data[dst] = data.pop(src)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RunRecord":
        """JSONL 한 줄 → 레코드.

        스키마 v1 레코드에는 harness / turn_count / billing_mode 가 없어서 기본값
        (직접 호출 · 1턴 · 종량제)이 채워진다. **v1 실행이 전부 그 조건이었기 때문에**
        맞는 값이지, 일반적으로 안전한 가정이라서가 아니다. 다른 조건의 v1 기록을
        나중에 섞게 되면 여기서 조용히 틀린 값이 들어간다 — 그때는 파일 단위로
        조건을 지정해 읽어야 한다.

        v2 이하에는 cost_breakdown 이 없어 None 이 된다. 이건 기본값을 채우는 것과
        달라서 헷갈릴 여지가 없다 — **v2 레코드의 est_cost_usd 는 캐시 쓰기 할증을
        반영하기 전 값이다.** 새 값과 한 표에 섞지 않는다.

        v3 이하에는 attempts / task_total_tokens 가 없어 None 이 된다. 여기서도
        1이나 billable_* 로 메우지 않는다 — v3 실행이 실제로 몇 번 재시도했는지는
        기록에 남아 있지 않고, 채워 넣으면 모르는 값이 아는 값처럼 보인다.

        v5 이하에는 measurement_mode / prompt_protocol / protocol_system_delta_bytes 가
        없다. model 또는 provider 가 ``mock`` 이면 ``mock_wiring``, 나머지는
        ``live_api`` 로, 프로토콜은 ``standard`` 와 0 바이트로 채운다.
        """
        data = dict(data)
        for src, dst in _FIELD_ALIASES.items():
            if dst in data:
                data[src] = data.pop(dst)
        if not data.get("measurement_mode"):
            model_val = str(data.get("model") or "").strip().lower()
            provider_val = str(data.get("provider") or "").strip().lower()
            if model_val == "mock" or provider_val == "mock":
                data["measurement_mode"] = MEASUREMENT_MOCK_WIRING
            else:
                data["measurement_mode"] = MEASUREMENT_LIVE_API
        if not data.get("prompt_protocol"):
            data["prompt_protocol"] = "standard"
        if data.get("protocol_system_delta_bytes") is None:
            data["protocol_system_delta_bytes"] = 0
        known = {f for f in cls.__dataclass_fields__}  # 미래 필드 무시하고 읽기
        return cls(**{k: v for k, v in data.items() if k in known})


class JsonlWriter:
    """append-only JSONL. 실행 중 죽어도 그때까지 쓴 레코드는 남는다."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = None

    def __enter__(self) -> "JsonlWriter":
        self._fh = self.path.open("a", encoding="utf-8")
        return self

    def __exit__(self, *exc: object) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None

    def write(self, record: RunRecord) -> None:
        if self._fh is None:
            raise RuntimeError("JsonlWriter는 with 블록 안에서만 쓴다")
        self._fh.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")
        self._fh.flush()


def read_jsonl(path: str | Path) -> Iterator[RunRecord]:
    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield RunRecord.from_dict(json.loads(line))


def read_many(paths: Iterable[str | Path]) -> list[RunRecord]:
    return [record for path in paths for record in read_jsonl(path)]
