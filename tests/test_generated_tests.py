"""실행 기반 판정기 자체 시험.

**이 시험이 무엇을 지키는지.** 이 판정기는 모델이 쓴 코드를 실제로 돌린다. 그러면
「돌아갔다」를 「잘 썼다」로 착각하기 쉬워지므로, 통과해야 하는 것과 **떨어져야 하는
것**을 같은 무게로 넣었다. 특히 아래 셋은 판정기가 판정기 노릇을 하는지를 가른다.

- ``assert True`` 만 쓴 답은 떨어진다
- 구현을 테스트 파일 안에 다시 써 놓은 답은 떨어진다 (대상을 재지 않으므로)
- 전부 건너뛴 답은 「실패 0」으로 통과하지 못한다

격리 쪽도 여기서 함께 본다 — 시간 한도와 네트워크 차단이 실제로 걸리는지, 그리고
**실행기가 거절해서 실패한 것을 오답으로 세지 않는지.**

실행: python3 -m pytest tests/test_generated_tests.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.tasks.base import Task, ToolOutput                    # noqa: E402
from src.tasks.generated_tests import (                        # noqa: E402
    GeneratedTests, extract_test_source,
)
from src.tasks.judges import JudgeSpecError, build_judge       # noqa: E402
from src.tasks.registry import load_tasks                      # noqa: E402
from src.tasks.sandbox import Limits, isolation_report         # noqa: E402

# 시험용 구현. fixture 와 무관한 최소 코드다.
IMPL = '''\
def page_range(total, per_page, page):
    """1부터 세는 page 를 (start, end) 반열린 구간으로."""
    if per_page <= 0:
        raise ValueError("per_page must be positive")
    if page < 1:
        raise ValueError("page must be >= 1")
    start = (page - 1) * per_page
    if start >= total:
        return (0, 0)
    end = min(start + per_page, total)
    return (start, end)
'''

GOOD_TEST = '''\
import unittest

from page_range import page_range


class PageRangeTests(unittest.TestCase):
    def test_first_page(self):
        self.assertEqual(page_range(10, 3, 1), (0, 3))

    def test_last_partial_page(self):
        self.assertEqual(page_range(10, 3, 4), (9, 10))

    def test_past_end_is_empty(self):
        self.assertEqual(page_range(10, 3, 9), (0, 0))

    def test_rejects_bad_per_page(self):
        with self.assertRaises(ValueError):
            page_range(10, 0, 1)
'''

DEFECTS = [
    {
        "name": "end_off_by_one",
        "why": "끝 경계를 하나 덜 낸다",
        "replace": [{"old": "end = min(start + per_page, total)",
                     "new": "end = min(start + per_page - 1, total)"}],
    },
    {
        "name": "skips_per_page_check",
        "why": "per_page 가 0 이하인 경우를 거르지 않는다",
        "replace": [{"old": 'if per_page <= 0:\n        raise ValueError("per_page must be positive")',
                     "new": 'if False:\n        raise ValueError("per_page must be positive")'}],
    },
    {
        "name": "past_end_returns_everything",
        "why": "범위를 넘긴 페이지에 빈 구간 대신 전체를 낸다",
        "replace": [{"old": "return (0, 0)", "new": "return (0, total)"}],
    },
]

SPEC = {
    "type": "run_generated_tests",
    "module": "page_range.py",
    "source_from": "page_range.py",
    "min_tests": 3,
    "defects": DEFECTS,
    "self_test": GOOD_TEST,
    # 시험을 빨리 끝내기 위한 값이다. fixture 의 기본값과는 별개다.
    "limits": {"wall_s": 6.0, "cpu_s": 3},
}


def spec(**changes) -> dict:
    out = dict(SPEC)
    out.update(changes)
    return out


def make_task(content: str = IMPL, judge_spec: dict | None = None,
              label: str = "page_range.py") -> Task:
    return Task(
        task_id="t", family="test_generation", lang="en",
        system="s", instruction="i",
        tool_outputs=(ToolOutput(label=label, kind="code", content=content),),
        judge=build_judge(judge_spec or SPEC),
    )


def verdict(answer: str, judge_spec: dict | None = None, task: Task | None = None):
    judge = build_judge(judge_spec or SPEC)
    return judge.judge(answer, task or make_task(judge_spec=judge_spec))


def fenced(code: str) -> str:
    return "```python\n" + code + "```"


# --------------------------------------------------------------------------
# 1. 통과해야 하는 것
# --------------------------------------------------------------------------

def test_모범_답안이_통과한다():
    v = verdict(fenced(GOOD_TEST))
    assert v.passed, v.detail.get("failure")
    assert v.detail["killed_count"] == 3
    assert v.detail["reference"]["counts"]["passed"] == 4


def test_클래스_밖_test_함수도_모은다():
    answer = fenced('''\
from page_range import page_range


def test_first_page():
    assert page_range(10, 3, 1) == (0, 3)


def test_last_partial_page():
    assert page_range(10, 3, 4) == (9, 10)


def test_past_end_is_empty():
    assert page_range(10, 3, 9) == (0, 0)


def test_rejects_bad_per_page():
    try:
        page_range(10, 0, 1)
    except ValueError:
        return
    raise AssertionError("ValueError 를 내지 않았다")
''')
    v = verdict(answer)
    assert v.passed, v.detail.get("failure")
    assert v.detail["reference"]["counts"]["passed"] == 4


def test_코드_블록이_여럿이면_이어_붙인다():
    answer = (
        "먼저 들여오기입니다.\n\n"
        + fenced("import unittest\n\nfrom page_range import page_range\n")
        + "\n\n그리고 본문입니다.\n\n"
        + fenced('''\
class T(unittest.TestCase):
    def test_a(self):
        self.assertEqual(page_range(10, 3, 1), (0, 3))

    def test_b(self):
        self.assertEqual(page_range(10, 3, 4), (9, 10))

    def test_c(self):
        self.assertEqual(page_range(10, 3, 9), (0, 0))

    def test_d(self):
        with self.assertRaises(ValueError):
            page_range(10, 0, 1)
''')
    )
    v = verdict(answer)
    assert v.passed, v.detail.get("failure")
    assert v.detail["extraction"]["blocks"] == 2


def test_언어를_안_적은_블록도_받는다():
    answer = "```\n" + GOOD_TEST + "```"
    v = verdict(answer)
    assert v.passed, v.detail.get("failure")
    assert v.detail["extraction"]["mode"] == "fenced_untagged"


def test_블록_없이_코드만_보낸_답도_받는다():
    v = verdict(GOOD_TEST)
    assert v.passed, v.detail.get("failure")
    assert v.detail["extraction"]["mode"] == "unfenced"


def test_결함이_멈춰_서면_잡은_것으로_센다():
    """무한 루프를 심으면 시간이 다 된다. 올바른 구현은 같은 한도 안에서 끝났으므로
    멈춰 섰다는 사실 자체가 테스트가 드러낸 차이다."""
    hang = spec(defects=[{
        "name": "hangs_forever",
        "why": "끝나지 않는 루프가 된다",
        "replace": [{"old": "start = (page - 1) * per_page",
                     "new": "start = (page - 1) * per_page\n    while True:\n        pass"}],
    }])
    v = verdict(fenced(GOOD_TEST), judge_spec=hang)
    assert v.passed, v.detail.get("failure")
    assert v.detail["defects"][0]["kill_signal"] in ("timed_out", "cpu_exhausted")


# --------------------------------------------------------------------------
# 2. 떨어져야 하는 것 — 판정기가 판정기 노릇을 하는가
# --------------------------------------------------------------------------

def test_항상_참인_테스트는_떨어진다():
    """「돌아가고 통과한다」만 요구하면 이 답이 만점을 받는다."""
    answer = fenced('''\
import page_range


def test_ok():
    assert True


def test_ok_too():
    assert 1 == 1


def test_ok_again():
    assert page_range is not None
''')
    v = verdict(answer)
    assert not v.passed
    assert v.detail["failure"] == "defect_survived"
    assert v.detail["killed_count"] == 0


def test_일부만_잡으면_떨어지되_잡은_수가_남는다():
    """통과율이 0 이어도 신호가 남는지. 코드 리뷰 갈래에서 배운 것이다."""
    answer = fenced('''\
import unittest

from page_range import page_range


class T(unittest.TestCase):
    def test_first_page(self):
        self.assertEqual(page_range(10, 3, 1), (0, 3))

    def test_last_partial_page(self):
        self.assertEqual(page_range(10, 3, 4), (9, 10))

    def test_past_end_is_empty(self):
        self.assertEqual(page_range(10, 3, 9), (0, 0))
''')
    v = verdict(answer)
    assert not v.passed
    assert v.detail["failure"] == "defect_survived"
    # per_page 검사를 안 봤으므로 그 결함 하나만 살아남는다
    assert v.detail["killed_count"] == 2
    survived = [d["name"] for d in v.detail["defects"] if not d["killed"]]
    assert survived == ["skips_per_page_check"]


def test_구현을_다시_쓴_답은_떨어진다():
    """대상 모듈을 안 들여오면 결함을 심어도 영원히 통과한다. 그 길을 막는다."""
    answer = fenced('''\
def page_range(total, per_page, page):
    start = (page - 1) * per_page
    return (start, min(start + per_page, total))


def test_a():
    assert page_range(10, 3, 1) == (0, 3)


def test_b():
    assert page_range(10, 3, 4) == (9, 10)


def test_c():
    assert page_range(10, 3, 2) == (3, 6)
''')
    v = verdict(answer)
    assert not v.passed
    assert v.detail["failure"] == "does_not_import_module"


def test_전부_건너뛰면_통과하지_못한다():
    """건너뛴 테스트는 실패도 통과도 아니다. 「실패 0」으로 받아 가는 길을 막는다."""
    answer = fenced('''\
import unittest

from page_range import page_range


class T(unittest.TestCase):
    @unittest.skip("나중에")
    def test_a(self):
        self.assertEqual(page_range(10, 3, 1), (0, 3))

    @unittest.skip("나중에")
    def test_b(self):
        self.assertEqual(page_range(10, 3, 4), (9, 10))

    @unittest.skip("나중에")
    def test_c(self):
        self.assertEqual(page_range(10, 3, 9), (0, 0))
''')
    v = verdict(answer)
    assert not v.passed
    assert v.detail["failure"] == "too_few_tests"
    assert v.detail["reference"]["counts"]["skipped"] == 3


def test_개수가_모자라면_떨어진다():
    answer = fenced('''\
from page_range import page_range


def test_only_one():
    assert page_range(10, 3, 1) == (0, 3)
''')
    v = verdict(answer)
    assert not v.passed
    assert v.detail["failure"] == "too_few_tests"


def test_올바른_구현에서_실패하면_떨어진다():
    answer = fenced('''\
from page_range import page_range


def test_a():
    assert page_range(10, 3, 1) == (0, 3)


def test_b():
    assert page_range(10, 3, 4) == (9, 10)


def test_wrong_expectation():
    assert page_range(10, 3, 1) == (1, 4)
''')
    v = verdict(answer)
    assert not v.passed
    assert v.detail["failure"] == "fails_on_correct_source"
    assert v.detail["reference"]["counts"]["failed"] == 1
    assert v.detail["reference"]["failed"][0]["id"].endswith("test_wrong_expectation")


def test_테스트를_하나도_안_쓰면_떨어진다():
    answer = fenced("import page_range\n\nx = 1\n")
    v = verdict(answer)
    assert not v.passed
    assert v.detail["failure"] == "no_tests_collected"


def test_코드_블록이_없으면_떨어진다():
    v = verdict("테스트를 쓰려면 먼저 경계 조건을 정리해야 합니다. 다음 회차에 드리겠습니다.")
    assert not v.passed
    assert v.detail["failure"] == "no_code_block"


def test_문법이_틀리면_떨어진다():
    v = verdict(fenced("from page_range import page_range\n\ndef test_a(:\n    pass\n"))
    assert not v.passed
    assert v.detail["failure"] == "syntax_error"


def test_빈_응답은_떨어진다():
    v = verdict("")
    assert not v.passed
    assert v.detail["failure"] == "no_code_block"


def test_올바른_구현에서_멈춰_서면_떨어진다():
    answer = fenced('''\
from page_range import page_range


def test_a():
    assert page_range(10, 3, 1) == (0, 3)


def test_b():
    assert page_range(10, 3, 4) == (9, 10)


def test_hangs():
    while True:
        pass
''')
    v = verdict(answer)
    assert not v.passed
    assert v.detail["failure"] == "out_of_time_on_correct_source"


# --------------------------------------------------------------------------
# 3. 격리 — 그리고 우리 쪽 제약을 모델의 오답으로 세지 않는가
# --------------------------------------------------------------------------

def test_네트워크를_쓰면_거절되고_오답으로_세지_않는다():
    answer = fenced('''\
import socket

from page_range import page_range


def test_a():
    assert page_range(10, 3, 1) == (0, 3)


def test_b():
    assert page_range(10, 3, 4) == (9, 10)


def test_calls_out():
    socket.create_connection(("example.com", 80))
''')
    v = verdict(answer)
    assert not v.passed
    # 「테스트가 틀렸다」(fails_on_correct_source)가 아니라 「실행기가 거절했다」로
    # 찍혀야 한다. 우리 쪽 제약을 모델의 실력으로 기록하지 않는다.
    assert v.detail["failure"] == "sandbox_denied_on_reference"
    assert v.detail["reference"]["denied"] == 1


def test_설치된_패키지는_보이지_않는다():
    """재현 가능성 때문에 표준 라이브러리만 쓴다. 그 사실이 결과에 드러나야 한다."""
    answer = fenced("import pytest\n\nfrom page_range import page_range\n\n"
                    "def test_a():\n    assert page_range(10, 3, 1) == (0, 3)\n")
    v = verdict(answer)
    assert not v.passed
    assert v.detail["failure"] == "import_error_on_reference"
    assert "pytest" in v.detail["reference"]["import_error"]


def test_격리_내역이_판정_결과에_실린다():
    v = verdict(fenced(GOOD_TEST))
    iso = v.detail["isolation"]
    assert "rlimit_cpu" in iso["layers"]
    assert "python_network_guard" in iso["layers"]
    assert iso["platform"] == sys.platform
    # 커널 경계가 아니라는 사실은 문서가 아니라 **레코드**에 남아야 한다.
    assert "not a kernel namespace" in iso["network_boundary"]


def test_플랫폼별_메모리_한도_보고가_사실과_맞다():
    """Linux 는 rlimit_as 를 보고하고, Darwin 은 미적용 사실을 레코드에 드러낸다."""
    limits = Limits()
    linux_iso = isolation_report(limits, platform="linux")
    assert linux_iso["platform"] == "linux"
    assert "rlimit_as" in linux_iso["layers"]
    assert linux_iso["memory_rlimit_enforced"] is True
    assert linux_iso["platform_notes"] == []

    darwin_iso = isolation_report(limits, platform="darwin")
    assert darwin_iso["platform"] == "darwin"
    assert "rlimit_as" not in darwin_iso["layers"]
    assert "rlimit_cpu" in darwin_iso["layers"]
    assert "rlimit_fsize" in darwin_iso["layers"]
    assert "rlimit_nproc" in darwin_iso["layers"]
    assert darwin_iso["memory_rlimit_enforced"] is False
    assert any("RLIMIT_AS" in note for note in darwin_iso["platform_notes"])

    no_mem = isolation_report(Limits(memory_mb=0), platform="darwin")
    assert no_mem["memory_rlimit_enforced"] is False
    assert no_mem["platform_notes"] == []


# --------------------------------------------------------------------------
# 4. 로드 단계 — 풀 수 없는 문제를 실행 전에 걸러낸다
# --------------------------------------------------------------------------

def test_심을_수_없는_결함은_로드에서_걸린다():
    bad = spec(defects=[{"name": "nowhere", "why": "원본에 없는 문자열",
                         "replace": [{"old": "존재하지 않는 코드", "new": "x"}]}])
    problems = build_judge(bad).validate(make_task(judge_spec=bad))
    assert any("0번" in p for p in problems), problems


def test_여러_번_나오는_문자열은_로드에서_걸린다():
    bad = spec(defects=[{"name": "ambiguous", "why": "여러 곳에 있다",
                         "replace": [{"old": "page", "new": "pg"}]}])
    problems = build_judge(bad).validate(make_task(judge_spec=bad))
    assert any("정확히 1번" in p for p in problems), problems


def test_원본과_같은_결함은_로드에서_걸린다():
    bad = spec(defects=[{"name": "noop", "why": "아무것도 안 바꾼다",
                         "replace": [{"old": "return (0, 0)", "new": "return (0, 0)"}]}])
    problems = build_judge(bad).validate(make_task(judge_spec=bad))
    assert any("원본과 같다" in p for p in problems), problems


def test_결함이_없으면_로드에서_걸린다():
    bad = spec(defects=[])
    problems = build_judge(bad).validate(make_task(judge_spec=bad))
    assert any("결함 구현이 하나도 없다" in p for p in problems), problems


def test_사유를_안_적은_결함은_로드에서_걸린다():
    bad = spec(defects=[{"name": "silent",
                         "replace": [{"old": "return (0, 0)", "new": "return (0, 1)"}]}])
    problems = build_judge(bad).validate(make_task(judge_spec=bad))
    assert any("why 가 비어 있다" in p for p in problems), problems


def test_대상_도구_출력이_없으면_로드에서_걸린다():
    judge = build_judge(SPEC)
    task = make_task(label="다른이름.py")
    problems = judge.validate(task)
    assert any("도구 출력이 없다" in p for p in problems), problems


def test_모범_답안이_없으면_로드에서_걸린다():
    bad = spec(self_test="")
    problems = build_judge(bad).validate(make_task(judge_spec=bad))
    assert any("self_test 가 비어 있다" in p for p in problems), problems


def test_module_이_경로면_로드에서_걸린다():
    bad = spec(module="pkg/page_range.py")
    problems = build_judge(bad).validate(make_task(judge_spec=bad))
    assert any("경로 없는 .py" in p for p in problems), problems


def test_모르는_한도_항목은_스펙_오류다():
    with pytest.raises(JudgeSpecError):
        build_judge(spec(limits={"wall_seconds": 5}))


def test_필수_항목이_빠지면_스펙_오류다():
    bad = dict(SPEC)
    del bad["module"]
    with pytest.raises(JudgeSpecError):
        build_judge(bad)


def test_타입을_모르면_None():
    assert build_judge({"type": "run_generated_tests_v9"}) is None


# --------------------------------------------------------------------------
# 5. 코드 꺼내기
# --------------------------------------------------------------------------

def test_파이썬_블록을_다른_언어_블록보다_먼저_고른다():
    text = "```json\n{\"a\": 1}\n```\n\n```python\ndef test_x():\n    pass\n```"
    source, info = extract_test_source(text)
    assert info["mode"] == "fenced_python"
    assert source == "def test_x():\n    pass"


def test_산문만_있으면_코드로_보지_않는다():
    source, info = extract_test_source("테스트는 네 가지 경계 조건을 봐야 합니다.")
    assert source == ""
    assert info["mode"] == "none"


def test_닫히지_않은_블록도_읽는다():
    """길이 제한에 걸려 닫는 표시가 잘린 응답을 형식 때문에 떨어뜨리지 않는다."""
    source, info = extract_test_source("```python\ndef test_x():\n    pass\n")
    assert info["mode"] == "fenced_python"
    assert "def test_x" in source


# --------------------------------------------------------------------------
# 6. 실제 fixture — 선언한 결함을 모범 답안이 실제로 잡는가
# --------------------------------------------------------------------------

def test_실제_fixture_가_전부_로드된다():
    report = load_tasks(ROOT / "data" / "public", families=["test_generation"])
    assert report.tasks, report.summary()
    assert report.skipped == [], report.summary()


def test_실제_fixture_가_풀_수_있는_문제다():
    """모범 답안이 심어 둔 결함을 전부 잡아야 한다. 못 잡는 결함이 있으면 그
    fixture 는 아무도 통과할 수 없고, 그건 모델이 아니라 fixture 를 재는 것이다."""
    report = load_tasks(ROOT / "data" / "public", families=["test_generation"])
    for task in report.tasks:
        assert isinstance(task.judge, GeneratedTests)
        v = task.judge.self_check(task)
        assert v.passed, (task.task_id, v.detail.get("failure"),
                          v.detail.get("reference", {}).get("failed"),
                          [d for d in v.detail.get("defects", []) if not d["killed"]])
