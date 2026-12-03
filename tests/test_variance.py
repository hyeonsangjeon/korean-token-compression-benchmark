"""흔들림 집계기 시험.

여기서 잘못되면 **그럴듯한 숫자가 문서에 실린다.** 통과율 표는 사람이 원본을 보고
검산할 수 있지만 기대 폭·과산포·필요 반복 수는 못 한다. 그래서 손으로 계산할 수 있는
작은 표본을 만들어 값을 못 박는다.
"""

from __future__ import annotations

import math

import pytest

from src.harness.record import RunRecord
from src.report import variance


def rec(
    run_id: str,
    task_id: str,
    passed: bool,
    *,
    option: str = "A",
    lang: str = "en",
    model: str = "m1",
    family: str = "debugging",
    cost: float | None = 0.001,
    in_tok: int = 1000,
    out_tok: int = 200,
    judge: str = "locations",
    ts: str | None = None,
) -> RunRecord:
    return RunRecord(
        run_id=run_id,
        run_ts=ts or f"2026-08-29T00:00:00Z/{run_id}",
        task_id=task_id,
        option=option,
        lang=lang,
        model=model,
        tokenizer="unverified",
        bytes_in=1234,
        billable_input_tokens=in_tok,
        billable_output_tokens=out_tok,
        cached_tokens=0,
        cached_tokens_source="reported",
        passed=passed,
        latency_ms=100.0,
        est_cost_usd=cost,
        task_family=family,
        judge={"name": judge},
    )


def series_of(records):
    built = variance.build(records)
    assert len(built) == 1, built.keys()
    return next(iter(built.values()))


# ---------------------------------------------------------------------------
# 접기
# ---------------------------------------------------------------------------

def test_always_pass_는_통과율_집계에_안_들어간다():
    """토큰 계측 전용 fixture 가 통과율을 100% 로 만들면 안 된다."""
    built = variance.build([
        rec("r1", "t1", True),
        rec("r1", "tok_only", True, judge="always_pass"),
    ])
    s = next(iter(built.values()))
    assert s.runs["r1"].quality_n == 1


def test_계열이_다르면_다른_칸이다():
    """판정기가 다르면 같은 자로 잰 값이 아니라 한 칸에 못 넣는다."""
    built = variance.build([
        rec("r1", "t1", True, family="debugging"),
        rec("r1", "t2", True, family="test_generation"),
    ])
    assert len(built) == 2


def test_언어가_다르면_다른_칸이다():
    built = variance.build([rec("r1", "t1", True, lang="en"),
                            rec("r1", "t1k", True, lang="ko")])
    assert len(built) == 2


# ---------------------------------------------------------------------------
# 폭
# ---------------------------------------------------------------------------

def test_실행이_하나면_폭을_안_낸다():
    """표본 1개의 폭은 0 이 아니라 '재지 않았다' 다."""
    s = series_of([rec("r1", "t1", True), rec("r1", "t2", False)])
    assert s.k == 1
    assert s.observed_sd is None
    assert s.pass_rate_spread is None
    assert s.cost_per_passed_spread is None


def test_관측_표준편차는_회차별_통과_수의_표본_표준편차다():
    # 회차별 통과 수 2 · 1 → 표본 표준편차 sqrt(0.5)
    records = [
        rec("r1", "t1", True), rec("r1", "t2", True), rec("r1", "t3", False),
        rec("r2", "t1", True), rec("r2", "t2", False), rec("r2", "t3", False),
    ]
    s = series_of(records)
    assert s.pass_counts == [2, 1]
    assert s.observed_sd == pytest.approx(math.sqrt(0.5))


def test_기대_표준편차는_태스크별_이항의_합이다():
    """태스크마다 통과 확률이 다르므로 이항분포 하나로 계산하면 안 된다."""
    # t1 은 2/2 (p=1, 분산 0), t2 는 1/2 (p=0.5), t3 은 0/2 (p=0, 분산 0)
    records = [
        rec("r1", "t1", True), rec("r1", "t2", True), rec("r1", "t3", False),
        rec("r2", "t1", True), rec("r2", "t2", False), rec("r2", "t3", False),
    ]
    s = series_of(records)
    # 실행당 반복 1회 × 0.5 × 0.5 = 0.25 → sd 0.5
    assert s.expected_sd == pytest.approx(0.5)
    assert s.dispersion == pytest.approx(math.sqrt(0.5) / 0.5)


def test_전부_같은_답이면_기대_폭이_0_이고_과산포는_안_낸다():
    """0 으로 나누지 않는다. 못 내는 것과 0 인 것을 구분한다."""
    records = [rec("r1", "t1", True), rec("r2", "t1", True)]
    s = series_of(records)
    assert s.expected_sd == pytest.approx(0.0)
    assert s.dispersion is None


def test_실행마다_반복_수가_다르면_기대_폭을_만들지_않는다():
    """맞춰 낼 재료가 없는데 숫자를 지어내면 안 된다."""
    records = [
        rec("r1", "t1", True), rec("r1", "t1", False),
        rec("r2", "t1", True),
    ]
    s = series_of(records)
    assert s.reps_per_run is None
    assert s.expected_sd is None
    assert s.dispersion is None


# ---------------------------------------------------------------------------
# 통과 1건당 비용 — 1차 지표
# ---------------------------------------------------------------------------

def test_통과_1건당_비용은_실패한_시도의_비용도_분자에_넣는다():
    records = [rec("r1", "t1", True, cost=0.002),
               rec("r1", "t2", False, cost=0.004)]
    s = series_of(records)
    assert s.runs["r1"].cost_per_passed == pytest.approx(0.006)
    assert s.runs["r1"].cost_per_attempt == pytest.approx(0.003)


def test_비용_미상이_섞이면_통과_1건당_비용을_안_낸다():
    """아는 것만 더해서 내면 분자가 과소 집계된 값이 1차 지표 자리에 앉는다."""
    records = [rec("r1", "t1", True, cost=0.002),
               rec("r1", "t2", True, cost=None)]
    s = series_of(records)
    assert s.runs["r1"].cost_per_passed is None
    assert s.runs["r1"].cost_per_attempt is None


def test_통과가_0_이면_통과_1건당_비용이_정의되지_않는다():
    records = [rec("r1", "t1", False), rec("r2", "t1", True)]
    s = series_of(records)
    assert s.runs["r1"].cost_per_passed is None
    assert s.cost_undefined_runs == 1


def test_분자와_분모의_흔들림을_따로_낸다():
    """README 가 지목한 것은 분모다. 쪼개지 않으면 확인할 수 없다."""
    # 비용은 실행마다 같고 통과 수만 움직인다 → 분자 폭 0, 분모 폭 있음
    records = [
        rec("r1", "t1", True, cost=0.001), rec("r1", "t2", True, cost=0.001),
        rec("r2", "t1", True, cost=0.001), rec("r2", "t2", False, cost=0.001),
    ]
    s = series_of(records)
    lo, hi, rel = s.cost_per_attempt_spread
    assert lo == pytest.approx(hi) and rel == pytest.approx(0.0)
    lo, hi, _ = s.pass_rate_spread
    assert (lo, hi) == (0.5, 1.0)
    lo, hi, _ = s.cost_per_passed_spread
    assert (lo, hi) == (pytest.approx(0.001), pytest.approx(0.002))


# ---------------------------------------------------------------------------
# 필요 반복 수
# ---------------------------------------------------------------------------

def test_필요_반복_수는_정밀도_식을_뒤집은_값이다():
    records = [
        rec("r1", "t1", True), rec("r1", "t2", False),
        rec("r2", "t1", False), rec("r2", "t2", True),
    ]
    s = series_of(records)
    # 두 태스크 모두 p=0.5 → Σp(1−p) = 0.5, 태스크 2개
    assert s._p_sum == pytest.approx(0.5)
    expected = math.ceil((variance.Z95 ** 2) * 0.5 / (4 * 0.05 ** 2))
    assert s.reps_needed(0.05) == expected
    assert s.half_width_at(4) == pytest.approx(
        variance.Z95 * math.sqrt(0.5 / 4) / 2
    )


def test_전부_같은_답이면_필요_반복_수를_1_로_적지_않는다():
    """폭을 추정할 재료가 없다는 뜻이지 반복이 필요 없다는 뜻이 아니다."""
    records = [rec("r1", "t1", True), rec("r2", "t1", True)]
    s = series_of(records)
    assert s._p_sum == pytest.approx(0.0)
    md = variance.render_precision_table(variance.build(records))
    assert any("전부 같은 값" in line for line in md)
    assert not any("| 1 | 1 |" in line for line in md)


# ---------------------------------------------------------------------------
# 옵션 맞댐 — 차이가 흔들림보다 큰가
# ---------------------------------------------------------------------------

def _pair_of(records, arm="B"):
    pairs = variance.pair_options(variance.build(records))
    found = [p for p in pairs if p.arm_option == arm]
    assert len(found) == 1, [(p.base_option, p.arm_option) for p in pairs]
    return found[0]


def test_맞댐은_같은_실행_안에서만_뺀다():
    """실행이 다르면 그날 공통으로 걸린 흔들림이 상쇄되지 않는다."""
    records = []
    for run in ("r1", "r2"):
        records += [rec(run, "t1", True, option="A"), rec(run, "t1", True, option="B")]
    # A 에만 있는 실행. 짝이 없으므로 맞댐에 들어가면 안 된다.
    records.append(rec("r3", "t1", True, option="A"))
    p = _pair_of(records)
    assert p.runs == ["r1", "r2"]


def test_한쪽이_통과_0_이면_그_실행_쌍을_버리고_적어_둔다():
    records = [
        rec("r1", "t1", True, option="A"), rec("r1", "t1", True, option="B"),
        rec("r2", "t1", True, option="A"), rec("r2", "t1", False, option="B"),
    ]
    p = _pair_of(records)
    assert p.runs == ["r1"]
    assert p.dropped == ["r2"]


def test_모델이_다른_맞댐에는_표가_따로_말해_준다():
    """통과율 축이 모델을 가로지르면 인용 제약이 붙는다 — 조용히 지나가면 안 된다.

    구간이 0 을 건너지 않아 「방향이 일관된다」로 찍히는 경우에도 붙어야 한다.
    제약이 구간의 넓이와 무관하기 때문이다.
    """
    records = []
    for run in ("r1", "r2", "r3"):
        records += [rec(run, "t1", True, option="A", model="m1", cost=0.002),
                    rec(run, "t1", True, option="C", model="m2", cost=0.001)]
    p = _pair_of(records, arm="C")
    assert p.cross_model is True
    assert p.cost_crosses_zero is False   # 방향이 일관된 쪽에서 확인한다
    row = "\n".join(variance.render_pair_table([p]))
    assert "모델이 달라" in row
    assert "비용 쪽 구간만 떼어 인용할 수 없다" in row


def test_차이가_늘_같으면_구간이_0_을_안_건넌다():
    # B 가 매 실행에서 A 보다 정확히 두 배 비싸다 → 상대 차이 +100%, 폭 0
    records = []
    for run in ("r1", "r2", "r3"):
        records += [rec(run, "t1", True, option="A", cost=0.001),
                    rec(run, "t1", True, option="B", cost=0.002)]
    p = _pair_of(records)
    mean, lo, hi = p.cost_interval
    assert mean == pytest.approx(1.0)
    assert (lo, hi) == (pytest.approx(1.0), pytest.approx(1.0))
    assert p.cost_crosses_zero is False


def test_차이의_부호가_갈리면_구간이_0_을_건넌다():
    records = [
        rec("r1", "t1", True, option="A", cost=0.001),
        rec("r1", "t1", True, option="B", cost=0.002),   # +100%
        rec("r2", "t1", True, option="A", cost=0.002),
        rec("r2", "t1", True, option="B", cost=0.001),   # −50%
        rec("r3", "t1", True, option="A", cost=0.001),
        rec("r3", "t1", True, option="B", cost=0.001),   # 0%
    ]
    p = _pair_of(records)
    assert p.cost_crosses_zero is True
    row = "\n".join(variance.render_pair_table([p]))
    assert "우열을 말할 수 없다" in row


def test_쌍이_하나뿐이면_구간을_만들지_않는다():
    """실행 하나에서 본 차이는 폭이 아니다."""
    records = [rec("r1", "t1", True, option="A"), rec("r1", "t1", True, option="B")]
    p = _pair_of(records)
    assert len(p.runs) == 1
    assert p.cost_interval is None
    assert p.cost_crosses_zero is None


def test_구간_계수는_정규가_아니라_t_다():
    """실행 6개면 자유도 5 다. 1.96 을 쓰면 구간이 좁게 나와 결론이 거저 생긴다."""
    assert variance._t95(5) == 2.571
    assert variance._t95(1) > variance._t95(30)
    # 표에 없는 자유도는 더 작은 자유도의 값(= 더 넓은 쪽)을 쓴다
    assert variance._t95(22) == variance.T95[20]
    assert variance._t95(0) is None


def test_기준선이_둘이면_무엇을_분모로_삼을지가_안_정해진다():
    """옵션 A 가 모델별로 둘이면 골라잡지 않고 맞대지 않는다."""
    records = []
    for run in ("r1", "r2"):
        records += [rec(run, "t1", True, option="A", model="m1"),
                    rec(run, "t1", True, option="A", model="m2"),
                    rec(run, "t1", True, option="B", model="m1")]
    assert variance.pair_options(variance.build(records)) == []


# ---------------------------------------------------------------------------
# 부수 확인
# ---------------------------------------------------------------------------

def test_입력_토큰이_움직이면_잡아낸다():
    records = [rec("r1", "t1", True, in_tok=1000),
               rec("r2", "t1", True, in_tok=1001)]
    s = series_of(records)
    assert s.input_moved == ["t1"]


def test_입력_토큰이_그대로면_비어_있다():
    records = [rec("r1", "t1", True), rec("r2", "t1", True)]
    assert series_of(records).input_moved == []


def test_실행이_하나뿐인_입력에는_표를_아예_안_낸다():
    md = variance.render_markdown([rec("r1", "t1", True)], ["x.jsonl"], "t")
    assert "재지 않았다" in md
    assert "## 2." not in md
