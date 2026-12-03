"""results/*.jsonl → 재실행 흔들림 리포트.

    python -m src.report.variance results/a.jsonl results/b.jsonl -o results/<...>.md

조건을 하나도 바꾸지 않고 여러 번 돌린 실행을 읽어서, **같은 조건에서 결과가 얼마나
움직이는지**를 낸다. 실행 하나 = `run_id` 하나다.

보고 규칙:

- **통과율만 내지 않는다.** 1차 지표는 통과 1건당 비용이므로 그쪽 흔들림을 함께 낸다.
  그리고 그 값은 분자(비용)와 분모(통과 수)가 둘 다 움직이는 비율이라, **두 갈래로
  쪼개서** 어느 쪽이 흔드는지 적는다.
- **관측된 폭과 「호출이 서로 독립일 때 나올 폭」을 나란히 낸다.** 두 값이 비슷하면
  흔들림은 호출 단위 무작위성이고 반복을 늘려 좁힐 수 있다. 관측이 더 넓으면 실행
  단위 요인이 따로 있다는 뜻이고 반복으로는 안 좁혀진다. **대책이 갈리는 자리라
  한 값으로 뭉뚱그리지 않는다.**
- **태스크 계열을 섞지 않는다.** 판정기가 다르면 같은 자로 잰 값이 아니다.
  언어도 섞지 않는다 (aggregate.py 와 같은 규칙).
- **실행 하나짜리 입력에는 폭을 내지 않는다.** 표본 1개로 폭을 적으면 0 이 나오는데,
  그건 "안 흔들렸다"가 아니라 "재지 않았다"다.
- **캐시 수치는 실행 사이 비교에만 쓴다.** 반복 구조가 캐시 적중을 만들어 내므로
  (같은 과제를 연달아 부르면 첫 회차가 쓰고 나머지가 읽는다) 반복 횟수가 다른 실행
  사이에서는 캐시 수치를 비교할 수 없다. 반복 횟수가 다르면 그 사실을 적고 비교를
  거부한다.
- 값을 못 내는 칸은 빈칸이 아니라 **왜 못 내는지**를 적는다.
"""

from __future__ import annotations

import argparse
import math
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

from ..harness.record import RunRecord, read_many
from .aggregate import NON_QUALITY_JUDGES

# 정규분포 95% 양측 계수. 표본이 작을 때 이 값이 낙관적이라는 점은 리포트에 적는다.
Z95 = 1.959964

# 스튜던트 t 의 양측 95% 분위수. 실행 여섯 개로 구간을 낼 때 정규 근사(1.96)를 쓰면
# 구간이 실제보다 좁게 나오고, 좁은 구간은 「0 을 안 건넌다」는 결론을 거저 만들어 준다.
# 표에 없는 자유도는 **표에 있는 더 작은 자유도의 값**을 쓴다 — t 는 자유도가 커질수록
# 작아지므로 그쪽이 넓은 쪽, 즉 안전한 쪽이다.
T95 = {
    1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
    8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145,
    15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
    25: 2.060, 30: 2.042,
}

# 맞댐의 기준이 되는 옵션. 무압축 기준선이 다른 옵션의 분모다.
PAIR_BASELINE = "A"


def _t95(df: int) -> float | None:
    """자유도 df 의 양측 95% t 계수. 없으면 None (구간을 만들지 않는다)."""
    if df < 1:
        return None
    if df in T95:
        return T95[df]
    below = [k for k in T95 if k < df]
    if not below:
        return None
    return T95[max(below)]

# 흔들림을 보는 축. aggregate.py 의 셀 축에 **태스크 계열**을 더했다 — 판정기가 다른
# 계열의 통과율을 한 칸에서 섞으면 폭이 아니라 잡탕이 나온다.
CELL_DIMENSIONS = ("option", "lang", "model", "harness", "billing_mode", "task_family")

# 같은 판정기를 쓰는 계열끼리만 묶는다. 이 묶음은 「위치를 묻는 태스크」 하나뿐이고,
# 생성된 테스트를 돌리는 계열은 자가 달라 여기 들어가지 않는다.
JUDGE_GROUPS = {
    "위치 판정 계열": ("code_review", "debugging"),
}


def _fmt_int(value: float | None, digits: int = 0) -> str:
    return "n/a" if value is None else f"{value:,.{digits}f}"


def _fmt_pct(value: float | None, digits: int = 1) -> str:
    return "n/a" if value is None else f"{value * 100:.{digits}f}%"


def _fmt_usd(value: float | None) -> str:
    return "n/a" if value is None else f"${value:.6f}"


def _sd(values: Sequence[float]) -> float | None:
    """표본 표준편차. 값이 둘 미만이면 None — 0 으로 적으면 안 흔들린 것처럼 보인다."""
    return statistics.stdev(values) if len(values) >= 2 else None


@dataclass
class RunSlice:
    """한 실행(`run_id`) 안에서 한 셀이 만든 값."""

    run_id: str
    run_ts: str
    n: int = 0
    quality_n: int = 0
    passes: int = 0
    # 통과 1건당 비용의 분자. 품질 집계에 들어간 레코드의 비용만 모은다.
    quality_cost: float = 0.0
    quality_cost_known: int = 0
    in_tokens: int = 0
    out_tokens: list[int] = field(default_factory=list)
    cached_tokens: int = 0
    cached_reported: int = 0
    # 과제 단위 흔들림(3/3 이 1/3 로 떨어지는 것)을 보려면 실행 안에서도 태스크를 가른다.
    task_passes: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    task_reps: dict[str, int] = field(default_factory=lambda: defaultdict(int))

    @property
    def pass_rate(self) -> float | None:
        return None if self.quality_n == 0 else self.passes / self.quality_n

    @property
    def cost_known(self) -> bool:
        return self.quality_n > 0 and self.quality_cost_known == self.quality_n

    @property
    def cost_per_attempt(self) -> float | None:
        """분자 쪽. 통과 여부와 무관하게 그 실행이 쓴 돈을 시도 수로 나눈 값."""
        return self.quality_cost / self.quality_n if self.cost_known else None

    @property
    def cost_per_passed(self) -> float | None:
        if not self.cost_known or self.passes == 0:
            return None
        return self.quality_cost / self.passes

    @property
    def out_tokens_mean(self) -> float | None:
        return statistics.fmean(self.out_tokens) if self.out_tokens else None


@dataclass
class Series:
    """한 셀을 여러 실행에 걸쳐 본 것. 여기서 폭이 나온다."""

    key: tuple[str, ...]
    label_dims: tuple[str, ...]
    runs: dict[str, RunSlice] = field(default_factory=dict)
    # 태스크별 입력 토큰. 흔들리면 안 되는 값이라 흔들렸는지만 본다.
    input_tokens_seen: dict[str, set[int]] = field(default_factory=lambda: defaultdict(set))

    # --- 실행 목록 -------------------------------------------------------
    @property
    def ordered(self) -> list[RunSlice]:
        return sorted(self.runs.values(), key=lambda s: (s.run_ts, s.run_id))

    @property
    def k(self) -> int:
        return len(self.runs)

    # --- 통과 수 ---------------------------------------------------------
    @property
    def pass_counts(self) -> list[int]:
        return [s.passes for s in self.ordered]

    @property
    def quality_ns(self) -> list[int]:
        return [s.quality_n for s in self.ordered]

    @property
    def balanced(self) -> bool:
        """실행마다 판정 표본 수가 같은가. 다르면 통과 '수'의 폭은 비교가 안 된다."""
        return len(set(self.quality_ns)) == 1

    @property
    def observed_sd(self) -> float | None:
        return _sd([float(x) for x in self.pass_counts])

    # --- 호출 단위 독립성이 예측하는 폭 -----------------------------------
    def task_stats(self) -> dict[str, tuple[int, int]]:
        """태스크 → (전체 통과 수, 전체 반복 수). 실행 전부를 합친 값."""
        total: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for s in self.runs.values():
            for task_id, reps in s.task_reps.items():
                total[task_id][0] += s.task_passes.get(task_id, 0)
                total[task_id][1] += reps
        return {t: (v[0], v[1]) for t, v in total.items()}

    @property
    def reps_per_run(self) -> dict[str, int] | None:
        """태스크별 실행당 반복 수. 실행마다 다르면 None — 기대 폭을 만들지 않는다."""
        per_task: dict[str, set[int]] = defaultdict(set)
        for s in self.runs.values():
            for task_id, reps in s.task_reps.items():
                per_task[task_id].add(reps)
        if any(len(v) != 1 for v in per_task.values()):
            return None
        return {t: next(iter(v)) for t, v in per_task.items()}

    @property
    def expected_sd(self) -> float | None:
        """실행 하나의 통과 '수'가, 호출이 서로 독립일 때 가질 표준편차.

        태스크마다 통과 확률이 다르므로 이항분포 하나가 아니라 태스크별 이항의
        합이다. 확률은 이 데이터에서 뽑은 값이라 살짝 낮게 잡히는 쪽으로 치우친다 —
        그래서 관측이 기대보다 조금 넓게 나오는 것 자체는 근거가 되지 않는다.
        """
        reps = self.reps_per_run
        if reps is None:
            return None
        var = 0.0
        for task_id, (passes, total) in self.task_stats().items():
            if total == 0:
                continue
            p = passes / total
            var += reps[task_id] * p * (1.0 - p)
        return math.sqrt(var)

    @property
    def dispersion(self) -> float | None:
        """관측 폭 ÷ 기대 폭. 1 근처면 호출 단위 무작위성으로 설명된다."""
        obs, exp = self.observed_sd, self.expected_sd
        if obs is None or exp is None or exp <= 0:
            return None
        return obs / exp

    # --- 반복을 몇 번 하면 되는가 -----------------------------------------
    @property
    def _p_sum(self) -> float | None:
        """Σ p(1−p). 반복 횟수에 따른 정밀도를 계산하는 재료."""
        stats = self.task_stats()
        if not stats or any(total == 0 for _, total in stats.values()):
            return None
        return sum((p := passes / total) * (1.0 - p) for passes, total in stats.values())

    def reps_needed(self, half_width: float) -> int | None:
        """통과율의 95% 반폭을 `half_width` 이하로 만드는 **태스크당 반복 수**.

        태스크 수가 고정이라는 전제다. 태스크를 늘리는 것도 같은 효과가 있으나
        그건 다른 태스크를 재는 일이라 여기서 대체재로 적지 않는다.
        """
        s = self._p_sum
        if s is None:
            return None
        t = len(self.task_stats())
        if t == 0:
            return None
        if s == 0:
            return 1
        return math.ceil((Z95 ** 2) * s / ((t ** 2) * (half_width ** 2)))

    def half_width_at(self, reps: int) -> float | None:
        s = self._p_sum
        t = len(self.task_stats())
        if s is None or t == 0 or reps <= 0:
            return None
        return Z95 * math.sqrt(s / reps) / t

    # --- 비용 -------------------------------------------------------------
    def _spread(self, values: list[float]) -> tuple[float, float, float | None] | None:
        """(최소, 최대, 중앙값 대비 폭). 값이 둘 미만이면 None."""
        vals = [v for v in values if v is not None]
        if len(vals) < 2:
            return None
        lo, hi = min(vals), max(vals)
        med = statistics.median(vals)
        return lo, hi, (hi - lo) / med if med else None

    @property
    def cost_per_passed_runs(self) -> list[float | None]:
        return [s.cost_per_passed for s in self.ordered]

    @property
    def cost_per_attempt_runs(self) -> list[float | None]:
        return [s.cost_per_attempt for s in self.ordered]

    @property
    def pass_rate_runs(self) -> list[float | None]:
        return [s.pass_rate for s in self.ordered]

    @property
    def cost_per_passed_spread(self):
        return self._spread([v for v in self.cost_per_passed_runs if v is not None])

    @property
    def cost_per_attempt_spread(self):
        return self._spread([v for v in self.cost_per_attempt_runs if v is not None])

    @property
    def pass_rate_spread(self):
        return self._spread([v for v in self.pass_rate_runs if v is not None])

    @property
    def cost_undefined_runs(self) -> int:
        """통과 0건이라 통과 1건당 비용을 못 내는 실행 수."""
        return sum(1 for s in self.ordered if s.cost_known and s.passes == 0)

    # --- 부수 지표 ---------------------------------------------------------
    @property
    def out_token_runs(self) -> list[float | None]:
        return [s.out_tokens_mean for s in self.ordered]

    @property
    def out_token_cv(self) -> float | None:
        """레코드 단위 출력 토큰의 변동계수. 비용 분자를 흔드는 쪽이다."""
        vals = [float(x) for s in self.runs.values() for x in s.out_tokens]
        if len(vals) < 2:
            return None
        mean = statistics.fmean(vals)
        sd = statistics.stdev(vals)
        return sd / mean if mean else None

    @property
    def input_moved(self) -> list[str]:
        """입력 토큰이 실행 사이에 움직인 태스크. 있으면 안 되는 값이다."""
        return sorted(t for t, seen in self.input_tokens_seen.items() if len(seen) > 1)

    @property
    def cached_total(self) -> int:
        return sum(s.cached_tokens for s in self.runs.values())

    @property
    def cache_reported(self) -> bool:
        return any(s.cached_reported for s in self.runs.values())


def _series_key(record: RunRecord, dims: Sequence[str]) -> tuple[str, ...]:
    return tuple(str(getattr(record, d)) for d in dims)


def build(
    records: Iterable[RunRecord],
    dims: Sequence[str] = CELL_DIMENSIONS,
    families: Sequence[str] | None = None,
) -> dict[tuple[str, ...], Series]:
    """레코드를 셀 × 실행으로 접는다.

    `families` 를 주면 그 계열만 본다 — 판정기가 같은 계열끼리 묶을 때 쓴다.
    """
    out: dict[tuple[str, ...], Series] = {}
    for r in records:
        if not r.is_usable:
            continue
        if (r.judge or {}).get("name") in NON_QUALITY_JUDGES:
            continue
        if families is not None and r.task_family not in families:
            continue
        key = _series_key(r, dims)
        series = out.setdefault(key, Series(key=key, label_dims=tuple(dims)))
        slice_ = series.runs.get(r.run_id)
        if slice_ is None:
            slice_ = RunSlice(run_id=r.run_id, run_ts=r.run_ts)
            series.runs[r.run_id] = slice_
        slice_.n += 1
        slice_.quality_n += 1
        slice_.passes += int(bool(r.passed))
        slice_.task_reps[r.task_id] += 1
        slice_.task_passes[r.task_id] += int(bool(r.passed))
        if r.est_cost_usd is not None:
            slice_.quality_cost += r.est_cost_usd
            slice_.quality_cost_known += 1
        slice_.in_tokens += r.billable_input_tokens or 0
        if r.billable_output_tokens is not None:
            slice_.out_tokens.append(r.billable_output_tokens)
        if r.cached_tokens_source != "not_reported" and r.cached_tokens is not None:
            slice_.cached_reported += 1
            slice_.cached_tokens += r.cached_tokens
        if r.billable_input_tokens is not None:
            series.input_tokens_seen[r.task_id].add(r.billable_input_tokens)
    return out


# ---------------------------------------------------------------------------
# 옵션 맞댐 — 같은 실행 안에서 빼기
# ---------------------------------------------------------------------------

@dataclass
class OptionPair:
    """기준선과 다른 옵션을 **같은 실행 안에서** 맞대 본 것.

    셀별 폭을 둘 늘어놓고 겹치는지 눈으로 보는 것보다 좁게 판정된다. 같은 실행 안에서
    빼면 그날 두 옵션에 공통으로 걸린 흔들림이 상쇄되기 때문이다. 옵션을 고르는 질문은
    「각 옵션의 값이 얼마나 흔들리는가」가 아니라 **「둘의 차이가 흔들림보다 큰가」**라서
    이 축이 필요하다.
    """

    context: tuple[str, ...]
    base_label: str
    arm_label: str
    base_option: str
    arm_option: str
    cross_model: bool
    runs: list[str] = field(default_factory=list)
    rate_diff: list[float] = field(default_factory=list)
    cost_rel_diff: list[float] = field(default_factory=list)
    cost_abs_diff: list[float] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)

    @staticmethod
    def _interval(values: list[float]) -> tuple[float, float, float] | None:
        """(평균, 아래, 위). 값이 둘 미만이거나 t 계수가 없으면 None."""
        if len(values) < 2:
            return None
        mean = statistics.fmean(values)
        sd = statistics.stdev(values)
        t = _t95(len(values) - 1)
        if t is None:
            return None
        half = t * sd / math.sqrt(len(values))
        return mean, mean - half, mean + half

    @property
    def rate_interval(self):
        return self._interval(self.rate_diff)

    @property
    def cost_interval(self):
        return self._interval(self.cost_rel_diff)

    @property
    def cost_crosses_zero(self) -> bool | None:
        """통과 1건당 비용 차이의 구간이 0 을 건너는가.

        건너면 **이 표본으로는 두 옵션의 우열을 말할 수 없다.** 건너지 않는 것은
        「이 표본에서 방향이 일관됐다」까지이고 그 이상이 아니다.
        """
        iv = self.cost_interval
        if iv is None:
            return None
        _, lo, hi = iv
        return lo <= 0.0 <= hi


def pair_options(
    series_map: dict[tuple[str, ...], Series],
    dims: Sequence[str] = CELL_DIMENSIONS,
    baseline: str = PAIR_BASELINE,
) -> list[OptionPair]:
    """옵션·모델을 뺀 나머지 축이 같은 셀끼리 맞댄다.

    맞댐은 **같은 `run_id` 안에서만** 성립한다. 한쪽이라도 통과 0 건이면 그 실행 쌍은
    버리고 몇 개를 왜 버렸는지 남긴다 — 통과가 0 인 실행만 골라 빠지면 남은 쌍이
    유리한 쪽으로 치우친다.
    """
    idx = {d: i for i, d in enumerate(dims)}
    if "option" not in idx:
        return []
    ctx_idx = [i for d, i in idx.items() if d not in ("option", "model")]
    ctx_idx.sort()

    by_ctx: dict[tuple[str, ...], list[Series]] = defaultdict(list)
    for key, series in series_map.items():
        by_ctx[tuple(key[i] for i in ctx_idx)].append(series)

    pairs: list[OptionPair] = []
    for ctx, group in sorted(by_ctx.items()):
        bases = [s for s in group if s.key[idx["option"]] == baseline]
        if len(bases) != 1:
            # 기준선이 없거나 둘 이상(모델이 갈린다)이면 무엇을 분모로 삼을지가
            # 정해지지 않는다. 골라잡지 않고 맞대지 않는다.
            continue
        base = bases[0]
        for arm in sorted(group, key=lambda s: s.key):
            if arm is base:
                continue
            pair = OptionPair(
                context=ctx,
                base_label=_label(base),
                arm_label=_label(arm),
                base_option=base.key[idx["option"]],
                arm_option=arm.key[idx["option"]],
                cross_model=("model" in idx
                             and base.key[idx["model"]] != arm.key[idx["model"]]),
            )
            for run_id in sorted(set(base.runs) & set(arm.runs),
                                 key=lambda r: (base.runs[r].run_ts, r)):
                b, a = base.runs[run_id], arm.runs[run_id]
                if b.pass_rate is None or a.pass_rate is None:
                    pair.dropped.append(run_id)
                    continue
                bc, ac = b.cost_per_passed, a.cost_per_passed
                if bc is None or ac is None or bc == 0:
                    pair.dropped.append(run_id)
                    continue
                pair.runs.append(run_id)
                pair.rate_diff.append(a.pass_rate - b.pass_rate)
                pair.cost_abs_diff.append(ac - bc)
                pair.cost_rel_diff.append((ac - bc) / bc)
            if pair.runs or pair.dropped:
                pairs.append(pair)
    return pairs


# ---------------------------------------------------------------------------
# 마크다운
# ---------------------------------------------------------------------------

def _label(series: Series) -> str:
    return "/".join(series.key)


def _run_header(records: list[RunRecord]) -> list[str]:
    runs: dict[str, dict] = {}
    for r in records:
        info = runs.setdefault(r.run_id, {"ts": r.run_ts, "n": 0, "options": set(),
                                          "models": set(), "families": set()})
        info["n"] += 1
        info["options"].add(r.option)
        info["models"].add(r.model)
        if r.task_family:
            info["families"].add(r.task_family)
    lines = ["| 회차 | `run_id` | 실행 시각 | 레코드 | 옵션 | 모델 |",
             "|---:|---|---|---:|---|---|"]
    for i, (run_id, info) in enumerate(sorted(runs.items(), key=lambda kv: kv[1]["ts"]), 1):
        lines.append(
            f"| {i} | `{run_id}` | {info['ts']} | {info['n']} | "
            f"{', '.join(sorted(info['options']))} | "
            f"{', '.join(sorted(info['models']))} |"
        )
    return lines


def _spread_cell(spread, fmt) -> str:
    if spread is None:
        return "n/a (실행 1개)"
    lo, hi, rel = spread
    rel_s = "n/a" if rel is None else f"{rel * 100:.1f}%"
    return f"{fmt(lo)} ~ {fmt(hi)} ({rel_s})"


def _rate_spread_cell(spread) -> str:
    """통과율은 상대 폭만 적으면 0 근처에서 터진다. 절대 폭을 함께 적는다."""
    if spread is None:
        return "n/a (실행 1개)"
    lo, hi, rel = spread
    rel_s = "n/a" if rel is None else f"상대 {rel * 100:.1f}%"
    return f"{_fmt_pct(lo)} ~ {_fmt_pct(hi)} (Δ{(hi - lo) * 100:.1f}%p, {rel_s})"


def render_pass_table(series_map: dict[tuple[str, ...], Series]) -> list[str]:
    lines = [
        "| 셀 | 실행 | 판정 n/회 | 회차별 통과 수 | 통과율 폭 | 관측 표준편차 | 기대 표준편차 | 관측÷기대 |",
        "|---|---:|---:|---|---|---:|---:|---:|",
    ]
    for key in sorted(series_map):
        s = series_map[key]
        counts = " · ".join(str(x) for x in s.pass_counts)
        qn = s.quality_ns[0] if s.balanced else "불균등"
        rate = s.pass_rate_spread
        rate_s = "n/a (실행 1개)" if rate is None else f"{_fmt_pct(rate[0])} ~ {_fmt_pct(rate[1])}"
        obs = s.observed_sd
        exp = s.expected_sd
        disp = s.dispersion
        lines.append(
            f"| `{_label(s)}` | {s.k} | {qn} | {counts} | {rate_s} | "
            f"{'n/a' if obs is None else f'{obs:.2f}'} | "
            f"{'n/a' if exp is None else f'{exp:.2f}'} | "
            f"{'n/a' if disp is None else f'{disp:.2f}'} |"
        )
    return lines


def render_cost_table(series_map: dict[tuple[str, ...], Series]) -> list[str]:
    lines = [
        "| 셀 | 통과 1건당 비용 (폭) | 분자 — 시도 1건당 비용 (폭) | 분모 — 통과율 (폭) | 출력 토큰 변동계수 |",
        "|---|---|---|---|---:|",
    ]
    for key in sorted(series_map):
        s = series_map[key]
        if s.cost_undefined_runs:
            cpp = f"n/a (통과 0건인 실행 {s.cost_undefined_runs}/{s.k})"
        else:
            cpp = _spread_cell(s.cost_per_passed_spread, _fmt_usd)
        cv = s.out_token_cv
        lines.append(
            f"| `{_label(s)}` | {cpp} | "
            f"{_spread_cell(s.cost_per_attempt_spread, _fmt_usd)} | "
            f"{_rate_spread_cell(s.pass_rate_spread)} | "
            f"{'n/a' if cv is None else f'{cv * 100:.1f}%'} |"
        )
    return lines


def render_task_table(series_map: dict[tuple[str, ...], Series]) -> list[str]:
    lines = ["| 셀 | 태스크 | 회차별 통과 | 합계 | 상태 |", "|---|---|---|---:|---|"]
    for key in sorted(series_map):
        s = series_map[key]
        stats = s.task_stats()
        for task_id in sorted(stats):
            passes, total = stats[task_id]
            per_run = []
            for run in s.ordered:
                reps = run.task_reps.get(task_id, 0)
                per_run.append(f"{run.task_passes.get(task_id, 0)}/{reps}" if reps else "—")
            if passes == 0:
                state = "항상 실패"
            elif passes == total:
                state = "항상 통과"
            else:
                state = "**갈림**"
            lines.append(
                f"| `{_label(s)}` | `{task_id}` | {' '.join(per_run)} | "
                f"{passes}/{total} | {state} |"
            )
    return lines


def render_precision_table(series_map: dict[tuple[str, ...], Series]) -> list[str]:
    lines = [
        "| 셀 | 태스크 | 지금 반복(회차×반복) | 지금 95% 반폭 | ±5%p 에 필요한 반복 | ±10%p 에 필요한 반복 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key in sorted(series_map):
        s = series_map[key]
        stats = s.task_stats()
        if not stats:
            continue
        total_reps = max(total for _, total in stats.values())
        hw = s.half_width_at(total_reps)
        degenerate = s._p_sum == 0
        if degenerate:
            # 이 표본에서 모든 회차가 같은 답을 냈다. 반복을 늘릴 필요가 없다는 뜻이
            # 아니라 **폭을 추정할 재료가 없다**는 뜻이라 숫자를 적지 않는다.
            n5 = n10 = None
            note = " (이 표본에서 전부 같은 값)"
        else:
            n5, n10 = s.reps_needed(0.05), s.reps_needed(0.10)
            note = ""
        lines.append(
            f"| `{_label(s)}` | {len(stats)} | {total_reps} | "
            f"{'n/a' if hw is None else f'±{hw * 100:.1f}%p'}{note} | "
            f"{'n/a' if n5 is None else n5} | {'n/a' if n10 is None else n10} |"
        )
    return lines


def _pair_cell(iv, unit: str) -> str:
    if iv is None:
        return "n/a"
    mean, lo, hi = iv
    if unit == "%p":
        return f"{mean * 100:+.1f}%p [{lo * 100:+.1f}, {hi * 100:+.1f}]"
    return f"{mean * 100:+.1f}% [{lo * 100:+.1f}, {hi * 100:+.1f}]"


def render_pair_table(pairs: list[OptionPair]) -> list[str]:
    lines = [
        "| 맞댐 | 실행 쌍 | 통과율 차이 | 통과 1건당 비용 차이 | 이 표본에서 |",
        "|---|---:|---:|---:|---|",
    ]
    for p in pairs:
        crosses = p.cost_crosses_zero
        if crosses is None:
            verdict = "구간을 못 만든다 (쌍이 둘 미만)"
        elif crosses:
            verdict = "**0 을 건넌다 — 우열을 말할 수 없다**"
        else:
            verdict = "0 을 건너지 않는다 — 방향이 일관된다"
        pairs_note = str(len(p.runs))
        if p.dropped:
            pairs_note += f" (버림 {len(p.dropped)})"
        label = f"`{p.arm_label}` − `{p.base_label}`"
        if p.cross_model:
            # 구간이 좁든 넓든 붙는 표시다. 모델이 다른 통과율은 판정 기준을 확인하기
            # 전까지 인용하지 않는다는 제약이 구간의 넓이와 무관하기 때문이다.
            label += " **(모델이 달라 통과율 축이 걸린다)**"
        lines.append(
            f"| {label} | {pairs_note} | {_pair_cell(p.rate_interval, '%p')} | "
            f"{_pair_cell(p.cost_interval, '%')} | {verdict} |"
        )
    if any(p.cross_model for p in pairs):
        lines += [
            "",
            "**모델이 다른 맞댐은 통과율 축이 걸려 있다.** 통과 1건당 비용의 분모가",
            "통과 수인데, 모델이 다른 옵션 사이의 통과율은 판정 기준을 확인하기 전까지",
            "인용하지 않기로 되어 있다. 여기 적은 값은 **분모에 그 제약을 그대로 안고**",
            "있으므로 비용 쪽 구간만 떼어 인용할 수 없다.",
        ]
    return lines


def render_markdown(records: list[RunRecord], sources: list[str], title: str) -> str:
    per_cell = build(records)
    lines: list[str] = [f"# {title}", ""]

    usable = [r for r in records if r.is_usable]
    dropped = len(records) - len(usable)
    run_ids = {r.run_id for r in usable}
    tokenizers = sorted({r.tokenizer for r in usable})

    lines += [
        "> **초안.** 같은 조건을 여러 번 돌려 결과가 얼마나 움직이는지를 잰 기록이다.",
        "",
        "| | |",
        "|---|---|",
        f"| 입력 | {', '.join(sources)} |",
        f"| 실행 수 | {len(run_ids)} |",
        f"| 레코드 | {len(usable)} 집계 / {len(records)} 기록"
        + (f" (제외 {dropped}건)" if dropped else "") + " |",
        f"| tokenizer | {', '.join(tokenizers)} |",
        "",
        "## 1. 어떤 실행을 읽었는가",
        "",
    ]
    lines += _run_header(usable)

    if len(run_ids) < 2:
        lines += [
            "",
            "**실행이 하나뿐이라 흔들림 폭을 내지 않는다.** 표본 1개의 폭은 0 인데 그건",
            "「안 흔들렸다」가 아니라 「재지 않았다」다.",
            "",
        ]
        return "\n".join(lines)

    lines += [
        "",
        "## 2. 통과 수는 얼마나 움직이는가",
        "",
        "> `기대 표준편차` 는 **호출이 서로 독립일 때** 실행 하나의 통과 수가 가질",
        "> 표준편차다. 태스크마다 통과 확률이 다르므로 이항분포 하나가 아니라 태스크별",
        "> 이항의 합으로 계산한다. `관측÷기대` 가 1 근처면 흔들림이 호출 단위",
        "> 무작위성으로 설명되고 **반복을 늘려 좁힐 수 있다.** 뚜렷하게 크면 실행 단위",
        "> 요인이 따로 있다는 뜻이고 반복으로는 안 좁혀진다.",
        "",
    ]
    lines += render_pass_table(per_cell)

    lines += [
        "",
        "## 3. 통과 1건당 비용은 얼마나 움직이는가",
        "",
        "> 1차 지표다. 분자(그 실행이 쓴 비용 전부)와 분모(통과 수)가 **둘 다** 움직이는",
        "> 비율이라 어느 쪽이 흔드는지를 쪼개서 적는다. 괄호 안은 중앙값 대비 폭이다.",
        "> 통과가 0 건인 실행이 하나라도 있으면 그 셀의 값은 정의되지 않는다 —",
        "> 0 으로 적지 않는다.",
        "",
    ]
    lines += render_cost_table(per_cell)

    lines += [
        "",
        "## 4. 과제 단위로는 어떻게 갈리는가",
        "",
        "> 실행 전체의 통과율이 비슷해도 과제 단위로는 크게 갈릴 수 있다.",
        "> `갈림` 은 그 태스크가 전부 통과도 전부 실패도 아니었다는 뜻이다.",
        "",
    ]
    lines += render_task_table(per_cell)

    lines += [
        "",
        "## 5. 반복을 몇 번 해야 인용할 수 있는가",
        "",
        "> 위 2절의 기대 폭 계산을 뒤집은 것이다. **호출이 서로 독립이라는 전제에서만**",
        "> 성립하며, 2절의 `관측÷기대` 가 1 근처가 아니면 이 표는 낙관적이다.",
        "> 태스크 수를 고정한 채 반복만 늘렸을 때의 값이다.",
        "",
    ]
    lines += render_precision_table(per_cell)

    # --- 옵션 맞댐 -------------------------------------------------------
    pairs = pair_options(per_cell)
    if pairs:
        lines += [
            "",
            "## 6. 옵션 사이의 차이는 흔들림보다 큰가",
            "",
            "> 앞의 절들은 각 칸이 **혼자서** 얼마나 흔들리는지를 냈다. 옵션을 고르는",
            "> 질문은 그게 아니라 **둘의 차이가 그 흔들림보다 큰가**다. 그래서 실행마다",
            "> 같은 회차 안에서 기준선을 빼고, 그 차이 자체의 95% 구간을 낸다. 같은 실행",
            "> 안에서 빼면 그날 두 옵션에 공통으로 걸린 흔들림이 상쇄되므로 두 칸의 폭을",
            "> 늘어놓고 겹치는지 보는 것보다 좁게 판정된다.",
            ">",
            "> **구간이 0 을 건너면 이 표본으로는 우열을 말할 수 없다.** 건너지 않는 것은",
            "> 「이 표본에서 방향이 일관됐다」까지이고 그 이상이 아니다 — 표본은 실행",
            f"> {len({r for p in pairs for r in p.runs})} 개이고 t 분포로 낸 구간이다.",
            "",
        ]
        lines += render_pair_table(pairs)
        dropped = sum(len(p.dropped) for p in pairs)
        if dropped:
            lines += [
                "",
                f"**버린 실행 쌍이 {dropped} 개다.** 한쪽 옵션의 통과가 0 건이라 통과 1건당",
                "비용이 정의되지 않는 실행이다. 0 으로 채우지 않고 뺐는데, **빠진 쪽이 무작위가",
                "아니라 통과가 나쁜 쪽**이므로 남은 쌍은 그만큼 유리하게 치우쳐 있다.",
            ]

    # --- 같은 판정기끼리 묶은 표 ---------------------------------------
    for group_name, families in JUDGE_GROUPS.items():
        grouped = build(
            usable,
            dims=("option", "lang", "model", "harness", "billing_mode"),
            families=families,
        )
        if not grouped:
            continue
        lines += [
            "",
            f"## 7. {group_name} 합산 — 판정기가 같은 계열끼리만",
            "",
            f"> {' · '.join(f'`{f}`' for f in families)} 는 같은 판정기를 쓴다. 그 둘만",
            "> 묶어 표본을 키운 값이다. **언어는 그대로 가른다** — 이 벤치마크의 보고",
            "> 단위가 (옵션, 언어) 이상이기 때문이다. 자가 다른 계열은 여기 들어가지 않는다.",
            "",
        ]
        lines += render_pass_table(grouped)
        lines += ["", "통과 1건당 비용 쪽:", ""]
        lines += render_cost_table(grouped)
        lines += ["", "반복 횟수 쪽:", ""]
        lines += render_precision_table(grouped)
        grouped_pairs = pair_options(
            grouped, dims=("option", "lang", "model", "harness", "billing_mode")
        )
        if grouped_pairs:
            lines += ["", "옵션 맞댐 쪽:", ""]
            lines += render_pair_table(grouped_pairs)

    # --- 확인 항목 -------------------------------------------------------
    notes: list[str] = []
    moved = {k: v.input_moved for k, v in per_cell.items() if v.input_moved}
    if moved:
        notes.append(
            "- **입력 토큰이 실행 사이에 움직였다.** 같은 태스크·같은 조건이면 움직이면 "
            "안 되는 값이다: "
            + ", ".join(f"`{'/'.join(k)}` → {', '.join(v)}" for k, v in sorted(moved.items()))
        )
    else:
        notes.append(
            "- **입력 토큰은 실행 사이에 하나도 움직이지 않았다.** 흔들리는 것은 출력 쪽이다."
        )

    rep_shapes = {
        tuple(sorted(set(s.quality_ns))) for s in per_cell.values()
    }
    if any(len(shape) > 1 for shape in rep_shapes):
        notes.append(
            "- **실행마다 판정 표본 수가 다른 셀이 있다.** 통과 '수'의 폭을 그대로 "
            "비교할 수 없어 해당 칸을 `불균등` 으로 적었다."
        )

    cache_cells = [s for s in per_cell.values() if s.cache_reported]
    if cache_cells:
        notes.append(
            "- **캐시 수치는 반복 구조가 만들어 낸다.** 같은 과제를 연달아 부르면 첫 "
            "회차가 쓰고 나머지가 읽는다. 이 실행들은 실행당 반복 수가 같으므로 실행 "
            "사이 비교는 성립하지만, 반복 횟수가 다른 실행과는 캐시 수치를 비교할 수 없다."
        )

    notes.append(
        "- **95% 반폭은 정규 근사다.** 통과율이 0 이나 1 에 붙은 셀에서는 낙관적이고, "
        "그런 셀은 애초에 폭이 0 으로 나온다 — 그 0 은 「이 표본에서 안 갈렸다」이지 "
        "「갈릴 수 없다」가 아니다."
    )
    notes.append(
        "- **기대 폭의 확률을 이 데이터에서 뽑았다.** 그만큼 기대 폭이 낮게 잡히는 "
        "쪽으로 치우치므로, `관측÷기대` 가 1 을 조금 넘는 것은 실행 단위 요인의 근거가 "
        "되지 않는다."
    )

    lines += ["", "## 확인 항목", "", *notes, ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m src.report.variance",
        description="같은 조건 재실행의 흔들림 폭 집계",
    )
    p.add_argument("inputs", nargs="+", help="results/*.jsonl")
    p.add_argument("-o", "--out", default=None, help="마크다운 출력 경로 (기본 stdout)")
    p.add_argument("--title", default="재실행 흔들림 폭 (초안)")
    args = p.parse_args(argv)

    paths = [Path(x) for x in args.inputs]
    missing = [str(x) for x in paths if not x.exists()]
    if missing:
        print(f"[variance] 입력 없음: {', '.join(missing)}", file=sys.stderr)
        return 2

    records = read_many(paths)
    markdown = render_markdown(records, [p.name for p in paths], args.title)

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown + "\n", encoding="utf-8")
        print(f"[variance] {out}", file=sys.stderr)
    else:
        print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
