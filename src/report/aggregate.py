"""results/*.jsonl → 마크다운 리포트.

    python -m src.report.aggregate results/<run>.jsonl -o results/<run>.md

보고 규칙 (설계 문서 §2.2, §3, §7):

- 절감률 분모는 **같은 태스크를 같은 조건에서 돌린 A(baseline)** 레코드다. "같은 조건"은
  task_id · lang · model · harness · billing_mode 가 전부 같다는 뜻이다. 옵션 간 평균을
  나눠서 구하지 않는다 (태스크 구성이나 모델이 다르면 왜곡된다).
- ko/en 합산 평균만 내는 표는 만들지 않는다. 보고 단위는 항상 (option, lang) 이상이다.
- 실행 조건(model / harness / billing_mode)이 한 값뿐이면 머리말 표에 적고, 두 값 이상이면
  **열로 쪼갠다.** 서로 다른 조건의 수치를 한 칸에서 평균하지 않는다.
- billable token 절감률과 byte 절감률을 **나란히** 낸다. 둘의 괴리가 핵심 메시지다.
- **통과 1건당 비용**(cost per passed task)이 1차 지표다. 분자는 그 셀에서 쓴 비용
  **전부**(실패한 시도 포함), 분모는 통과 건수다. 실패에도 돈이 나가기 때문에 절감률과
  통과율을 따로 보는 것으로는 옵션 간 우열을 말할 수 없다.
- cache 미보고는 0이 아니라 `n/a`로 찍는다.
- **태스크당 총 토큰**은 재시도와 턴을 합산한 값이다. 호출 한 번의 `in tok`/`out tok`과
  나란히 낸다 — 둘이 갈라지면 그 폭이 실패한 시도에 나간 청구분이다. usage 를 못 받은
  호출은 0으로 세지 않고 합산에서 빼며, 몇 건을 못 셌는지 Notes에 적는다.
- `always_pass` 판정기 레코드는 **통과율 집계에서 뺀다.** 토큰·byte 집계에는 남는다.
  토큰 계측 전용 fixture(단어당 토큰 수 측정)와 배선 검증용 smoke가 여기 해당한다.
"""

from __future__ import annotations

import argparse
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from ..harness.record import BILLING_PTU, RunRecord, read_many
from ..harness.usage import NOT_REPORTED

BASELINE_OPTION = "A"

# 이 판정기를 쓴 레코드는 품질 수치가 아니다 — 통과율 분모에서 뺀다.
NON_QUALITY_JUDGES = {"always_pass"}

# 집계 셀을 가르는 축. option 과 lang 은 항상 열로 낸다 (보고 단위).
# 나머지 셋은 실행 조건이고, 값이 하나뿐이면 머리말로 접고 여러 개면 열로 편다.
FIXED_DIMENSIONS = ("option", "lang")
CONDITION_DIMENSIONS = ("model", "harness", "billing_mode")
CELL_DIMENSIONS = FIXED_DIMENSIONS + CONDITION_DIMENSIONS

# 실행 조건 열 머리말. 코드 이름 그대로 내보내지 않는다.
DIMENSION_LABELS = {
    "option": "option",
    "lang": "lang",
    "model": "model",
    "harness": "실행 하네스",
    "billing_mode": "과금 방식",
}


def cell_key(record: RunRecord) -> tuple[str, ...]:
    return tuple(str(getattr(record, dim)) for dim in CELL_DIMENSIONS)


def baseline_key(record: RunRecord) -> tuple[str, ...]:
    """절감률의 분모를 찾는 열쇠 — 옵션만 빼고 조건이 전부 같은 실행."""
    return (record.task_id, record.lang, record.model,
            record.harness, record.billing_mode)


@dataclass
class Cell:
    """집계 셀 하나. 축은 CELL_DIMENSIONS."""

    option: str
    lang: str
    model: str
    harness: str
    billing_mode: str
    n: int = 0
    quality_n: int = 0          # 통과율 분모. always_pass 레코드는 빠진다
    passes: int = 0
    tokenizers: set[str] = field(default_factory=set)
    turn_counts: list[int] = field(default_factory=list)
    input_tokens: list[int] = field(default_factory=list)
    output_tokens: list[int] = field(default_factory=list)
    # 태스크당 총 토큰 — 재시도와 멀티턴을 합산한 값. 위의 input/output 은 성공한
    # 호출 한 번이므로, 재시도가 있으면 둘이 갈라진다. 갈라지는 그 폭이 관측 대상이다.
    task_total_tokens: list[int] = field(default_factory=list)
    task_calls: list[int] = field(default_factory=list)
    unmetered_calls: int = 0     # usage 를 못 본 호출 수. 추정으로 메우지 않는다
    retried: int = 0             # 시도가 2회 이상이었던 레코드 수
    bytes_in: list[int] = field(default_factory=list)
    costs: list[float] = field(default_factory=list)
    # 통과 1건당 비용의 분자. 품질 집계에 들어간 레코드의 비용만 모은다 —
    # always_pass 레코드(토큰 계측 전용)의 비용을 분자에 넣으면 지표가 오염된다.
    quality_costs: list[float] = field(default_factory=list)
    latencies: list[float] = field(default_factory=list)
    total_ms: list[float] = field(default_factory=list)
    cached_reported: int = 0
    cached_tokens: list[int] = field(default_factory=list)
    cache_write_tokens: list[int] = field(default_factory=list)
    cache_write_usd: list[float] = field(default_factory=list)
    token_savings: list[float] = field(default_factory=list)
    byte_savings: list[float] = field(default_factory=list)
    paired: int = 0

    @property
    def pass_rate(self) -> float | None:
        return None if self.quality_n == 0 else self.passes / self.quality_n

    @property
    def cost_per_passed(self) -> float | None:
        """그 셀에서 쓴 비용 전부 ÷ 통과 건수.

        비용을 모르는 레코드가 하나라도 섞이면 None이다. 아는 것만 더해서 내면
        분자가 과소 집계된 값이 1차 지표 자리에 앉는다.
        """
        if self.quality_n == 0 or self.passes == 0:
            return None
        if len(self.quality_costs) != self.quality_n:
            return None
        return sum(self.quality_costs) / self.passes

    @property
    def cache_status(self) -> str:
        if self.n == 0:
            return NOT_REPORTED
        if self.cached_reported == 0:
            return NOT_REPORTED
        if self.cached_reported < self.n:
            return "partial"
        return "reported"


@dataclass
class Aggregate:
    cells: dict[tuple[str, ...], Cell]
    total_records: int
    usable_records: int
    dropped: list[tuple[str, str]]
    run_ids: set[str]
    non_quality_records: int      # always_pass 판정기 — 통과율에서 제외된 레코드 수
    # A(baseline)가 실제로 돌아간 조건들. 절감률을 못 낸 셀이 "데이터가 빈 것"인지
    # "모델이 달라 정의 자체가 안 되는 것"인지 가르는 데 쓴다.
    baseline_conditions: set[tuple[str, ...]] = field(default_factory=set)

    def values(self, dimension: str) -> list[str]:
        return sorted({getattr(c, dimension) for c in self.cells.values()})

    @property
    def varying_conditions(self) -> list[str]:
        """값이 둘 이상인 실행 조건 축 — 이건 열로 펴야 한다."""
        return [d for d in CONDITION_DIMENSIONS if len(self.values(d)) > 1]


def _mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def aggregate(records: Iterable[RunRecord]) -> Aggregate:
    records = list(records)
    usable = [r for r in records if r.is_usable]
    dropped = [
        (f"{r.option}/{r.lang}/{r.task_id}", r.error or "판정 결과 없음")
        for r in records
        if not r.is_usable
    ]

    # 절감률의 분모. 같은 태스크를 같은 조건(언어·모델·하네스·과금 방식)에서 돌린
    # A 레코드만 짝으로 인정한다. 반복이 여러 번이면 A쪽 평균을 분모로 쓴다.
    baseline_tokens: dict[tuple[str, ...], list[int]] = defaultdict(list)
    baseline_bytes: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for r in usable:
        if r.option == BASELINE_OPTION:
            baseline_tokens[baseline_key(r)].append(r.billable_input_tokens or 0)
            baseline_bytes[baseline_key(r)].append(r.bytes_in)

    cells: dict[tuple[str, ...], Cell] = {}
    for r in usable:
        key = cell_key(r)
        cell = cells.setdefault(key, Cell(*key))
        cell.n += 1
        quality = (r.judge or {}).get("name") not in NON_QUALITY_JUDGES
        if quality:
            cell.quality_n += 1
            cell.passes += int(bool(r.passed))
            if r.est_cost_usd is not None:
                cell.quality_costs.append(r.est_cost_usd)
        cell.tokenizers.add(r.tokenizer)
        cell.turn_counts.append(r.turn_count)
        cell.input_tokens.append(r.billable_input_tokens or 0)
        cell.output_tokens.append(r.billable_output_tokens or 0)
        # 태스크당 총 토큰은 스키마 v4부터다. 없는 레코드는 재시도 여부 자체를 모르므로
        # 성공 호출의 usage 로 대신 채우지 않는다 — 모르는 값이 아는 값처럼 보인다.
        if r.task_total_tokens:
            tt = r.task_total_tokens
            cell.task_total_tokens.append((tt.get("input") or 0) + (tt.get("output") or 0))
            cell.task_calls.append(tt.get("calls") or 1)
            cell.unmetered_calls += tt.get("unmetered_calls") or 0
        if (r.attempts or 1) > 1:
            cell.retried += 1
        cell.bytes_in.append(r.bytes_in)
        if r.est_cost_usd is not None:
            cell.costs.append(r.est_cost_usd)
        if r.latency_ms is not None:
            cell.latencies.append(r.latency_ms)
        # total_ms 는 스키마 v3부터다. 없는 레코드는 호출 왕복만 아는 것이므로
        # 그 값으로 대신 채우지 않는다 — 두 지표를 한 칸에서 섞지 않기 위해서다.
        if r.total_ms is not None:
            cell.total_ms.append(r.total_ms)
        if r.cached_tokens_source != NOT_REPORTED and r.cached_tokens is not None:
            cell.cached_reported += 1
            cell.cached_tokens.append(r.cached_tokens)
        if r.cache_write_tokens:
            cell.cache_write_tokens.append(r.cache_write_tokens)
        write_usd = (r.cost_breakdown or {}).get("cache_write_usd")
        if write_usd:
            cell.cache_write_usd.append(write_usd)

        base_tok = _mean(baseline_tokens.get(baseline_key(r), []))
        base_byte = _mean(baseline_bytes.get(baseline_key(r), []))
        if base_tok:
            cell.token_savings.append(1.0 - (r.billable_input_tokens or 0) / base_tok)
            cell.paired += 1
        if base_byte:
            cell.byte_savings.append(1.0 - r.bytes_in / base_byte)

    return Aggregate(
        cells=cells,
        total_records=len(records),
        usable_records=len(usable),
        dropped=dropped,
        run_ids={r.run_id for r in usable},
        non_quality_records=sum(
            1 for r in usable if (r.judge or {}).get("name") in NON_QUALITY_JUDGES
        ),
        baseline_conditions={
            (r.lang, r.model, r.harness, r.billing_mode)
            for r in usable if r.option == BASELINE_OPTION
        },
    )


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _num(value: float | None, digits: int = 1) -> str:
    return "n/a" if value is None else f"{value:,.{digits}f}"


def _cost_per_passed(cell: Cell) -> str:
    """1차 지표 칸. 값을 못 내는 이유를 빈칸으로 두지 않고 그대로 적는다."""
    if cell.quality_n == 0:
        return "n/a (품질 표본 없음)"
    if cell.passes == 0:
        return "n/a (통과 0건)"
    if len(cell.quality_costs) != cell.quality_n:
        return "n/a (비용 미상 포함)"
    value = cell.cost_per_passed
    return "n/a" if value is None else f"${value:.6f}"


def _cell_label(cell: Cell, columns: list[str]) -> str:
    """Notes 안에서 셀을 가리키는 이름. 표에 편 축과 같은 축으로 적는다 —
    표는 하네스별로 나뉘어 있는데 주석은 `B/ko/gpt-5.4` 로만 부르면 어느 줄인지 모른다."""
    return "`" + "/".join(str(getattr(cell, d)) for d in columns) + "`"


def render_markdown(agg: Aggregate, sources: list[str]) -> str:
    lines: list[str] = ["# Benchmark result", ""]

    if not agg.cells:
        lines += ["집계 가능한 레코드가 없다.", ""]
        return "\n".join(lines)

    tokenizers = sorted({t for c in agg.cells.values() for t in c.tokenizers})
    varying = agg.varying_conditions
    # 값이 하나뿐인 실행 조건은 머리말로 접는다. 열로 남겨 봐야 같은 값이 반복될 뿐이고,
    # 접더라도 기록에서 사라지지는 않는다.
    fixed = [d for d in CONDITION_DIMENSIONS if d not in varying]

    meta = [
        ("run_id", ", ".join(sorted(agg.run_ids)) or "n/a"),
        ("tokenizer", ", ".join(tokenizers)),
        ("source", ", ".join(sources)),
        ("records", f"{agg.usable_records} 집계 / {agg.total_records} 기록"),
    ]
    for dim in fixed:
        meta.insert(1, (DIMENSION_LABELS[dim], ", ".join(agg.values(dim))))

    lines += ["| | |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in meta]

    ptu = BILLING_PTU in agg.values("billing_mode")
    lines += [
        "",
        "> 1차 지표는 API usage가 보고한 billable token이다. byte 절감률은 대조용 병기이며",
        "> 두 수치의 괴리 자체가 관측 대상이다. 절감률 분모는 같은 태스크를 **같은 조건**",
        "> (언어·모델·실행 하네스·과금 방식)에서 돌린 A 레코드다.",
        "> 통과율 분모(`판정 n`)는 `always_pass`를 제외한 레코드 수다.",
        "> **통과 1건당 비용**의 분자는 그 셀에서 쓴 비용 전부이며 실패한 시도도 들어간다.",
        "> `전체 소요 시간`은 압축과 재시도를 포함한 실행 시간이고, `호출 왕복`은 성공한",
        "> HTTP 왕복만이다.",
        "> `in tok`·`out tok`은 **성공한 호출 한 번**의 값이고, `태스크당 총 토큰`은 그",
        "> 태스크가 재시도와 턴을 통틀어 청구시킨 합이다. 재시도가 없으면 둘이 같다.",
        "",
    ]
    if varying:
        lines += [
            "> 이 실행에는 조건이 여러 개 섞여 있어 "
            + " · ".join(DIMENSION_LABELS[d] for d in varying)
            + "을(를) 열로 쪼갰다. 다른 조건의 수치는 한 칸에서 평균되지 않는다.",
            "",
        ]
    if ptu:
        lines += [
            "> **예약 처리량(PTU) 레코드가 섞여 있다.** 예약 용량 과금에서는 절감의 의미가",
            "> 비용이 아니라 같은 용량 안의 처리량이므로, 아래 비용 열을 종량제 레코드와",
            "> 나란히 읽으면 안 된다. 처리량 관점 열은 별도 항목에서 추가한다.",
            "",
        ]

    dimension_columns = list(FIXED_DIMENSIONS) + varying
    header = [DIMENSION_LABELS[d] for d in dimension_columns]
    align = [":---" for _ in dimension_columns]
    lines += [
        "## 셀별 집계",
        "",
        "| " + " | ".join(
            header
            + ["n", "판정 n", "pass rate", "in tok (mean)", "out tok (mean)",
               "태스크당 총 토큰 (mean)",
               "**token saving**", "byte saving", "bytes (mean)", "cached",
               "est cost (mean)", "**통과 1건당 비용**", "전체 소요 시간 (mean ms)",
               "호출 왕복 (mean ms)"]
        ) + " |",
        "|" + "|".join(
            align + ["---:"] * 9 + [":---:"] + ["---:"] * 4
        ) + "|",
    ]
    for key in sorted(agg.cells):
        c = agg.cells[key]
        baseline = c.option == BASELINE_OPTION
        token_saving = "— (기준)" if baseline else _pct(_mean(c.token_savings))
        byte_saving = "— (기준)" if baseline else _pct(_mean(c.byte_savings))
        cache = "n/a" if c.cache_status == NOT_REPORTED else (
            f"{_num(_mean(c.cached_tokens), 0)}"
            + (" (일부)" if c.cache_status == "partial" else "")
        )
        cost = "n/a" if not c.costs else f"${_mean(c.costs):.6f}"
        row = [getattr(c, d) for d in dimension_columns]
        lines.append(
            "| " + " | ".join(
                row
                + [str(c.n), str(c.quality_n), _pct(c.pass_rate),
                   _num(_mean(c.input_tokens)), _num(_mean(c.output_tokens)),
                   _num(_mean(c.task_total_tokens)),
                   token_saving, byte_saving, _num(_mean(c.bytes_in), 0), cache, cost,
                   _cost_per_passed(c), _num(_mean(c.total_ms), 0),
                   _num(_mean(c.latencies), 0)]
            ) + " |"
        )
    lines.append("")

    notes: list[str] = []
    write_cells = [c for c in agg.cells.values() if c.cache_write_usd]
    if write_cells:
        total_write = sum(sum(c.cache_write_usd) for c in write_cells)
        notes.append(
            f"- 캐시 **쓰기** 토큰이 잡힌 셀이 {len(write_cells)}개 있고 그 할증분 합계가 "
            f"${total_write:.6f}다. 캐시 쓰기는 기본 입력가보다 비싸며 위 비용 열에 이미 "
            "들어가 있다. 압축이 프롬프트 접두사를 바꿔 캐시를 깨면 절감률에는 안 보이는 "
            "이 항이 늘어난다."
        )
    if any(c.cache_status == NOT_REPORTED for c in agg.cells.values()):
        notes.append(
            "- 일부/전체 셀에서 프로바이더가 cache 메트릭을 보고하지 않았다 (`not_reported`). "
            "추정치를 만들지 않았으므로 **압축의 순이득은 이 결과로 검증되지 않는다.**"
        )
    if agg.non_quality_records:
        notes.append(
            f"- `always_pass` 판정기 레코드 {agg.non_quality_records}건은 **통과율 집계에서 뺐다** "
            "(토큰·byte 집계에는 포함). 토큰 계측 전용 fixture와 배선 검증용 smoke가 여기 해당하며, "
            "이 레코드로 품질을 말할 수 없다. 통과 1건당 비용의 분자에서도 뺐다."
        )
    stale = [c for c in agg.cells.values() if not c.total_ms]
    if stale:
        notes.append(
            f"- 전체 소요 시간이 비어 있는 셀이 {len(stale)}개 있다. 스키마 v2 이하 레코드에는 "
            "그 필드가 없다. **v2 레코드의 비용은 캐시 쓰기 할증을 반영하기 전 값이므로** "
            "새 실행과 한 표에서 비교하지 않는다."
        )
    no_task_total = [c for c in agg.cells.values() if not c.task_total_tokens]
    if no_task_total:
        notes.append(
            f"- 태스크당 총 토큰이 비어 있는 셀이 {len(no_task_total)}개 있다. 스키마 v3 이하 "
            "레코드에는 시도별 기록이 없다. 성공 호출의 usage 로 대신 채우지 않았다 — "
            "**그 실행이 재시도를 했는지 안 했는지가 기록에 없기 때문이다.**"
        )
    retried = [c for c in agg.cells.values() if c.retried]
    if retried:
        total_retried = sum(c.retried for c in retried)
        notes.append(
            f"- 재시도가 있었던 레코드가 {total_retried}건이다 ({len(retried)}개 셀). "
            "그 레코드에서는 `in tok`·`out tok`(성공 호출 한 번)과 `태스크당 총 토큰`이 "
            "갈린다. **실패한 시도에도 돈이 나갔다면 그 차이가 곧 그 금액이다.**"
        )
    unmetered = [c for c in agg.cells.values() if c.unmetered_calls]
    if unmetered:
        total_unmetered = sum(c.unmetered_calls for c in unmetered)
        notes.append(
            f"- usage 를 못 받은 호출이 {total_unmetered}건 있다 ({len(unmetered)}개 셀). "
            "대개 실패한 시도이며 프로바이더가 오류 응답에 usage 를 싣지 않는다. "
            "**0으로 적지 않고 합산에서 뺐다** — 안 쓴 것과 못 센 것은 다르다. "
            "그만큼 `태스크당 총 토큰`은 실제 청구액보다 **작을 수 있다.**"
        )
    multi_turn = [c for c in agg.cells.values() if max(c.turn_counts or [1]) > 1]
    if multi_turn:
        notes.append(
            f"- 턴이 2회 이상인 셀이 {len(multi_turn)}개 있다. 단발 호출 셀과 비교할 때는 "
            "호출당 비용이 아니라 **태스크당 총 토큰** 열로 봐야 한다."
        )
    if agg.dropped:
        notes.append(f"- 집계 제외 {len(agg.dropped)}건:")
        notes += [f"  - `{where}` — {why}" for where, why in agg.dropped[:20]]
        if len(agg.dropped) > 20:
            notes.append(f"  - … 외 {len(agg.dropped) - 20}건")
    unpaired = [
        c for c in agg.cells.values()
        if c.option != BASELINE_OPTION and not c.token_savings
    ]
    off_baseline = [
        c for c in unpaired
        if (c.lang, c.model, c.harness, c.billing_mode) not in agg.baseline_conditions
    ]
    missing = [
        c for c in unpaired
        if (c.lang, c.model, c.harness, c.billing_mode) in agg.baseline_conditions
    ]
    if off_baseline:
        notes.append(
            "- 무압축 기준선을 같은 조건에서 돌리지 않은 셀이 "
            f"{len(off_baseline)}개 있어 절감률 칸이 `n/a`다: "
            + ", ".join(sorted(_cell_label(c, dimension_columns) for c in off_baseline))
            + ". **설계상 그렇다** — 모델이 다르면 토크나이저가 달라서 토큰 절감률이라는 "
            "값 자체가 성립하지 않는다. 저비용 모델 대조군의 비교축은 절감률이 아니라 "
            "통과 1건당 비용이다."
        )
    if missing:
        notes.append(
            f"- 같은 조건의 A 레코드가 있어야 하는데 짝을 못 찾은 셀이 {len(missing)}개 있다: "
            + ", ".join(sorted(_cell_label(c, dimension_columns) for c in missing))
            + ". 짝은 태스크·언어·모델·실행 하네스·과금 방식이 전부 같아야 성립한다 — "
            "데이터 공백이다."
        )

    if notes:
        lines += ["## Notes", "", *notes, ""]

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m src.report.aggregate", description="결과 JSONL 집계"
    )
    p.add_argument("inputs", nargs="+", help="results/*.jsonl")
    p.add_argument("-o", "--out", default=None, help="마크다운 출력 경로 (기본 stdout)")
    args = p.parse_args(argv)

    paths = [Path(x) for x in args.inputs]
    missing = [str(x) for x in paths if not x.exists()]
    if missing:
        print(f"[report] 입력 없음: {', '.join(missing)}", file=sys.stderr)
        return 2

    agg = aggregate(read_many(paths))
    markdown = render_markdown(agg, [p.name for p in paths])

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown + "\n", encoding="utf-8")
        print(f"[report] {out}", file=sys.stderr)
    else:
        print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
