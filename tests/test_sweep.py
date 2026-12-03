"""압축 강도 축 집계기 시험.

여기서 잘못되면 **강도 탓이 아닌 것이 강도 탓으로 읽힌다.** 이 모듈이 내는 표는
「압축을 세게 할수록 무엇이 어떻게 되는가」를 한 방향으로 배열하는데, 짝을 잘못
지으면 압축비가, 캐시 미보고를 0으로 세면 캐시 열이, 회차를 못 세면 적중 해석이
전부 그럴듯한 모양으로 틀린다. 손으로 검산할 수 있는 작은 표본으로 값을 못 박는다.
"""

from __future__ import annotations

import pytest

from src.harness.record import RunRecord
from src.harness.usage import NOT_REPORTED
from src.report import sweep


def rec(
    option: str,
    task_id: str = "t1",
    *,
    lang: str = "en",
    model: str = "m1",
    in_tok: int | None = 1000,
    out_tok: int | None = 200,
    bytes_in: int = 4000,
    cached: int | None = 0,
    cached_source: str = "reported",
    cache_write: int | None = None,
    passed: bool | None = True,
    cost: float | None = 0.001,
    input_usd: float | None = 0.0025,
    cached_usd: float = 0.0,
    cache_write_usd: float = 0.0,
    judge: str = "run_generated_tests",
    failure: str | None = None,
    references: dict | None = None,
) -> RunRecord:
    breakdown = None
    if input_usd is not None:
        breakdown = {
            "total_usd": cost,
            "input_usd": input_usd,
            "cached_input_usd": cached_usd,
            "cache_write_usd": cache_write_usd,
            "output_usd": 0.0,
        }
    return RunRecord(
        run_id="r1",
        run_ts="2026-08-30T00:00:00Z",
        task_id=task_id,
        option=option,
        lang=lang,
        model=model,
        tokenizer="unverified",
        bytes_in=bytes_in,
        billable_input_tokens=in_tok,
        billable_output_tokens=out_tok,
        cached_tokens=cached,
        cached_tokens_source=cached_source,
        cache_write_tokens=cache_write,
        passed=passed,
        latency_ms=100.0,
        est_cost_usd=cost,
        cost_breakdown=breakdown,
        task_family="compression_sweep",
        judge={"name": judge, **({"failure": failure} if failure else {})},
        reference_integrity=references,
    )


def cell(built: sweep.Sweep, level: int, model: str = "m1", lang: str = "en") -> sweep.Cell:
    return built.cells[(level, model, lang)]


# ---------------------------------------------------------------------------
# 축 눈금 — 이름으로 등급을 짐작하지 않는다
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("option,expected", [
    ("A", 0),
    ("B_level1", 1),
    ("B_level6", 6),
    ("B_level10", 10),
])
def test_축에_속하는_옵션만_눈금을_받는다(option, expected):
    assert sweep.level_of(option) == expected


@pytest.mark.parametrize("option", ["B", "C", "D", "B_level", "b_level1", "B_levelX", ""])
def test_축_밖의_옵션은_눈금이_없다(option):
    """`B` 는 압축기가 2단계라도 눈금이 아니다.

    이름이 비슷하다고 끼워 넣으면 **다른 실험 설계의 레코드가 곡선의 한 점이 된다.**
    """
    assert sweep.level_of(option) is None


def test_축_밖의_옵션은_칸을_만들지_않고_따로_센다():
    built = sweep.build([rec("A"), rec("B_level1"), rec("B"), rec("C")])
    assert sorted(built.cells) == [(0, "m1", "en"), (1, "m1", "en")]
    assert built.off_axis == {"B": 1, "C": 1}


# ---------------------------------------------------------------------------
# 압축비 — 분자와 분모가 같은 레코드 집합에서 나와야 한다
# ---------------------------------------------------------------------------

def test_압축비는_같은_조건의_무압축_레코드가_분모다():
    built = sweep.build([rec("A", in_tok=1000), rec("B_level1", in_tok=500)])
    assert cell(built, 1).compression_ratio == pytest.approx(2.0)


def test_계열_합계_압축비는_합의_비이지_비의_평균이_아니다():
    """태스크 크기가 다른데 비를 평균하면 작은 태스크가 큰 태스크와 같은 무게를 갖는다.

    t1 은 1000→500 (2.00배), t2 는 200→100 (2.00배) 로는 안 갈린다. 비율을 달리 둔다:
    t1 1000→500 (2.00배), t2 200→160 (1.25배).
      합의 비 = 1200 / 660 = 1.818…
      비의 평균 = (2.00 + 1.25) / 2 = 1.625  ← 이 값이 나오면 안 된다
    """
    built = sweep.build([
        rec("A", "t1", in_tok=1000), rec("B_level1", "t1", in_tok=500),
        rec("A", "t2", in_tok=200), rec("B_level1", "t2", in_tok=160),
    ])
    assert cell(built, 1).compression_ratio == pytest.approx(1200 / 660)


def test_짝을_못_찾은_레코드는_분자에도_분모에도_안_들어간다():
    """짝 없는 레코드가 분자에만 들어가면 압축비가 조용히 부풀거나 줄어든다.

    t2 에는 무압축 레코드가 없다. t1 만으로 1000/500 = 2.00배가 나와야 하고,
    t2 의 900 이 분자에 섞이면 (1000)/(500+900) 처럼 엉뚱한 값이 된다.
    """
    built = sweep.build([
        rec("A", "t1", in_tok=1000),
        rec("B_level1", "t1", in_tok=500),
        rec("B_level1", "t2", in_tok=900),
    ])
    c = cell(built, 1)
    assert c.n == 2                       # 두 레코드 다 칸에는 들어간다
    assert c.compression_ratio == pytest.approx(2.0)
    assert built.unpaired == 1            # 짝 없는 것은 세어서 보고한다


def test_모델이_다르면_짝이_아니다():
    """같은 태스크·언어라도 배포가 다르면 다른 실험이다."""
    built = sweep.build([
        rec("A", "t1", model="m1", in_tok=1000),
        rec("B_level1", "t1", model="m2", in_tok=500),
    ])
    assert built.cells[(1, "m2", "en")].compression_ratio is None
    assert built.unpaired == 1


def test_byte_압축비를_토큰_압축비와_따로_낸다():
    """두 값의 괴리가 이 벤치마크의 관측 대상이다. 한쪽으로 대신하지 않는다."""
    built = sweep.build([
        rec("A", in_tok=1000, bytes_in=4000),
        rec("B_level1", in_tok=500, bytes_in=2500),
    ])
    c = cell(built, 1)
    assert c.compression_ratio == pytest.approx(2.0)
    assert c.byte_ratio == pytest.approx(1.6)


# ---------------------------------------------------------------------------
# 캐시 — 안 준 것과 0을 준 것은 다르다
# ---------------------------------------------------------------------------

def test_캐시_쓰기_미보고는_0이_아니라_not_reported다():
    """`cache_write_tokens=None` 을 0 으로 세면 「쓰기가 없었다」가 되어 버린다."""
    built = sweep.build([rec("A", cache_write=None), rec("A", cache_write=None)])
    c = cell(built, 0)
    assert c.cache_write_status == NOT_REPORTED
    assert c.cache_write_tokens == []


def test_캐시_쓰기_0_보고는_reported다():
    """0 을 준 것은 관측이다. 미보고와 같은 칸에 적으면 안 된다."""
    built = sweep.build([rec("A", cache_write=0), rec("A", cache_write=0)])
    assert cell(built, 0).cache_write_status == "reported"


def test_일부만_보고하면_partial이다():
    built = sweep.build([rec("A", cache_write=100), rec("A", cache_write=None)])
    assert cell(built, 0).cache_write_status == "partial"


def test_캐시_읽기_미보고는_합산에서_빠진다():
    built = sweep.build([
        rec("A", cached=None, cached_source=NOT_REPORTED),
        rec("A", cached=None, cached_source=NOT_REPORTED),
    ])
    c = cell(built, 0)
    assert c.cache_read_status == NOT_REPORTED
    assert c.cache_read_tokens == []
    assert c.cache_read_hits == 0


def test_최소_길이를_넘었는데_적중이_0인_레코드를_따로_센다():
    """넘는 것은 필요조건이지 충분조건이 아니다 (설계 문서 §9.1-3).

    이 수를 안 세면 「최소 길이 위 = 캐시 켜짐」으로 읽힌다.
    """
    built = sweep.build([
        rec("A", in_tok=2000, cached=1024),   # 넘고 적중
        rec("A", in_tok=2000, cached=0),      # 넘었는데 적중 0  ← 이것
        rec("A", in_tok=900, cached=0),       # 최소 길이 아래. 여기 안 들어간다
    ])
    c = cell(built, 0)
    assert c.over_min == 2
    assert c.over_min_no_hit == 1


def test_최소_길이_판정은_청구_토큰으로_한다():
    """정확히 1,024 는 아래가 아니다."""
    built = sweep.build([rec("A", in_tok=1024, cached=0), rec("A", in_tok=1023, cached=0)])
    assert cell(built, 0).over_min == 1


def test_미보고_배포는_최소_길이를_넘어도_적중_0으로_세지_않는다():
    """`not_reported` 를 「적중이 없었다」로 바꾸면 추정치를 만든 것이 된다."""
    built = sweep.build([
        rec("A", in_tok=2000, cached=None, cached_source=NOT_REPORTED),
    ])
    c = cell(built, 0)
    assert c.over_min == 1
    assert c.over_min_no_hit == 0


# ---------------------------------------------------------------------------
# 첫 호출 적중 — 이 실행 전에 이미 캐시에 있었는가
# ---------------------------------------------------------------------------

def test_첫_호출_적중은_파일_순서로_센다():
    """레코드에 회차 번호가 없어서 등장 순서로 대신한다.

    첫 호출에 적중이 있으면 그 프롬프트는 **이 실행 전에** 캐시에 올라가 있었다는
    뜻이고, 그러면 적중률은 이 실행의 성질이 아니다.
    """
    built = sweep.build([
        rec("A", "t1", cached=0),      # 1회차 — 냉
        rec("A", "t1", cached=900),    # 2회차 — 앞 호출이 올린 것
        rec("A", "t1", cached=900),    # 3회차
        rec("A", "t2", cached=900),    # 1회차인데 이미 적중  ← 오염
        rec("A", "t2", cached=900),
        rec("A", "t2", cached=900),
    ])
    c = cell(built, 0)
    assert c.first_calls == 2
    assert c.first_call_hits == 1
    assert c.cache_read_hits == 5      # 전체 적중과 다른 값이어야 한다


def test_첫_호출_회차는_강도별로_따로_센다():
    """강도가 다르면 프롬프트가 다르므로 캐시도 따로다."""
    built = sweep.build([
        rec("A", "t1"), rec("A", "t1"),
        rec("B_level1", "t1"), rec("B_level1", "t1"),
    ])
    assert cell(built, 0).first_calls == 1
    assert cell(built, 1).first_calls == 1


# ---------------------------------------------------------------------------
# 「캐시 없다면」 — 강도의 효과만 읽는 결정적 열
# ---------------------------------------------------------------------------

def test_캐시_없다면_열은_적중에_흔들리지_않는다():
    """청구 입력 토큰이 같으면 이 값도 같아야 한다.

    같은 칸의 두 레코드가 토큰은 같고 적중만 다르다. `실제 입력 쪽` 은 갈리지만
    `캐시 없다면` 은 갈리면 안 된다 — 갈리면 강도의 효과를 읽을 열이 없어진다.
    """
    built = sweep.build([
        rec("A", in_tok=1000, cached=0, input_usd=0.0025, cached_usd=0.0),
        rec("A", in_tok=1000, cached=800, input_usd=0.0005, cached_usd=0.0002),
    ])
    c = cell(built, 0)
    assert c.input_usd_nocache == pytest.approx([0.0025, 0.0025])
    assert c.input_side_usd == pytest.approx([0.0025, 0.0007])


def test_단가는_config가_아니라_레코드에서_되찾는다():
    """옛 실행을 새 단가로 다시 적지 않으려는 것이다.

    잔여 토큰(청구 입력 − 캐시 읽기)에 매겨진 `input_usd` 로 단가를 되찾는다.
    여기서는 200 토큰에 $0.001 이므로 1 토큰당 $0.000005 이고, 청구 1000 토큰이면
    $0.005 가 되어야 한다.
    """
    built = sweep.build([rec("A", in_tok=1000, cached=800, input_usd=0.001)])
    assert cell(built, 0).input_usd_nocache == pytest.approx([0.005])


def test_비용_내역이_없으면_열을_비워_둔다():
    """모르는 값을 0 으로 채우면 「공짜였다」가 된다."""
    built = sweep.build([rec("A", input_usd=None)])
    c = cell(built, 0)
    assert c.input_side_usd == []
    assert c.input_usd_nocache == []


# ---------------------------------------------------------------------------
# 통과율과 통과 1건당 비용
# ---------------------------------------------------------------------------

def test_always_pass는_통과율_분모에_안_들어간다():
    """토큰 계측 전용 fixture 가 통과율을 100% 로 만들면 안 된다."""
    built = sweep.build([
        rec("A", "t1", passed=True),
        rec("A", "tok_only", passed=True, judge="always_pass"),
    ])
    c = cell(built, 0)
    assert c.n == 2
    assert c.quality_n == 1


def test_통과가_0이면_통과_1건당_비용이_정의되지_않는다():
    built = sweep.build([rec("A", passed=False, failure="tests_failed")])
    assert cell(built, 0).cost_per_passed is None


def test_비용_미상이_섞이면_통과_1건당_비용을_안_낸다():
    """아는 것만 더해서 내면 분자가 과소 집계된 값이 1차 지표 자리에 앉는다."""
    built = sweep.build([
        rec("A", "t1", passed=True, cost=0.002),
        rec("A", "t2", passed=True, cost=None),
    ])
    assert cell(built, 0).cost_per_passed is None


def test_통과_1건당_비용은_실패한_레코드의_비용도_분자에_넣는다():
    built = sweep.build([
        rec("A", "t1", passed=True, cost=0.002),
        rec("A", "t2", passed=False, cost=0.004, failure="tests_failed"),
    ])
    assert cell(built, 0).cost_per_passed == pytest.approx(0.006)


def test_실패_사유를_사유별로_센다():
    built = sweep.build([
        rec("A", "t1", passed=False, failure="syntax_error"),
        rec("A", "t2", passed=False, failure="tests_failed"),
        rec("A", "t3", passed=False, failure="tests_failed"),
    ])
    assert dict(cell(built, 0).failures) == {"syntax_error": 1, "tests_failed": 2}


# ---------------------------------------------------------------------------
# 참조 쌍 — 안 잰 것과 0인 것은 다르다
# ---------------------------------------------------------------------------

def test_쌍을_선언하지_않은_fixture는_참조_쌍_합산에서_빠진다():
    """`None` 을 0 으로 세면 「끊김이 없었다」와 「애초에 재지 않았다」가 같아진다."""
    built = sweep.build([rec("A", references=None), rec("A", references=None)])
    assert cell(built, 0).ref_records == 0
    assert cell(built, 0).ref_declared == 0


def test_참조_쌍은_네_상태를_그대로_더한다():
    """끊김만 따로 내지 않는다 — 세게 압축하면 끊김이 0 으로 *내려간다*."""
    ref = {"declared": 3, "intact": 0, "dangling": 0,
           "use_lost": 0, "both_lost": 3, "dangling_rate": 0.0}
    built = sweep.build([rec("B_level6", references=ref), rec("B_level6", references=ref)])
    c = cell(built, 6)
    assert (c.ref_records, c.ref_declared) == (2, 6)
    assert (c.ref_intact, c.ref_dangling, c.ref_use_lost, c.ref_both_lost) == (0, 0, 0, 6)


# ---------------------------------------------------------------------------
# 집계 제외와 지출
# ---------------------------------------------------------------------------

def test_집계_불가_레코드는_축에서_빼고_사유를_남긴다():
    built = sweep.build([
        rec("A"),
        rec("B_level1", in_tok=None, out_tok=None, passed=None),
    ])
    assert built.total_records == 2
    assert built.usable_records == 1
    assert len(built.dropped) == 1
    assert (1, "m1", "en") not in built.cells


def test_지출은_모델별로_나눠_적는다():
    """배포마다 단가가 다르므로 합계만 적으면 되짚을 수 없다."""
    built = sweep.build([
        rec("A", model="m1", cost=0.001),
        rec("A", model="m2", cost=0.004),
        rec("B_level1", model="m2", cost=0.002),
    ])
    assert built.spend_by_model == pytest.approx({"m1": 0.001, "m2": 0.006})
    assert built.calls_by_model == {"m1": 1, "m2": 2}


# ---------------------------------------------------------------------------
# 렌더링 — 표가 실제로 나오는지
# ---------------------------------------------------------------------------

def _render(records, halfwidth=None) -> str:
    return sweep.render_markdown(
        sweep.build(records), ["x.jsonl"], "제목", halfwidth
    )


def test_레코드가_없으면_표를_지어내지_않는다():
    out = _render([rec("B")])          # 축 밖 옵션뿐
    assert "축에 올릴 레코드가 없다" in out


def test_흔들림_눈금은_받아_적기만_하고_계산하지_않는다():
    """폭은 다른 실행이 재는 값이다. 여기서 새로 만들면 두 값이 갈린다."""
    out = _render([rec("A"), rec("B_level1")], halfwidth="±3.5~6.9%p")
    assert "±3.5~6.9%p" in out


# 표 아래 설명글에도 같은 뜻의 문장이 있어서 그쪽에 걸리지 않는 문구로 찾는다.
_WARM_NOTE = "첫 호출부터 캐시에 적중한 칸이"


def test_첫_호출_적중이_있으면_경고를_적는다():
    out = _render([rec("A", cached=900), rec("A", cached=900)])
    assert _WARM_NOTE in out


def test_첫_호출이_전부_냉이면_그_경고를_안_적는다():
    out = _render([rec("A", cached=0), rec("A", cached=900)])
    assert _WARM_NOTE not in out


def test_미보고_배포는_표에_not_reported로_찍힌다():
    out = _render([
        rec("A", cache_write=None),
        rec("B_level1", in_tok=500, cache_write=None),
    ])
    assert NOT_REPORTED in out
    assert "추정치를 만들지 않았다" in out
