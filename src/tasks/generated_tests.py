"""실행 기반 판정기 — 모델이 쓴 테스트를 **실제로 돌려서** 판정한다.

## 왜 돌려 보는가

테스트 생성 태스크는 지금까지 비어 있었다. 규칙 매칭으로는 판정할 수가 없어서다.
응답에 ``assert`` 가 몇 번 나오는지 세는 판정기는 테스트의 품질이 아니라 글자 수를
잰다. 그래서 이 갈래는 **돌려 보는 것 말고 판정 방법이 없다.**

## 돌리기만 해서는 아무것도 재지 못한다

그런데 「돌아가고 통과한다」는 기준은 한 줄로 만족된다.

```python
def test_ok():
    assert True
```

이게 통과하면 판정기가 재는 것은 파이썬 문법 능력이다. 그래서 **양쪽을 요구한다.**

1. **올바른 구현에서 전부 통과할 것.** 통과하지 못하는 테스트는 틀린 테스트다
2. **심어 둔 결함 구현마다 최소 한 개가 실패할 것.** 결함을 통과시키는 테스트는
   테스트가 아니다

이 모양은 위치 판정기(``locations.py``)의 정답 지점과 함정 지점 구조와 같다 —
**맞혀야 할 것을 맞히고, 걸려서는 안 되는 것에 걸리지 않는다.** 한쪽만 요구하면
반대쪽으로 빠져나갈 길이 열린다. 위 ``assert True`` 는 1번만 요구할 때 통과하고,
모든 것을 실패시키는 테스트는 2번만 요구할 때 통과한다.

「결함 구현」은 원본 코드의 한 곳을 바꿔 심은 잘못된 버전을 말한다. fixture 가
``replace`` 로 선언하고, 무엇을 망가뜨렸는지 ``why`` 에 사람 말로 적는다.

## 통과율이 0 이어도 신호가 남게 한다

코드 리뷰 갈래에서 배운 것이 하나 있다 — 통과율이 0 이면 옵션을 **구분하지 못한다**
(측정 방법 문서 §7.3). 0 과 0 은 어느 쪽이 나은지 말해 주지 않는다.

그래서 이 판정기는 통과 여부와 **함께 결함을 몇 개 잡았는지**(``killed_count``)를
기록한다. 셋 중 둘을 잡은 답과 하나도 못 잡은 답은 둘 다 실패지만 같지 않다.
통과율이 0 으로 눌려도 이 값은 움직인다.

**다만 이건 부차 지표다.** 통과 1건당 비용의 분모는 여전히 통과 건수이고,
``killed_count`` 를 통과율처럼 인용하지 않는다.

## 채점의 기준은 압축 전 원문이다

올바른 구현은 ``source_from`` 이 지목한 도구 출력에서 가져오되 **압축 전 원문**을
쓴다. 모델이 무엇을 받았는지가 아니라 무엇이 정답인지를 기준으로 채점해야 하기
때문이다. 위치 판정기가 근거를 압축 전 fixture 와 대조하는 것과 같은 규칙이다.

## 어디서 돌리는가

``sandbox.py`` 의 격리 실행기다. 시간 제한·자원 제한·네트워크 차단이 거기 있고,
**무엇을 실제로 걸었는지**가 판정 결과의 ``isolation`` 에 그대로 실린다.
그 실행기의 네트워크 차단은 커널 경계가 아니며 그 사실도 함께 실린다.

실행기가 **거절해서** 실패한 것과 **테스트가 틀려서** 실패한 것은 구분해서 센다.
전자를 오답으로 세면 우리 쪽 제약을 모델의 실력으로 기록하게 된다.

## 결함 구현이 멈춰 서면

결함을 심었더니 실행이 시간 제한에 걸리는 일이 있다. 무한 루프가 대표적이다.
이때는 **잡은 것으로 센다** — 올바른 구현에서는 같은 한도 안에 멀쩡히 끝났으므로
멈춰 섰다는 것 자체가 테스트가 드러낸 차이다. 대신 무엇으로 잡았는지를
``kill_signal`` 에 남겨 실패 단언으로 잡은 것과 섞이지 않게 한다.
"""

from __future__ import annotations

import ast
import json
import re
import signal
from dataclasses import dataclass, field
from typing import Any

from .base import JudgeResult, Task
from .sandbox import Limits, isolation_report, run_isolated

__all__ = ["Defect", "GeneratedTests", "extract_test_source", "build"]

JUDGE_VERSION = 1
JUDGE_NAME = "run_generated_tests"

TEST_FILE = "test_generated.py"
TEST_MODULE = "test_generated"
RUNNER_FILE = "_run_tests.py"
RESULT_FILE = "_result.json"

# 격리 안쪽에서 도는 수집·실행기. 표준 라이브러리만 쓴다 — 인터프리터를 ``-S`` 로
# 띄우므로 설치된 패키지는 경로에 없다. pytest 를 부르는 테스트는 여기서 들여오기부터
# 실패하고, 그 사실이 결과에 그대로 남는다.
_RUNNER_SOURCE = '''\
"""생성된 테스트를 모아 돌리고 기계가 읽을 요약을 파일로 남긴다.

요약을 표준 출력에 쓰지 않는 이유가 있다. 출력은 길면 잘리고, 잘리는 자리가
하필 요약이면 판정기가 읽을 것이 사라진다. 사람이 읽는 원본은 출력에, 기계가
읽는 요약은 파일에 둔다.
"""

import json
import traceback
import unittest

TEST_MODULE = "%(module)s"
RESULT_FILE = "%(result)s"
DENIED = "sandbox_denied"
DETAIL_CHARS = 1200
MAX_DETAILS = 8

result = {
    "import_error": None,
    "collected": [],
    "executed": 0,
    "counts": {"passed": 0, "failed": 0, "error": 0, "skipped": 0},
    "denied": 0,
    "failed": [],
    "failed_omitted": 0,
}


def write():
    with open(RESULT_FILE, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False)


def clip(text):
    text = text or ""
    if len(text) <= DETAIL_CHARS:
        return text
    return text[:DETAIL_CHARS] + ("\\n...(%%d자 생략)" %% (len(text) - DETAIL_CHARS))


try:
    import importlib
    mod = importlib.import_module(TEST_MODULE)
except BaseException:
    trace = traceback.format_exc()
    result["import_error"] = clip(trace)
    if DENIED in trace:
        result["denied"] += 1
    write()
    raise SystemExit(0)

loader = unittest.TestLoader()
suite = unittest.TestSuite()
plain = {}

for _name in sorted(vars(mod)):
    obj = getattr(mod, _name)
    if isinstance(obj, type) and issubclass(obj, unittest.TestCase):
        # 들여온 이름(unittest.TestCase 자체 등)은 세지 않는다
        if getattr(obj, "__module__", None) == mod.__name__:
            suite.addTests(loader.loadTestsFromTestCase(obj))
    elif _name.startswith("test") and callable(obj):
        if getattr(obj, "__module__", None) == mod.__name__:
            plain[_name] = (lambda f: lambda self: f())(obj)

if plain:
    # 클래스 밖에 쓴 test_* 함수. unittest 가 한 갈래로 다루도록 묶는다.
    # 인자를 받는 함수(pytest fixture 를 기대하는 형태)는 여기서 TypeError 로
    # 드러난다 — 조용히 건너뛰지 않는다.
    holder = type("PlainFunctions", (unittest.TestCase,), dict(plain))
    holder.__module__ = mod.__name__
    suite.addTests(loader.loadTestsFromTestCase(holder))


def flatten(node):
    for item in node:
        if isinstance(item, unittest.TestSuite):
            for sub in flatten(item):
                yield sub
        else:
            yield item


tests = list(flatten(suite))
result["collected"] = [t.id() for t in tests]


class Recorder(unittest.TestResult):
    def __init__(self):
        unittest.TestResult.__init__(self)
        self.outcome = {}

    def startTest(self, test):
        unittest.TestResult.startTest(self, test)
        self.outcome[test.id()] = ("passed", None)

    def addError(self, test, err):
        unittest.TestResult.addError(self, test, err)
        self.outcome[test.id()] = ("error", self.fmt(err))

    def addFailure(self, test, err):
        unittest.TestResult.addFailure(self, test, err)
        self.outcome[test.id()] = ("failed", self.fmt(err))

    def addSkip(self, test, reason):
        unittest.TestResult.addSkip(self, test, reason)
        self.outcome[test.id()] = ("skipped", reason)

    def addExpectedFailure(self, test, err):
        unittest.TestResult.addExpectedFailure(self, test, err)
        self.outcome[test.id()] = ("skipped", "expected failure")

    def addUnexpectedSuccess(self, test):
        unittest.TestResult.addUnexpectedSuccess(self, test)
        self.outcome[test.id()] = ("failed", "unexpected success")

    def fmt(self, err):
        return clip("".join(traceback.format_exception(err[0], err[1], err[2])))


recorder = Recorder()
suite.run(recorder)
result["executed"] = recorder.testsRun

for tid in sorted(recorder.outcome):
    kind, detail = recorder.outcome[tid]
    result["counts"][kind] = result["counts"].get(kind, 0) + 1
    if kind in ("failed", "error"):
        if detail and DENIED in detail:
            result["denied"] += 1
        if len(result["failed"]) < MAX_DETAILS:
            result["failed"].append({"id": tid, "kind": kind, "detail": detail})
        else:
            result["failed_omitted"] += 1

write()
'''  % {"module": TEST_MODULE, "result": RESULT_FILE}


# 판정이 왜 그렇게 났는지를 부르는 이름. 레코드에 이 문자열이 그대로 남으므로
# 줄임말을 쓰지 않는다.
FAILURE_NO_CODE = "no_code_block"                     # 코드 블록을 찾지 못했다
FAILURE_SYNTAX = "syntax_error"                       # 파이썬으로 파싱되지 않는다
FAILURE_NO_IMPORT = "does_not_import_module"          # 대상 모듈을 들여오지 않는다
FAILURE_NO_RESULT = "runner_no_result"                # 실행기가 요약을 남기지 못했다
FAILURE_TIMEOUT = "out_of_time_on_correct_source"     # 올바른 구현에서 시간이 다 됐다
FAILURE_IMPORT = "import_error_on_reference"          # 올바른 구현에서 들여오기 실패
FAILURE_DENIED = "sandbox_denied_on_reference"        # 실행기가 거절했다 (우리 쪽 제약)
FAILURE_NO_TESTS = "no_tests_collected"               # 테스트를 하나도 못 모았다
FAILURE_TOO_FEW = "too_few_tests"                     # 최소 개수에 못 미친다
FAILURE_REFERENCE = "fails_on_correct_source"         # 올바른 구현에서 실패한다
FAILURE_SURVIVED = "defect_survived"                  # 못 잡은 결함 구현이 있다
FAILURE_PATCH = "defect_patch_failed"                 # 결함을 심지 못했다 (저장소 오류)

_FENCE = re.compile(r"```([A-Za-z0-9_+.-]*)[ \t]*\r?\n(.*?)(?:```|\Z)", re.DOTALL)
_PY_LANGS = {"python", "py", "python3", "pytest"}


def _compiles(source: str) -> bool:
    try:
        compile(source, "<generated>", "exec")
    except SyntaxError:
        return False
    except ValueError:      # 널 바이트 등
        return False
    return True


def extract_test_source(text: str) -> tuple[str, dict[str, Any]]:
    """응답에서 테스트 코드를 꺼낸다.

    ```python 블록을 먼저 찾고, 없으면 언어를 안 적은 블록을 본다. 블록이 아예
    없으면 응답 전체를 코드로 보되 **파싱되고 테스트 함수가 있을 때만** 받는다 —
    산문을 코드로 오인해 문법 오류로 떨어뜨리지 않기 위해서다.

    블록이 여럿이면 순서대로 잇는다. 들여오기와 본문을 나눠 적는 답이 흔한데
    그걸 형식 때문에 떨어뜨릴 이유가 없다. 대신 **몇 개를 이었는지 기록한다** —
    이 경로를 탄 답은 나중에 따로 들여다볼 수 있어야 한다.
    """
    blocks = _FENCE.findall(text or "")
    tagged = [body for lang, body in blocks if lang.lower() in _PY_LANGS]
    mode = "fenced_python"
    picked = tagged
    if not picked:
        picked = [body for lang, body in blocks if not lang]
        mode = "fenced_untagged"
    if not picked:
        raw = (text or "").strip()
        if raw and "def test" in raw and _compiles(raw):
            return raw, {"mode": "unfenced", "blocks": 0, "chars": len(raw)}
        return "", {"mode": "none", "blocks": len(blocks), "chars": 0}
    source = "\n\n".join(body.strip("\n") for body in picked)
    return source, {"mode": mode, "blocks": len(picked), "chars": len(source)}


def _imports(source: str) -> set[str]:
    """소스가 들여오는 최상위 모듈 이름."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


@dataclass(frozen=True)
class Defect:
    """일부러 망가뜨린 구현 하나.

    ``replace`` 는 원본에서 ``old`` 를 ``new`` 로 바꾸는 치환 목록이다. ``old`` 가
    원본에 **정확히 한 번** 있어야 하고, 바꾼 결과가 파싱되어야 하며, 원본과 달라야
    한다. 셋 중 하나라도 어긋나면 로드 단계에서 거부한다 — 참조 쌍 선언이 원문에
    없으면 거부하는 것과 같은 이유다. 심지 못한 결함은 아무도 못 잡고, 그러면
    압축기가 아니라 fixture 를 재게 된다.
    """

    name: str
    replace: tuple[tuple[str, str], ...]
    why: str = ""

    def apply(self, source: str) -> str:
        out = source
        for old, new in self.replace:
            hits = out.count(old)
            if hits != 1:
                raise ValueError(
                    f"결함 '{self.name}': 바꿀 문자열이 원본에 {hits}번 나온다 "
                    f"(정확히 1번이어야 한다): {old[:60]!r}"
                )
            out = out.replace(old, new, 1)
        if out == source:
            raise ValueError(f"결함 '{self.name}': 원본과 같다")
        if not _compiles(out):
            raise ValueError(f"결함 '{self.name}': 바꾼 결과가 파싱되지 않는다")
        return out


@dataclass
class GeneratedTests:
    """생성된 테스트를 격리 실행해 판정한다."""

    module: str                       # 사본을 쓸 파일 이름. 예: page_range.py
    source_from: str                  # 올바른 구현을 가져올 도구 출력 label
    defects: tuple[Defect, ...]
    self_test: str                    # 이 fixture 가 풀 수 있음을 보이는 모범 답안
    min_tests: int = 1                # 통과해야 할 최소 테스트 수
    limits: Limits = field(default_factory=Limits)
    name: str = JUDGE_NAME

    # ------------------------------------------------------------------ 로드 검사

    def validate(self, task: Task) -> list[str]:
        """로드 단계 검사. 문제를 문자열 목록으로 돌려주면 fixture 가 빠진다."""
        problems: list[str] = []

        if "/" in self.module or "\\" in self.module or not self.module.endswith(".py"):
            problems.append(f"module 은 경로 없는 .py 파일 이름이어야 한다: {self.module!r}")
        if self.min_tests < 1:
            problems.append("min_tests 는 1 이상이어야 한다")
        if not self.defects:
            problems.append("결함 구현이 하나도 없다 — 그러면 아무 테스트나 통과한다")

        source = self._correct_source(task)
        if source is None:
            labels = [t.label for t in task.tool_outputs]
            problems.append(f"source_from={self.source_from!r} 인 도구 출력이 없다 (있는 것: {labels})")
            return problems
        if not _compiles(source):
            problems.append(f"{self.source_from!r} 의 내용이 파싱되지 않는다")
            return problems

        seen: set[str] = set()
        for defect in self.defects:
            if defect.name in seen:
                problems.append(f"결함 이름이 겹친다: {defect.name}")
            seen.add(defect.name)
            if not defect.why:
                problems.append(f"결함 '{defect.name}': why 가 비어 있다 — 무엇을 망가뜨렸는지 적는다")
            try:
                defect.apply(source)
            except ValueError as exc:
                problems.append(str(exc))

        if not self.self_test.strip():
            problems.append("self_test 가 비어 있다 — 풀 수 있는 문제인지 보일 수 없다")
        elif not _compiles(self.self_test):
            problems.append("self_test 가 파싱되지 않는다")

        return problems

    # -------------------------------------------------------------------- 판정

    def judge(self, response_text: str, task: Task) -> JudgeResult:
        detail: dict[str, Any] = {
            "judge_version": JUDGE_VERSION,
            "module": self.module,
            "source_from": self.source_from,
            "min_tests": self.min_tests,
            "defect_count": len(self.defects),
            "killed_count": 0,
            "isolation": isolation_report(self.limits),
        }

        source, extraction = extract_test_source(response_text)
        detail["extraction"] = extraction
        if not source:
            return self._fail(detail, FAILURE_NO_CODE)
        if not _compiles(source):
            return self._fail(detail, FAILURE_SYNTAX)

        stem = self.module[:-3]
        if stem not in _imports(source):
            # 대상 모듈을 안 들여오는 테스트는 대상을 재지 않는다. 구현을 테스트
            # 파일 안에 다시 써 놓고 그 사본을 시험하는 답이 여기서 걸린다 —
            # 그런 테스트는 결함을 심어도 영원히 통과한다.
            detail["imported"] = sorted(_imports(source))
            return self._fail(detail, FAILURE_NO_IMPORT)

        correct = self._correct_source(task)
        if correct is None:
            return self._fail(detail, FAILURE_PATCH, note=f"{self.source_from!r} 도구 출력이 없다")

        # 1) 올바른 구현에서 전부 통과하는가
        proc, summary = self._run(correct, source)
        detail["reference"] = _reference_detail(proc, summary)
        problem = _reference_problem(proc, summary, self.min_tests)
        if problem:
            return self._fail(detail, problem)

        # 2) 심어 둔 결함을 전부 잡는가
        records = []
        killed = 0
        for defect in self.defects:
            try:
                broken = defect.apply(correct)
            except ValueError as exc:
                return self._fail(detail, FAILURE_PATCH, note=str(exc))
            proc, summary = self._run(broken, source)
            record = _defect_detail(defect, proc, summary)
            killed += int(record["killed"])
            records.append(record)
        detail["defects"] = records
        detail["killed_count"] = killed

        if killed < len(self.defects):
            return self._fail(detail, FAILURE_SURVIVED)

        detail["failure"] = None
        return JudgeResult(passed=True, detail=detail)

    # ------------------------------------------------------------------- 내부

    def _correct_source(self, task: Task) -> str | None:
        """올바른 구현. **압축 전 원문**을 쓴다 — 채점 기준은 정답이지 입력이 아니다."""
        for output in task.tool_outputs:
            if output.label == self.source_from:
                return output.content
        return None

    def _run(self, module_source: str, test_source: str):
        files = {
            self.module: module_source,
            TEST_FILE: test_source,
            RUNNER_FILE: _RUNNER_SOURCE,
        }
        proc = run_isolated(files, RUNNER_FILE, limits=self.limits, artifacts=[RESULT_FILE])
        raw = proc.artifacts.get(RESULT_FILE)
        summary = None
        if raw:
            try:
                summary = json.loads(raw)
            except ValueError:
                summary = None
        return proc, summary

    @staticmethod
    def _fail(detail: dict[str, Any], failure: str, note: str | None = None) -> JudgeResult:
        detail["failure"] = failure
        if note:
            detail["failure_note"] = note
        return JudgeResult(passed=False, detail=detail)

    # ------------------------------------------------------- fixture 자체 점검

    def self_check(self, task: Task) -> JudgeResult:
        """fixture 가 선언한 모범 답안으로 자기 자신을 판정한다.

        이게 통과하지 못하는 fixture 는 **풀 수 없는 문제**다. 심어 둔 결함을 아무도
        못 잡거나, 올바른 구현이 자기 테스트를 통과하지 못한다는 뜻이기 때문이다.
        모델을 부르지 않으므로 비용이 들지 않는다.
        """
        return self.judge("```python\n" + self.self_test + "\n```", task)


def _reference_detail(proc, summary) -> dict[str, Any]:
    """올바른 구현 실행의 상세. **원본을 그대로 남긴다.**

    여기가 실패하면 읽는 쪽이 왜인지 알아야 하므로 표준 출력·오류를 함께 싣는다.
    결함 구현 쪽(아래)은 판정에 필요한 것만 남긴다 — 결함마다 원본을 다 실으면
    결과 파일이 실행 기록이 아니라 로그 더미가 된다.
    """
    out = dict(proc.as_dict())
    if summary is None:
        out["summary"] = None
        return out
    out["executed"] = summary.get("executed", 0)
    out["counts"] = summary.get("counts", {})
    out["denied"] = summary.get("denied", 0)
    out["collected"] = summary.get("collected", [])
    if summary.get("import_error"):
        out["import_error"] = summary["import_error"]
    if summary.get("failed"):
        out["failed"] = summary["failed"]
    if summary.get("failed_omitted"):
        out["failed_omitted"] = summary["failed_omitted"]
    return out


def _out_of_time(proc) -> str | None:
    """시간이 다 되어 끝난 실행인가. 아니면 None.

    두 갈래가 있고 어느 쪽인지는 **무엇을 하다 걸렸느냐**로 갈린다. 잠들어 있으면
    벽시계가 먼저 끊고(``timed_out``), 계산을 돌고 있으면 프로세서 시간 한도가 먼저
    끊는다(``SIGXCPU``). 둘을 한 이름으로 묶으면 무한 루프의 두 형태 중 하나를
    놓치므로 나눠서 본다.
    """
    if proc.timed_out:
        return "timed_out"
    if proc.returncode == -signal.SIGXCPU:
        return "cpu_exhausted"
    return None


def _reference_problem(proc, summary, min_tests: int) -> str | None:
    """올바른 구현 실행이 통과 조건을 만족하는가. 만족하면 None."""
    if _out_of_time(proc):
        # 올바른 구현에서 멈춰 서는 테스트다. 결함 구현 쪽의 시간 초과는 「잡았다」로
        # 세지만(_defect_detail), 그 셈이 성립하는 전제가 **여기서 안 걸리는 것**이다.
        return FAILURE_TIMEOUT
    if summary is None:
        return FAILURE_NO_RESULT
    if summary.get("denied"):
        # 실행기가 거절한 것을 오답으로 세지 않는다. 우리 쪽 제약이기 때문이다.
        return FAILURE_DENIED
    if summary.get("import_error"):
        return FAILURE_IMPORT
    counts = summary.get("counts", {})
    if not summary.get("collected"):
        return FAILURE_NO_TESTS
    if counts.get("failed", 0) or counts.get("error", 0):
        return FAILURE_REFERENCE
    # 건너뛴 테스트는 세지 않는다. 전부 건너뛰고 「실패 0」을 받아 가는 길을 막는다.
    if counts.get("passed", 0) < min_tests:
        return FAILURE_TOO_FEW
    return None


def _defect_detail(defect: Defect, proc, summary) -> dict[str, Any]:
    """결함 구현 하나를 잡았는지.

    잡았다고 세는 조건은 둘 중 하나다.

    - **실패 단언이 하나라도 났다** (실행기 거절로 인한 실패는 빼고 센다)
    - **시간이 다 됐다** — 올바른 구현은 같은 한도 안에서 끝났으므로 멈춰 섰다는 것
      자체가 테스트가 드러낸 차이다

    무엇으로 잡았는지는 ``kill_signal`` 에 남긴다. 실패 단언으로 잡은 것과
    멈춰서 잡은 것을 나중에 나눠 볼 수 있어야 하기 때문이다.
    """
    record: dict[str, Any] = {
        "name": defect.name,
        "why": defect.why,
        "killed": False,
        "kill_signal": None,
        "wall_ms": round(proc.wall_ms, 3),
    }
    out_of_time = _out_of_time(proc)
    if out_of_time:
        record["killed"] = True
        record["kill_signal"] = out_of_time
        return record
    if summary is None:
        record["reason"] = FAILURE_NO_RESULT
        record["returncode"] = proc.returncode
        record["stderr"] = proc.stderr
        return record

    counts = summary.get("counts", {})
    denied = summary.get("denied", 0)
    real_failures = counts.get("failed", 0) + counts.get("error", 0) - denied
    record["executed"] = summary.get("executed", 0)
    record["counts"] = counts
    if denied:
        record["denied"] = denied

    if summary.get("import_error"):
        # 결함을 심었더니 테스트 파일이 들여오기부터 실패한다. 실행기가 거절한
        # 것이 아니라면 테스트가 차이를 드러낸 것으로 본다.
        if denied:
            record["reason"] = FAILURE_DENIED
        else:
            record["killed"] = True
            record["kill_signal"] = "import_error"
        return record

    if real_failures > 0:
        record["killed"] = True
        record["kill_signal"] = "test_failed"
        record["failing"] = real_failures
        return record

    record["reason"] = FAILURE_DENIED if denied else "all_tests_passed"
    return record


def build(spec: dict[str, Any]):
    """fixture 의 judge 스펙을 판정기로.

    스펙이 잘못된 경우는 ``judges.build_judge`` 가 ``JudgeSpecError`` 로 바꾼다 —
    타입을 모르는 경우(fixture 제외)와 구분해야 하기 때문이다.
    """
    defects = []
    for raw in spec.get("defects", []):
        pairs = tuple(
            (str(item["old"]), str(item["new"]))
            for item in raw["replace"]
        )
        if not pairs:
            raise ValueError(f"결함 '{raw.get('name')}': replace 가 비어 있다")
        defects.append(
            Defect(name=str(raw["name"]), replace=pairs, why=str(raw.get("why", "")))
        )

    limit_spec = spec.get("limits") or {}
    unknown = set(limit_spec) - set(Limits().as_dict())
    if unknown:
        raise ValueError(f"모르는 실행 한도 항목: {sorted(unknown)}")
    limits = Limits(**limit_spec) if limit_spec else Limits()

    return GeneratedTests(
        module=str(spec["module"]),
        source_from=str(spec["source_from"]),
        defects=tuple(defects),
        self_test=str(spec.get("self_test", "")),
        min_tests=int(spec.get("min_tests", 1)),
        limits=limits,
    )


def _main(argv: list[str]) -> int:
    """fixture 자체 점검. ``python -m src.tasks.generated_tests --check data/public``

    모델을 부르지 않는다. 각 fixture 의 모범 답안으로 판정기를 돌려서 **풀 수 있는
    문제인지**를 확인한다. 심은 결함을 모범 답안이 못 잡으면 여기서 걸린다.
    """
    import argparse

    from .registry import load_tasks

    parser = argparse.ArgumentParser(description="실행 기반 판정기 fixture 점검")
    parser.add_argument("--check", metavar="DIR", default="data/public")
    args = parser.parse_args(argv)

    report = load_tasks(args.check)
    for path, reason in report.skipped:
        print(f"  건너뜀  {path}: {reason}")
    # 이름으로 고른다. ``python -m`` 으로 부르면 이 파일이 두 번 적재돼서
    # (``src.tasks.generated_tests`` 한 번, ``__main__`` 한 번) 클래스 객체가 둘이 되고,
    # ``isinstance`` 는 판정기를 만든 쪽과 여기가 서로 다른 객체를 보게 되어 늘 거짓이 된다.
    targets = [t for t in report.tasks
               if getattr(t.judge, "name", "") == JUDGE_NAME]
    if not targets:
        print(f"[check] {args.check} 에 실행 기반 판정기를 쓰는 fixture 가 없다.")
        return 0

    failed = 0
    for task in targets:
        verdict = task.judge.self_check(task)
        killed = verdict.detail.get("killed_count", 0)
        total = verdict.detail.get("defect_count", 0)
        ref = verdict.detail.get("reference") or {}
        counts = ref.get("counts") or {}
        if verdict.passed:
            print(
                f"  통과  {task.task_id}  테스트 {counts.get('passed', 0)}개 통과, "
                f"결함 {killed}/{total} 잡음"
            )
        else:
            failed += 1
            print(f"  실패  {task.task_id}  사유={verdict.detail.get('failure')} "
                  f"결함 {killed}/{total} 잡음")
            for item in ref.get("failed", [])[:2]:
                print(f"        {item['id']}: {item['detail'].splitlines()[-1]}")
            for item in verdict.detail.get("defects", []):
                if not item["killed"]:
                    print(f"        못 잡은 결함: {item['name']} ({item.get('reason')})")

    print(f"[check] {len(targets)}개 중 {len(targets) - failed}개 통과")
    return 1 if failed else 0


if __name__ == "__main__":     # pragma: no cover
    import sys

    raise SystemExit(_main(sys.argv[1:]))
