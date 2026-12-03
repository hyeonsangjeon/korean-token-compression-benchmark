"""위치 판정기 v2 자체 시험.

**이 시험이 무엇을 지키는지.** 이 판정기는 기존 판정기보다 관대하다. 관대함이
「무엇이든 통과」로 새지 않는다는 것을 보이는 것이 여기의 목적이므로, 통과해야
하는 것뿐 아니라 **떨어져야 하는 것**을 같은 수만큼 넣었다.

실행: python3 -m pytest tests/test_locations.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.tasks.base import Task, ToolOutput          # noqa: E402
from src.tasks.judges import JudgeSpecError, build_judge   # noqa: E402
from src.tasks.locations import (                    # noqa: E402
    anchor_map, distinctive_anchors, parse_claims,
)
from src.tasks.registry import load_tasks            # noqa: E402

EXCERPT = "\n".join([
    "src/router/config.py:40:    def get_profile(self, name: str | None) -> dict:",
    "src/router/config.py:41:        if name and name in self._profiles:",
    "src/router/config.py:42:            return self._profiles[name]",
    'src/router/config.py:43:        log.info("config: resolved profile=default")',
    'src/router/config.py:44:        return self._profiles["default"]',
    "src/router/dispatch.py:90:    def route(self, profile: dict):",
    'src/router/dispatch.py:91:        endpoint = _ENDPOINTS[profile["region"]]',
])

SPEC = {
    "type": "locations",
    "answer_line": "Root cause:",
    "required": ["src/router/config.py:44"],
    "excluded": ["src/router/dispatch.py:91"],
}


def make_task(content: str = EXCERPT, kind: str = "code") -> Task:
    return Task(
        task_id="t", family="debugging", lang="en",
        system="s", instruction="i",
        tool_outputs=(ToolOutput(label="source_excerpt", kind=kind, content=content),),
        judge=build_judge(SPEC),
    )


def verdict(text: str, spec: dict | None = None, task: Task | None = None):
    judge = build_judge(spec or SPEC)
    return judge.judge(text, task or make_task())


ANCHOR_44 = 'return self._profiles["default"]'
ANCHOR_43 = 'log.info("config: resolved profile=default")'


# --------------------------------------------------------------------------
# 1. 표기 유연화 — 같은 곳을 다르게 적은 것은 같게 읽어야 한다
# --------------------------------------------------------------------------

@pytest.mark.parametrize("written", [
    "src/router/config.py:44",
    "src/router/config.py:44:9",              # 열 번호가 붙은 형태
    "`src/router/config.py:44`",              # 백틱
    "src/router/config.py#L44",
    "src/router/config.py:L44",
    "src/router/config.py line 44",
    "src/router/config.py, line 44",
    "src/router/config.py L44",
    "config.py:44",                           # 파일 이름만 — 유일하게 풀린다
    "src/router/config.py 44행",
    "src/router/config.py 44번째 줄",
    "src/router/config.py:43-45",             # 폭 3 범위, 가운데가 44
])
def test_표기가_달라도_같은_지점으로_읽는다(written):
    r = verdict(f"Root cause: {written}\n\n{ANCHOR_44} 가 원인이다.")
    assert r.passed, r.detail


def test_정확히_맞으면_인용_없이도_통과한다():
    """오차를 쓰지 않은 답에까지 근거를 요구하면 기존보다 엄격해진다."""
    r = verdict("Root cause: src/router/config.py:44\n\n설명은 생략.")
    assert r.passed
    assert r.detail["matched"][0]["exact"] is True


# --------------------------------------------------------------------------
# 2. 줄 허용 오차 — 근거를 보이면 인정하고, 못 보이면 인정하지 않는다
# --------------------------------------------------------------------------

def test_한_줄_어긋나도_그_줄_코드를_인용하면_통과():
    """저비용 모델 대조에서 실제로 걸렸던 형태 그대로."""
    text = (
        "Root cause: src/router/config.py:43\n\n"
        "`src/router/config.py:40-44` shows `get_profile()` returning "
        f'`{ANCHOR_44}` when no named profile is set.'
    )
    r = verdict(text)
    assert r.passed
    hit = r.detail["matched"][0]
    assert hit["line_gap"] == 1 and hit["exact"] is False
    assert hit["anchor_quoted"] == "src/router/config.py:44"


def test_어긋난_줄을_근거_없이_적으면_떨어진다():
    """**완화가 거저 주어지지 않는다는 것이 이 판정기의 핵심이다.**"""
    r = verdict("Root cause: src/router/config.py:43\n\n프로필 해석이 잘못됐다.")
    assert not r.passed
    assert r.detail["rejected"][0]["rejected"] == "anchor_missing"


def test_근처_줄의_코드를_인용해도_인정한다():
    """43 을 적고 43 의 코드를 인용한 경우. 그 구간을 보고 있다는 근거다."""
    r = verdict(f"Root cause: src/router/config.py:43\n\n{ANCHOR_43} 지점이다.")
    assert r.passed
    assert r.detail["matched"][0]["anchor_quoted"] == "src/router/config.py:43"


def test_허용_오차는_두_줄이다():
    """오차 폭을 위아래로 못 박는다. 두 줄까지는 인정하고 세 줄부터는 아니다."""
    ok = verdict(f"Root cause: src/router/config.py:42\n\n{ANCHOR_44}")
    assert ok.passed and ok.detail["matched"][0]["line_gap"] == 2
    no = verdict(f"Root cause: src/router/config.py:41\n\n{ANCHOR_44}")
    assert not no.passed
    assert no.detail["extra_locations"] == ["src/router/config.py:41"]


def test_허용_오차_밖은_인용해도_인정하지_않는다():
    r = verdict(f"Root cause: src/router/config.py:40\n\n{ANCHOR_44}")
    assert not r.passed
    assert r.detail["missing_required"] == ["src/router/config.py:44"]
    assert r.detail["extra_locations"] == ["src/router/config.py:40"]


# --------------------------------------------------------------------------
# 3. 함정 지점 — 오차가 함정을 피하는 데 쓰이면 안 된다
# --------------------------------------------------------------------------

def test_함정_지점을_정확히_짚으면_떨어진다():
    r = verdict(f"Root cause: src/router/dispatch.py:91\n\n{ANCHOR_44}")
    assert not r.passed
    assert r.detail["failure"] == "named_excluded"


def test_정답과_함정을_함께_적으면_떨어진다():
    r = verdict(
        "Root cause: src/router/config.py:44, src/router/dispatch.py:91\n\n둘 다 본다."
    )
    assert not r.passed
    assert r.detail["named_excluded"] == ["src/router/dispatch.py:91"]


def test_같은_거리면_함정_쪽으로_붙인다():
    """오차 창이 겹치는 fixture 는 로드에서 거부되므로 실전에서는 일어나지 않는다.
    그래도 규칙을 한쪽으로 정해 뒀고, 정한 쪽이 어느 쪽인지 여기서 못 박는다 —
    **의심스러우면 인정이 아니라 실격이다.**
    """
    judge = build_judge({
        "type": "locations", "answer_line": "Root cause:",
        "required": ["src/a.py:10"], "excluded": ["src/a.py:12"],
    })
    task = make_task("\n".join([
        "src/a.py:10:        conn = self._pool.connect(timeout=2.0)",
        "src/a.py:11:        cursor = conn.cursor(prepared=True)",
        "src/a.py:12:        return cursor.fetchall_as_dicts()",
    ]))
    assert judge.validate(task)                     # 애초에 거부되는 fixture 다
    r = judge.judge("Root cause: src/a.py:11\n\n설명.", task)
    assert not r.passed
    assert r.detail["named_excluded"] == ["src/a.py:12"]


def test_함정_근처를_적으면_근거_없이도_함정으로_센다():
    """**인정에는 근거를 요구하고 실격에는 요구하지 않는다.**

    대칭으로 두면 함정에서 한 줄 비켜 적는 것이 곧 회피 수단이 된다.
    """
    r = verdict("Root cause: src/router/config.py:44, src/router/dispatch.py:90\n\n둘.")
    assert not r.passed
    assert r.detail["named_excluded"] == ["src/router/dispatch.py:91"]


# --------------------------------------------------------------------------
# 4. 지목하지 않은 답 — 넓게 적어 맞히는 길을 막는다
# --------------------------------------------------------------------------

def test_너무_넓은_범위는_지목으로_치지_않는다():
    r = verdict(f"Root cause: src/router/config.py:1-400\n\n{ANCHOR_44}")
    assert not r.passed
    assert r.detail["dropped"] == ["overbroad_range:src/router/config.py:1-400"]


def test_답_줄이_없으면_떨어진다():
    r = verdict(f"이 파일의 src/router/config.py:44 가 원인이다. {ANCHOR_44}")
    assert not r.passed
    assert r.detail["failure"] == "answer_line_missing"


def test_본문에만_적고_답_줄에_안_적으면_떨어진다():
    """답 줄이 지목의 자리다. 본문은 근거의 자리고 지목으로 세지 않는다."""
    r = verdict(f"Root cause: 설정 처리\n\nsrc/router/config.py:44 — {ANCHOR_44}")
    assert not r.passed
    assert r.detail["missing_required"] == ["src/router/config.py:44"]


def test_아무_위치도_없으면_떨어진다():
    assert not verdict("Root cause: 프로필 기본값 처리가 잘못됐다.").passed


def test_파일_이름이_겹치면_짧은_표기를_풀지_않는다():
    spec = {
        "type": "locations", "answer_line": "Root cause:",
        "required": ["src/a/config.py:44"], "excluded": ["src/b/config.py:200"],
    }
    task = make_task("\n".join([
        "src/a/config.py:44:        return self._profiles[\"default\"]",
        "src/b/config.py:200:        return other_thing_entirely(value)",
    ]))
    r = verdict(f"Root cause: config.py:44\n\n{ANCHOR_44}", spec, task)
    assert not r.passed
    assert r.detail["extra_locations"] == ["config.py:44"]


# --------------------------------------------------------------------------
# 5. 앵커 지도 — 세 형식을 실제로 읽는지
# --------------------------------------------------------------------------

def test_앵커_경로줄코드_형식():
    am = anchor_map(make_task())
    assert am[("src/router/config.py", 44)] == '        return self._profiles["default"]'


def test_앵커_통합diff_형식():
    diff = "\n".join([
        "--- a/src/orders/pagination.py",
        "+++ b/src/orders/pagination.py",
        "@@ -110,4 +110,12 @@ def build_page(page, per_page):",
        " def build_page(page, per_page):",
        "-    old_line_removed()",
        "     total = count_all()",
        "     pages = ceil(total / per_page)",
        "+    if page > pages:",
        "+        page = pages",
        "+    offset = page * per_page",
    ])
    am = anchor_map(make_task(diff, kind="code"))
    assert am[("src/orders/pagination.py", 110)] == "def build_page(page, per_page):"
    assert am[("src/orders/pagination.py", 113)] == "    if page > pages:"
    assert am[("src/orders/pagination.py", 115)] == "    offset = page * per_page"


def test_앵커_json_snippet_형식():
    body = (
        '{"findings": [{"file": "src/queue/schema.py", "line": 19, '
        '"snippet": "    retry_after_msec: int = 500"}]}'
    )
    am = anchor_map(make_task(body, kind="json"))
    assert am[("src/queue/schema.py", 19)] == "    retry_after_msec: int = 500"


def test_짧은_줄은_근거에서_뺀다():
    """`return resp` 는 `return response` 를 인용해도 맞는다. 근거가 못 된다."""
    kept = distinctive_anchors({
        ("a.py", 1): "    return resp",
        ("a.py", 2): "    endpoint = _ENDPOINTS[profile]",
    })
    assert set(kept) == {("a.py", 2)}


def test_다른_줄에_통째로_들어가는_줄은_근거에서_뺀다():
    """긴 줄을 인용하면 그 안에 든 짧은 줄까지 함께 맞아 버린다."""
    kept = distinctive_anchors({
        ("a.py", 2): "    self._pool.connect(timeout=2.0)",
        ("a.py", 3): "    conn = self._pool.connect(timeout=2.0)",
    })
    assert set(kept) == {("a.py", 3)}


# --------------------------------------------------------------------------
# 6. 로드 단계 거부 — 성립하지 않는 fixture 를 조용히 통과시키지 않는다
# --------------------------------------------------------------------------

def test_오차_창이_겹치면_로드에서_거부한다():
    judge = build_judge({
        "type": "locations", "answer_line": "Root cause:",
        "required": ["src/a.py:40"], "excluded": ["src/a.py:43"],
    })
    problems = judge.validate(make_task())
    assert any("허용 오차 창이 겹친다" in p for p in problems)


def test_근거로_쓸_코드가_없으면_로드에서_거부한다():
    judge = build_judge({
        "type": "locations", "answer_line": "Root cause:",
        "required": ["src/nowhere.py:10"],
    })
    problems = judge.validate(make_task())
    assert any("인용해 보일 코드 줄" in p for p in problems)


def test_스펙이_잘못되면_조용히_넘어가지_않는다():
    with pytest.raises(JudgeSpecError):
        build_judge({"type": "locations", "answer_line": "x"})       # required 없음
    with pytest.raises(JudgeSpecError):
        build_judge({"type": "locations", "answer_line": "x",
                     "required": ["줄번호가없다.py"]})


def test_타입을_모르면_None():
    assert build_judge({"type": "존재하지않는판정기"}) is None
    assert build_judge(None) is None


# --------------------------------------------------------------------------
# 7. 실제 fixture — 판정기를 바꾼 뒤에도 12건이 그대로 로드되어야 한다
# --------------------------------------------------------------------------

def test_실제_fixture_가_전부_로드된다():
    report = load_tasks(ROOT / "data" / "public",
                        families=["code_review", "debugging"])
    assert len(report.tasks) == 12, report.summary()
    assert report.skipped == [], report.summary()


def test_파싱기가_중복으로_세지_않는다():
    claims, dropped = parse_claims("a.py:44 와 b.py line 10 와 c.py:5-7", tolerance=2)
    assert [(c.path, c.line, c.form) for c in claims] == [
        ("c.py", 6, "range"), ("a.py", 44, "colon"), ("b.py", 10, "worded"),
    ]
    assert dropped == []
