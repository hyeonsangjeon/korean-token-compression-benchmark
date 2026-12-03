"""압축 강도 축 집계 — results/*.jsonl → 마크다운.

    python -m src.report.sweep results/<run>.jsonl -o results/<run>.md

`src/report/aggregate.py` 와 무엇이 다른가. 저쪽은 옵션을 **서로 견주는** 표를 만든다
(A 대 B, A 대 C). 이쪽은 옵션 하나를 **축의 눈금**으로 읽는다 — `A` 가 0, `B_level1`~
`B_level6` 이 1~6이고, 강도가 올라갈 때 압축비·캐시·통과율·비용이 어떻게 움직이는지가
한 방향으로 배열된다. 같은 레코드를 읽지만 묻는 것이 다르므로 표를 따로 만든다.

보고 규칙 (설계 문서 §5, §9):

- **압축비의 분모는 같은 조건(태스크·언어·모델·하네스·과금 방식)의 `A` 레코드다.**
  옵션 간 평균을 나눠 구하지 않는다.
- 계열 합계 압축비는 **합의 비**(Σ무압축 ÷ Σ해당강도)다. 태스크별 비의 평균이 아니다 —
  태스크 크기가 다른데 비를 평균하면 작은 태스크가 큰 태스크와 같은 무게를 갖는다.
- **캐시 미보고는 0이 아니라 `not_reported`다.** 캐시 쓰기 메터가 없는 배포에서
  `cache_write_tokens` 는 영원히 `None` 이고, 그 칸에 0을 적으면 "쓰기가 없었다"가 된다.
- 프롬프트 캐시 **최소 길이 1,024 토큰**을 넘는지는 청구 입력 토큰으로 판정한다.
  넘는 것은 필요조건이지 충분조건이 아니므로 (설계 문서 §9.1-3) **넘었는데 적중이
  0인 칸을 따로 센다.**
- 통과율 차이는 재실행 흔들림 눈금과 견줘 읽는다. 이 모듈은 눈금을 계산하지 않고
  `--variance-halfwidth` 로 받아 머리말에 적기만 한다 — 흔들림 폭은 다른 실행
  (`src/report/variance.py`)이 재는 값이고, 여기서 새로 만들면 두 값이 갈린다.
- **참조 쌍은 네 상태를 함께 적는다.** `dangling_rate` 를 단독으로 내지 않는다 —
  압축을 세게 하면 사용부까지 사라져 끊김이 0으로 *내려간다* (설계 문서 §4.2).
- 실제 지출을 적는다. `est_cost_usd` 합계이며 **공시 단가대로 청구된다고 본 상한**이다.
"""

from __future__ import annotations

import argparse
import re
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from ..harness.record import RunRecord, read_many
from ..harness.usage import NOT_REPORTED

BASELINE_OPTION = "A"

# 프롬프트 캐시 최소 길이. 이보다 짧은 입력은 접두사가 멀쩡해도 캐시가 시작되지 않는다.
# 설계 문서 §9.1-3 이 실측으로 확인한 값이다.
CACHE_MIN_TOKENS = 1024

# 통과율 분모에서 빼는 판정기.
NON_QUALITY_JUDGES = {"always_pass"}

# 강도 눈금을 옵션 이름에서 읽는다. 여기 안 맞는 옵션은 **축에 올리지 않는다** —
# 이름으로 등급을 짐작해 끼워 넣으면, 다른 압축기를 쓴 옵션이 같은 축의 한 칸으로
# 조용히 들어와 곡선이 된다.
_LEVEL_PATTERN = re.compile(r"^B_level(\d+)$")


def level_of(option: str) -> int | None:
    """옵션 이름 → 강도 눈금. 축에 속하지 않으면 None."""
    if option == BASELINE_OPTION:
        return 0
    m = _LEVEL_PATTERN.match(option)
    return int(m.group(1)) if m else None


def level_label(level: int) -> str:
    return "무압축" if level == 0 else f"{level}단계"


def baseline_key(record: RunRecord) -> tuple[str, ...]:
    """압축비 분모를 찾는 열쇠 — 강도만 빼고 조건이 전부 같은 실행."""
    return (record.task_id, record.lang, record.model,
            record.harness, record.billing_mode)


@dataclass
class Cell:
    """(강도 × 모델 × 언어) 한 칸."""

    level: int
    model: str
    lang: str
    n: int = 0
    quality_n: int = 0
    passes: int = 0
    tokenizers: set[str] = field(default_factory=set)
    input_tokens: list[int] = field(default_factory=list)
    output_tokens: list[int] = field(default_factory=list)
    bytes_in: list[int] = field(default_factory=list)
    # 짝지어진 것만 따로 모은다. 분자와 분모를 **같은 레코드 집합에서** 뽑아야
    # 압축비가 성립한다 — 짝을 못 찾은 레코드가 하나라도 섞이면 분모가 그만큼 크다.
    baseline_input: list[float] = field(default_factory=list)
    paired_input: list[int] = field(default_factory=list)
    baseline_bytes: list[float] = field(default_factory=list)
    paired_bytes: list[int] = field(default_factory=list)
    costs: list[float] = field(default_factory=list)
    quality_costs: list[float] = field(default_factory=list)
    input_side_usd: list[float] = field(default_factory=list)  # 입력+캐시읽기+캐시쓰기
    # 캐시 적중이 0인 레코드만의 입력 쪽 청구액. **평균만으로는 강도의 효과를 못 읽는다** —
    # 청구 입력 토큰은 같은 칸에서 결정적인데 적중이 회차마다 갈려 비용이 흔들리기 때문이다
    # (설계 문서 §9.1-3). 냉 호출만 모으면 토큰과 비용이 다시 붙어 강도 탓으로 읽을 수 있다.
    input_side_usd_cold: list[float] = field(default_factory=list)
    # 캐시가 아예 없었다면 입력이 얼마였겠는가. 청구 입력 토큰 × 기본 입력 단가이고
    # **결정적이다.** 냉 호출 표본이 얇을 때(적중률이 높으면 그렇게 된다) 강도의 효과를
    # 읽을 수 있는 열이 이것뿐이다. 단가는 config 가 아니라 **레코드에서 되찾는다** —
    # 리포트가 config 를 읽으면 그 사이에 단가가 바뀐 경우 옛 실행을 새 단가로 다시 적는다.
    input_usd_nocache: list[float] = field(default_factory=list)
    # 파일 안의 순서로 센 반복 회차. 캐시 해석의 축인데 레코드에 회차 번호가 없다.
    first_call_hits: int = 0
    first_calls: int = 0
    # 캐시. 보고 여부와 값을 따로 센다 — 안 준 것과 0을 준 것은 다르다.
    cache_read_reported: int = 0
    cache_read_tokens: list[int] = field(default_factory=list)
    cache_read_hits: int = 0                                   # 읽기 > 0 인 레코드 수
    cache_write_reported: int = 0
    cache_write_tokens: list[int] = field(default_factory=list)
    over_min: int = 0                 # 청구 입력이 캐시 최소 길이 이상인 레코드 수
    over_min_no_hit: int = 0          # 그중 캐시 읽기가 0인 것
    # 참조 쌍 네 상태. 선언하지 않은 fixture 는 합산에서 빠진다.
    ref_records: int = 0
    ref_declared: int = 0
    ref_intact: int = 0
    ref_dangling: int = 0
    ref_use_lost: int = 0
    ref_both_lost: int = 0
    failures: dict[str, int] = field(default_factory=lambda: defaultdict(int))

    @property
    def pass_rate(self) -> float | None:
        return None if self.quality_n == 0 else self.passes / self.quality_n

    @property
    def cost_per_passed(self) -> float | None:
        if self.quality_n == 0 or self.passes == 0:
            return None
        if len(self.quality_costs) != self.quality_n:
            return None
        return sum(self.quality_costs) / self.passes

    @property
    def compression_ratio(self) -> float | None:
        """계열 합계 압축비 = Σ무압축 ÷ Σ해당강도. 비의 평균이 아니다."""
        if not self.paired_input or sum(self.paired_input) == 0:
            return None
        return sum(self.baseline_input) / sum(self.paired_input)

    @property
    def byte_ratio(self) -> float | None:
        if not self.paired_bytes or sum(self.paired_bytes) == 0:
            return None
        return sum(self.baseline_bytes) / sum(self.paired_bytes)

    @property
    def cache_read_status(self) -> str:
        if self.n == 0 or self.cache_read_reported == 0:
            return NOT_REPORTED
        return "reported" if self.cache_read_reported == self.n else "partial"

    @property
    def cache_write_status(self) -> str:
        if self.n == 0 or self.cache_write_reported == 0:
            return NOT_REPORTED
        return "reported" if self.cache_write_reported == self.n else "partial"


@dataclass
class TaskCell:
    """(태스크 × 강도) 한 칸. 캐시 최소 길이 교차를 태스크 단위로 보려고 만든다."""

    task_id: str
    level: int
    model: str
    n: int = 0
    input_tokens: list[int] = field(default_factory=list)
    cache_read_tokens: list[int] = field(default_factory=list)
    cache_read_reported: int = 0
    cache_read_hits: int = 0
    passes: int = 0
    quality_n: int = 0


@dataclass
class Sweep:
    cells: dict[tuple[int, str, str], Cell]
    task_cells: dict[tuple[str, int, str], TaskCell]
    total_records: int
    usable_records: int
    dropped: list[tuple[str, str]]
    run_ids: set[str]
    run_dates: set[str]
    off_axis: dict[str, int]              # 축에 없는 옵션과 그 레코드 수
    unpaired: int                         # 짝이 되는 무압축 레코드를 못 찾은 수
    spend_by_model: dict[str, float] = field(default_factory=dict)
    calls_by_model: dict[str, int] = field(default_factory=dict)

    @property
    def levels(self) -> list[int]:
        return sorted({c.level for c in self.cells.values()})

    @property
    def models(self) -> list[str]:
        return sorted({c.model for c in self.cells.values()})

    @property
    def langs(self) -> list[str]:
        return sorted({c.lang for c in self.cells.values()})


def _mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def build(records: Iterable[RunRecord]) -> Sweep:
    records = list(records)
    usable = [r for r in records if r.is_usable]
    dropped = [
        (f"{r.option}/{r.lang}/{r.task_id}", r.error or "판정 결과 없음")
        for r in records if not r.is_usable
    ]

    off_axis: dict[str, int] = defaultdict(int)
    on_axis = []
    for r in usable:
        if level_of(r.option) is None:
            off_axis[r.option] += 1
        else:
            on_axis.append(r)

    # 분모. 같은 조건의 무압축 레코드 평균을 쓴다.
    baseline_tokens: dict[tuple[str, ...], list[int]] = defaultdict(list)
    baseline_bytes: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for r in on_axis:
        if r.option == BASELINE_OPTION:
            baseline_tokens[baseline_key(r)].append(r.billable_input_tokens or 0)
            baseline_bytes[baseline_key(r)].append(r.bytes_in)

    cells: dict[tuple[int, str, str], Cell] = {}
    task_cells: dict[tuple[str, int, str], TaskCell] = {}
    spend: dict[str, float] = defaultdict(float)
    calls: dict[str, int] = defaultdict(int)
    unpaired = 0

    # 기본 입력 단가를 레코드에서 되찾는다. `input_usd` 는 캐시에서 못 읽은 잔여분에
    # 매겨진 값이므로, 그 잔여 토큰 수로 나누면 단가가 나온다. config 를 읽지 않는
    # 이유는 옛 실행을 새 단가로 다시 적지 않기 위해서다.
    rate_samples: dict[str, list[float]] = defaultdict(list)
    for r in on_axis:
        breakdown = r.cost_breakdown or {}
        remaining = (r.billable_input_tokens or 0) - (r.cached_tokens or 0)
        if breakdown.get("input_usd") and remaining > 0:
            rate_samples[r.model].append(breakdown["input_usd"] / remaining)
    input_rate = {
        model: statistics.median(samples)
        for model, samples in rate_samples.items() if samples
    }

    # 파일 안의 등장 순서로 반복 회차를 센다. **레코드에 회차 번호가 없어서** 위치로
    # 대신하는 것이고, 실행기가 순서대로 쓰기 때문에 이 실행에서는 맞다. 이 축이
    # 필요한 이유는 캐시 적중이 "몇 번째 호출인가"로 갈리기 때문이다.
    seen_calls: dict[tuple[str, ...], int] = defaultdict(int)

    for r in on_axis:
        level = level_of(r.option)
        assert level is not None
        key = (level, r.model, r.lang)
        cell = cells.setdefault(key, Cell(level, r.model, r.lang))
        tkey = (r.task_id, level, r.model)
        tcell = task_cells.setdefault(tkey, TaskCell(r.task_id, level, r.model))

        cell.n += 1
        tcell.n += 1
        cell.tokenizers.add(r.tokenizer)
        cell.input_tokens.append(r.billable_input_tokens or 0)
        cell.output_tokens.append(r.billable_output_tokens or 0)
        cell.bytes_in.append(r.bytes_in)
        tcell.input_tokens.append(r.billable_input_tokens or 0)

        quality = (r.judge or {}).get("name") not in NON_QUALITY_JUDGES
        if quality:
            cell.quality_n += 1
            tcell.quality_n += 1
            cell.passes += int(bool(r.passed))
            tcell.passes += int(bool(r.passed))
            if r.est_cost_usd is not None:
                cell.quality_costs.append(r.est_cost_usd)
            if not r.passed:
                reason = (r.judge or {}).get("failure") or "unknown"
                cell.failures[reason] += 1

        if r.est_cost_usd is not None:
            cell.costs.append(r.est_cost_usd)
            spend[r.model] += r.est_cost_usd
        calls[r.model] += 1

        breakdown = r.cost_breakdown or {}
        if breakdown:
            input_side = (
                (breakdown.get("input_usd") or 0.0)
                + (breakdown.get("cached_input_usd") or 0.0)
                + (breakdown.get("cache_write_usd") or 0.0)
            )
            cell.input_side_usd.append(input_side)
            if not (r.cached_tokens or 0):
                cell.input_side_usd_cold.append(input_side)
        rate = input_rate.get(r.model)
        if rate is not None:
            cell.input_usd_nocache.append((r.billable_input_tokens or 0) * rate)

        position = seen_calls[(r.option, r.model, r.task_id, r.lang)]
        seen_calls[(r.option, r.model, r.task_id, r.lang)] = position + 1
        if position == 0:
            cell.first_calls += 1
            cell.first_call_hits += int(bool(r.cached_tokens))

        if r.cached_tokens_source != NOT_REPORTED and r.cached_tokens is not None:
            cell.cache_read_reported += 1
            cell.cache_read_tokens.append(r.cached_tokens)
            cell.cache_read_hits += int(r.cached_tokens > 0)
            tcell.cache_read_reported += 1
            tcell.cache_read_tokens.append(r.cached_tokens)
            tcell.cache_read_hits += int(r.cached_tokens > 0)
        # 캐시 쓰기는 필드가 아예 없는 배포가 있다. None 을 0으로 세지 않는다.
        if r.cache_write_tokens is not None:
            cell.cache_write_reported += 1
            cell.cache_write_tokens.append(r.cache_write_tokens)

        billable = r.billable_input_tokens or 0
        if billable >= CACHE_MIN_TOKENS:
            cell.over_min += 1
            if r.cached_tokens_source != NOT_REPORTED and not (r.cached_tokens or 0):
                cell.over_min_no_hit += 1

        ref = r.reference_integrity
        if ref:
            cell.ref_records += 1
            cell.ref_declared += ref.get("declared") or 0
            cell.ref_intact += ref.get("intact") or 0
            cell.ref_dangling += ref.get("dangling") or 0
            cell.ref_use_lost += ref.get("use_lost") or 0
            cell.ref_both_lost += ref.get("both_lost") or 0

        base_tok = _mean(baseline_tokens.get(baseline_key(r), []))
        base_byte = _mean(baseline_bytes.get(baseline_key(r), []))
        if base_tok:
            cell.baseline_input.append(base_tok)
            cell.paired_input.append(r.billable_input_tokens or 0)
        else:
            unpaired += 1
        if base_byte:
            cell.baseline_bytes.append(base_byte)
            cell.paired_bytes.append(r.bytes_in)

    return Sweep(
        cells=cells,
        task_cells=task_cells,
        total_records=len(records),
        usable_records=len(usable),
        dropped=dropped,
        run_ids={r.run_id for r in on_axis},
        run_dates={r.run_ts[:10] for r in on_axis if r.run_ts},
        off_axis=dict(off_axis),
        unpaired=unpaired,
        spend_by_model=dict(spend),
        calls_by_model=dict(calls),
    )


# ------------------------------------------------------------------ 표 렌더링

def _pct(value: float | None, digits: int = 1) -> str:
    return "n/a" if value is None else f"{value * 100:.{digits}f}%"


def _num(value: float | None, digits: int = 1) -> str:
    return "n/a" if value is None else f"{value:,.{digits}f}"


def _ratio(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}배"


def _usd(value: float | None, digits: int = 6) -> str:
    return "n/a" if value is None else f"${value:.{digits}f}"


def _delta_pct(now: float | None, base: float | None) -> str:
    """변화율. 부호를 붙여 적는다 — 방향이 이 표의 내용이다."""
    if now is None or base in (None, 0):
        return "n/a"
    change = (now - base) / base
    return f"{change * 100:+.1f}%"


def _cost_per_passed(cell: Cell) -> str:
    if cell.quality_n == 0:
        return "n/a (품질 표본 없음)"
    if cell.passes == 0:
        return "n/a (통과 0건)"
    if len(cell.quality_costs) != cell.quality_n:
        return "n/a (비용 미상 포함)"
    return _usd(cell.cost_per_passed)


def _cache_read_cell(cell: Cell) -> str:
    if cell.cache_read_status == NOT_REPORTED:
        return NOT_REPORTED
    suffix = " (일부 보고)" if cell.cache_read_status == "partial" else ""
    return f"{_num(_mean(cell.cache_read_tokens), 0)} · 적중 {cell.cache_read_hits}/{cell.n}{suffix}"


def _cache_write_cell(cell: Cell) -> str:
    if cell.cache_write_status == NOT_REPORTED:
        return NOT_REPORTED
    suffix = " (일부 보고)" if cell.cache_write_status == "partial" else ""
    return f"{_num(_mean(cell.cache_write_tokens), 0)}{suffix}"


def _token_table(sweep: Sweep, model: str, lang: str) -> list[str]:
    """토큰 축. 이 표의 값은 결정적이다 — 같은 칸에서 회차 간에 안 움직인다."""
    lines = [
        "| 강도 | n | 청구 입력 (mean) | **압축비** | byte 압축비 | 괴리 | 출력 (mean) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for level in sweep.levels:
        cell = sweep.cells.get((level, model, lang))
        if cell is None:
            continue
        token_ratio = cell.compression_ratio
        byte_ratio = cell.byte_ratio
        # 토큰과 byte 의 괴리. 이 벤치마크가 존재하는 이유라서 계산해서 적는다.
        gap = "— (기준)"
        if level != 0 and token_ratio and byte_ratio:
            gap = f"{(token_ratio / byte_ratio - 1) * 100:+.1f}%"
        lines.append(
            "| " + " | ".join([
                level_label(level),
                str(cell.n),
                _num(_mean(cell.input_tokens), 0),
                "— (기준)" if level == 0 else _ratio(token_ratio),
                "— (기준)" if level == 0 else _ratio(byte_ratio),
                gap,
                _num(_mean(cell.output_tokens), 0),
            ]) + " |"
        )
    return lines


def _cost_table(sweep: Sweep, model: str, lang: str) -> list[str]:
    """캐시와 비용 축. **위 표와 달리 이 값들은 회차마다 흔들린다.**"""
    base = sweep.cells.get((0, model, lang))
    base_usd = _mean(base.input_side_usd) if base else None
    base_nocache = _mean(base.input_usd_nocache) if base else None
    lines = [
        "| 강도 | 캐시 읽기 · 적중 | 첫 호출 적중 | 캐시 쓰기 | 캐시 없다면 | 대 무압축 | "
        "실제 입력 쪽 | 대 무압축 | 캐시 효과 | 통과율 | **통과 1건당 비용** |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for level in sweep.levels:
        cell = sweep.cells.get((level, model, lang))
        if cell is None:
            continue
        usd = _mean(cell.input_side_usd)
        nocache = _mean(cell.input_usd_nocache)
        lines.append(
            "| " + " | ".join([
                level_label(level),
                _cache_read_cell(cell),
                f"{cell.first_call_hits}/{cell.first_calls}" if cell.first_calls else "n/a",
                _cache_write_cell(cell),
                _usd(nocache),
                "— (기준)" if level == 0 else _delta_pct(nocache, base_nocache),
                _usd(usd),
                "— (기준)" if level == 0 else _delta_pct(usd, base_usd),
                _delta_pct(usd, nocache),
                f"{_pct(cell.pass_rate)} ({cell.passes}/{cell.quality_n})",
                _cost_per_passed(cell),
            ]) + " |"
        )
    return lines


def _crossing_table(sweep: Sweep, model: str) -> list[str]:
    """태스크별 캐시 최소 길이 교차. `↓` 는 최소 길이 아래라 캐시가 시작되지 않는 자리."""
    tasks = sorted({t.task_id for t in sweep.task_cells.values() if t.model == model})
    lines = [
        "| 과제 | " + " | ".join(level_label(l) for l in sweep.levels) + " |",
        "|---|" + "---:|" * len(sweep.levels),
    ]
    for task in tasks:
        row = [f"`{task}`"]
        for level in sweep.levels:
            tcell = sweep.task_cells.get((task, level, model))
            if tcell is None or not tcell.input_tokens:
                row.append("n/a")
                continue
            tokens = statistics.fmean(tcell.input_tokens)
            mark = "" if tokens >= CACHE_MIN_TOKENS else " ↓"
            hits = f" · {tcell.cache_read_hits}/{tcell.n}"
            row.append(f"{tokens:,.0f}{mark}{hits}")
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _reference_table(sweep: Sweep, model: str) -> list[str]:
    lines = [
        "| 강도 | 언어 | 레코드 | 선언 | 온전 | **끊김** | 사용부 소실 | 둘 다 소실 |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for level in sweep.levels:
        for lang in sweep.langs:
            cell = sweep.cells.get((level, model, lang))
            if cell is None or cell.ref_records == 0:
                continue
            lines.append(
                f"| {level_label(level)} | {lang} | {cell.ref_records} | "
                f"{cell.ref_declared} | {cell.ref_intact} | **{cell.ref_dangling}** | "
                f"{cell.ref_use_lost} | {cell.ref_both_lost} |"
            )
    return lines


def render_markdown(
    sweep: Sweep,
    sources: list[str],
    title: str,
    variance_halfwidth: str | None,
) -> str:
    lines: list[str] = [f"# {title}", "", "> **초안.** 윤문 전이다.", ""]

    if not sweep.cells:
        lines += ["축에 올릴 레코드가 없다.", ""]
        return "\n".join(lines)

    tokenizers = sorted({t for c in sweep.cells.values() for t in c.tokenizers})
    total_spend = sum(sweep.spend_by_model.values())
    total_calls = sum(sweep.calls_by_model.values())

    lines += [
        "| | |",
        "|---|---|",
        f"| 실행일 | {', '.join(sorted(sweep.run_dates)) or 'n/a'} |",
        f"| run_id | {', '.join(sorted(sweep.run_ids)) or 'n/a'} |",
        f"| 모델 | {', '.join(sweep.models)} |",
        f"| 토크나이저 | {', '.join(tokenizers)} |",
        f"| 강도 축 | {', '.join(level_label(l) for l in sweep.levels)} |",
        f"| 표본 수 | {sweep.usable_records} 집계 / {sweep.total_records} 기록 "
        f"({total_calls} 호출) |",
        f"| 실제 지출 | **{_usd(total_spend, 4)}** (공시 단가 기준 상한) |",
        f"| 원본 | {', '.join(sources)} |",
        "",
        "> 1차 지표는 API usage 가 보고한 **청구 토큰**이다. byte 압축비는 대조용 병기이며",
        f"> 두 값의 괴리 자체가 관측 대상이다. 캐시 최소 길이는 {CACHE_MIN_TOKENS:,} 토큰이고,",
        "> 넘는 것은 캐시가 켜질 **필요조건이지 충분조건이 아니다** (설계 문서 §9.1-3).",
        "> 캐시를 보고하지 않는 배포는 `not_reported` 로 적는다 — 0 이 아니다.",
        "",
    ]
    if variance_halfwidth:
        lines += [
            f"> **통과율 차이는 재실행 흔들림 눈금과 견줘 읽는다: {variance_halfwidth}.**",
            "> 그 안쪽의 차이는 강도 탓으로 돌릴 수 없다. 눈금은 이 실행이 아니라 별도",
            "> 재실행 흔들림 실측이 낸 값이다.",
            "",
        ]
    lines += [
        "> **같은 모델 안에서만 비교한다.** 모델이 다른 옵션 사이의 통과율은 판정 기준의",
        "> 남은 결함 때문에 인용하지 않는다 (설계 문서 §9.3-12).",
        "",
    ]

    for model in sweep.models:
        lines += [f"## 강도 축 — {model}", ""]
        for lang in sweep.langs:
            if (0, model, lang) not in sweep.cells:
                continue
            lines += [f"### {lang} — 토큰", ""]
            lines += _token_table(sweep, model, lang)
            lines += [
                "",
                "`괴리` 는 토큰 압축비가 byte 압축비보다 얼마나 큰가다. **byte 로 보고하는 "
                "도구가 실제 과금과 어긋나는 폭**이 이 열이다.",
                "",
                f"### {lang} — 캐시와 비용",
                "",
                "**위 표와 달리 이 값들은 회차마다 흔들린다.** 청구 입력 토큰은 같은 칸에서",
                "결정적인데 캐시 적중이 갈리기 때문이다 (설계 문서 §9.1-3).",
                "",
                "`캐시 없다면` 은 청구 입력 토큰 × 기본 입력 단가이고 **결정적이다** —",
                "**강도의 효과만 읽어야 하는 열은 그쪽이다.** `실제 입력 쪽` 은 캐시 적중을",
                "반영한 값이고, 둘의 차이가 `캐시 효과` 다. `첫 호출 적중` 이 0 이 아니면",
                "**그 프롬프트가 이 실행 전에 이미 캐시에 있었다는 뜻이다.**",
                "",
            ]
            lines += _cost_table(sweep, model, lang)
            lines.append("")

        lines += [
            f"### 캐시 최소 길이 교차 — {model}",
            "",
            f"청구 입력 토큰 평균 · 캐시 적중 레코드 수. `↓` 는 {CACHE_MIN_TOKENS:,} 토큰 "
            "아래라 캐시가 시작되지 않는 자리다.",
            "",
        ]
        lines += _crossing_table(sweep, model)
        lines.append("")

        ref_lines = _reference_table(sweep, model)
        if len(ref_lines) > 2:
            lines += [
                f"### 참조 쌍 — {model}",
                "",
                "**네 상태를 함께 읽는다.** 끊김이 내려가는 것이 안전해진 것이 아닐 수 있다 —",
                "압축을 세게 하면 사용부까지 사라져 끊김이 0으로 *내려간다* (설계 문서 §4.2).",
                "",
            ]
            lines += ref_lines
            lines.append("")

    # ------------------------------------------------------------ 지출
    lines += ["## 지출", "", "| 모델 | 호출 | 비용 |", "|---|---:|---:|"]
    for model in sorted(sweep.calls_by_model):
        lines.append(
            f"| {model} | {sweep.calls_by_model[model]} | "
            f"{_usd(sweep.spend_by_model.get(model), 4)} |"
        )
    lines += [
        f"| **합계** | **{total_calls}** | **{_usd(total_spend, 4)}** |",
        "",
        "공시 단가대로 청구된다고 보고 계산한 값이다. 실제 청구서와 대조하지 않았다.",
        "",
    ]

    # ------------------------------------------------------------ Notes
    notes: list[str] = []
    warm_start = sum(c.first_call_hits for c in sweep.cells.values())
    first_total = sum(c.first_calls for c in sweep.cells.values())
    if warm_start:
        notes.append(
            f"- **첫 호출부터 캐시에 적중한 칸이 {warm_start}/{first_total} 개다.** 이 실행 "
            "안에서는 앞선 호출이 없으므로, 그 프롬프트는 **이 실행 전에 이미 캐시에 "
            "올라가 있었다.** 적중률과 `실제 입력 쪽` 열은 그만큼 이 실행의 성질이 아니라 "
            "이전 호출 이력을 반영한다. **강도의 효과는 `캐시 없다면` 열로 읽는다** — "
            "그쪽은 청구 토큰만으로 정해져 이력에 영향받지 않는다."
        )
    over_no_hit = sum(c.over_min_no_hit for c in sweep.cells.values())
    over = sum(c.over_min for c in sweep.cells.values())
    if over:
        notes.append(
            f"- 청구 입력이 캐시 최소 길이 이상인 레코드가 {over}건이고, 그중 "
            f"**{over_no_hit}건은 캐시 적중이 0**이다. 최소 길이를 넘는 것은 필요조건이지 "
            "충분조건이 아니라는 관측이 이 숫자다 (설계 문서 §9.1-3)."
        )
    no_write = sorted({
        c.model for c in sweep.cells.values()
        if c.cache_write_status == NOT_REPORTED
    })
    if no_write:
        notes.append(
            "- 캐시 **쓰기** 토큰을 보고하지 않는 배포: " + ", ".join(no_write)
            + ". 필드 자체가 없으므로 `not_reported` 이고 **추정치를 만들지 않았다.** "
            "그 배포에서는 캐시 쓰기 항이 비용에 얼마나 들어갔는지 알 수 없다."
        )
    failing = [(c, sum(c.failures.values())) for c in sweep.cells.values() if c.failures]
    if failing:
        notes.append("- 실패 사유별 건수:")
        for cell, _ in sorted(failing, key=lambda x: (x[0].level, x[0].model, x[0].lang)):
            detail = ", ".join(
                f"{reason} {count}건"
                for reason, count in sorted(cell.failures.items())
            )
            notes.append(
                f"  - `{level_label(cell.level)}/{cell.model}/{cell.lang}` — {detail}"
            )
    if sweep.off_axis:
        notes.append(
            "- 강도 축에 올리지 않은 옵션: "
            + ", ".join(f"`{k}` {v}건" for k, v in sorted(sweep.off_axis.items()))
            + ". 축의 눈금은 `A` 와 `B_level<N>` 만이다 — 이름으로 등급을 짐작해 끼워 넣지 "
            "않는다."
        )
    if sweep.unpaired:
        notes.append(
            f"- 같은 조건의 무압축 레코드를 못 찾아 압축비를 못 낸 레코드가 {sweep.unpaired}건이다. "
            "짝은 태스크·언어·모델·실행 하네스·과금 방식이 전부 같아야 성립한다."
        )
    if sweep.dropped:
        notes.append(f"- 집계 제외 {len(sweep.dropped)}건:")
        notes += [f"  - `{where}` — {why}" for where, why in sweep.dropped[:20]]
        if len(sweep.dropped) > 20:
            notes.append(f"  - … 외 {len(sweep.dropped) - 20}건")

    if notes:
        lines += ["## Notes", "", *notes, ""]

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m src.report.sweep",
        description="압축 강도 축(A, B_level1~6) 집계",
    )
    p.add_argument("inputs", nargs="+", help="results/*.jsonl")
    p.add_argument("-o", "--out", default=None, help="마크다운 출력 경로 (기본 stdout)")
    p.add_argument("--title", default="압축률 구간 스윕 (초안)")
    p.add_argument(
        "--variance-halfwidth", default=None,
        help="재실행 흔들림 눈금. 머리말에 그대로 적는다 "
             "(예: '움직인 칸의 95%% 반폭 ±3.5~6.9%%p'). 이 모듈은 눈금을 계산하지 않는다",
    )
    args = p.parse_args(argv)

    paths = [Path(x) for x in args.inputs]
    missing = [str(x) for x in paths if not x.exists()]
    if missing:
        print(f"[sweep] 입력 없음: {', '.join(missing)}", file=sys.stderr)
        return 2

    sweep = build(read_many(paths))
    markdown = render_markdown(
        sweep, [p.name for p in paths], args.title, args.variance_halfwidth
    )

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown + "\n", encoding="utf-8")
        print(f"[sweep] {out}", file=sys.stderr)
    else:
        print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
