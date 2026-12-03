"""참조 쌍(정의–사용) 축 자체 시험.

**이 시험이 무엇을 지키는지.** 이 축은 지금 실측에서 12쌍 전부 `intact` 를 낸다.
아무것도 잡지 못하는 자와 아무것도 없는 것을 본 자는 결과가 같으므로, **끊었을 때
실제로 끊겼다고 말하는지**를 여기서 보인다. 네 상태를 하나씩 만들어 확인하고,
「정보는 남았는데 표기만 달라진」 경우를 살아 있다고 세는지도 함께 본다.

또 하나 — 이 축은 **판정에 영향을 주지 않아야 한다.** 참조가 끊겨도 통과/실패는
그대로여야 하고, 쌍을 선언하지 않은 fixture 는 0 이 아니라 기록 없음이어야 한다.
그 둘도 여기서 확인한다.

실행: python3 -m pytest tests/test_references.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.compressors import get_compressor              # noqa: E402
from src.compressors import passthrough as _passthrough  # noqa: E402,F401
from src.compressors import structural as _structural    # noqa: E402,F401
from src.tasks.references import (                      # noqa: E402
    BOTH_LOST, DANGLING, INTACT, USE_LOST,
    ReferencePair, check, parse_pairs, validate_pairs,
)
from src.tasks.registry import load_tasks               # noqa: E402

DEFINITION = "    retry_after_msec: int = 500"
USE = '    delay = cfg["retry_after_ms"] / 1000.0'
PAIR = ReferencePair(name="retry_after_key_name", definition=DEFINITION, use=USE)


def status_of(*segments: str) -> str:
    return check([PAIR], list(segments))["pairs"][0]["status"]


# --- 네 상태 -------------------------------------------------------------

def test_definition_and_use_both_survive_is_intact():
    assert status_of(DEFINITION, USE) == INTACT


def test_definition_dropped_is_dangling():
    """이 축이 잡으려는 것. 사용부만 남으면 가리키는 대상이 없는 지시가 된다."""
    assert status_of("something else entirely", USE) == DANGLING


def test_use_dropped_is_use_lost():
    assert status_of(DEFINITION, "something else entirely") == USE_LOST


def test_both_dropped_is_both_lost():
    assert status_of("something else entirely") == BOTH_LOST


# --- 표기가 달라져도 정보가 남았으면 살아 있다 -------------------------------

def test_whitespace_and_delimiter_change_still_intact():
    """구조 압축기는 객체 배열을 표로 바꾼다. 공백과 구분자가 통째로 달라진다."""
    table = f"I5001|info|src/queue/schema.py|19|{DEFINITION.strip()}"
    assert status_of(table, USE) == INTACT


def test_json_string_escape_removed_still_intact():
    """표로 꺼내면 `\\"` 가 `"` 로 풀린다. 실측에서 실제로 나온 경우다 —
    이걸 접지 않으면 code_review_002 의 사용부가 use_lost 로 찍힌다."""
    inside_json_string = '    delay = cfg[\\"retry_after_ms\\"] / 1000.0'
    assert status_of(DEFINITION, inside_json_string) == INTACT


def test_escaped_backslash_before_n_is_not_a_newline():
    """`\\\\n` 은 역슬래시와 글자 n 이지 줄바꿈이 아니다. 이스케이프를 차례로
    치환하면 여기서 틀린다."""
    pair = ReferencePair(name="p", definition="path\\\\name", use=USE)
    got = check([pair], ["path\\\\name", USE])["pairs"][0]["status"]
    assert got == INTACT


# --- 선언 검사 -----------------------------------------------------------

def test_pair_missing_required_field_is_rejected():
    with pytest.raises(ValueError):
        parse_pairs([{"name": "p", "definition": "x"}])          # use 없음


def test_pair_absent_from_original_is_reported():
    """압축 전 원문에 없는 쌍은 압축과 무관하게 늘 「사라졌다」로 찍힌다.
    그건 압축기가 아니라 fixture 를 재는 것이므로 로드 단계에서 막는다."""
    problems = validate_pairs([PAIR], ["원문에 정의부도 사용부도 없다"])
    assert len(problems) == 2
    assert "정의부" in problems[0] and "사용부" in problems[1]


def test_pair_present_in_original_passes_validation():
    assert validate_pairs([PAIR], [DEFINITION, USE]) == []


# --- 판정과 섞이지 않는다 --------------------------------------------------

def test_no_pairs_declared_is_none_not_zero():
    """0 으로 적으면 「끊김이 없었다」와 「애초에 재지 않았다」가 같은 모양이 된다."""
    assert check([], ["아무 텍스트"]) is None


def test_axis_does_not_touch_pass_fail():
    """참조가 끊겨도 판정기는 자기 답만 본다. 두 축은 서로를 읽지 않는다."""
    report = load_tasks(ROOT / "data/public", task_ids=["debugging_002_en"])
    task = report.tasks[0]
    answer = "Root cause: src/router/config.py:44\n" + \
             '        return self._profiles["default"]'

    intact = check(task.reference_pairs, task.original_tool_texts())
    # 사용부만 남기고 정의부를 지운 압축 결과를 흉내낸다
    broken = check(task.reference_pairs, [task.reference_pairs[0].use])
    assert intact[INTACT] == 1 and broken[DANGLING] == 1

    verdict = task.judge.judge(answer, task)
    assert verdict.passed is True      # 참조를 끊어도 이 값은 움직이지 않는다


# --- fixture 실측 ---------------------------------------------------------

def test_every_judged_fixture_declares_a_pair():
    """위치를 묻는 12개 fixture 는 전부 쌍을 하나 이상 선언한다. 빠뜨리면
    그 fixture 만 조용히 축 밖으로 나가고 합계가 말없이 줄어든다."""
    report = load_tasks(ROOT / "data/public")
    judged = [t for t in report.tasks if t.judge.name == "locations"]
    assert len(judged) == 12
    missing = [t.task_id for t in judged if not t.reference_pairs]
    assert missing == []


@pytest.mark.parametrize("compressor_name", ["passthrough", "structural"])
def test_declared_pairs_survive_current_compressors(compressor_name):
    """2026-08-29 실측: 두 압축기 모두 12쌍을 하나도 끊지 않는다.

    **이 값이 바뀌면 시험이 깨지도록 둔 것이다.** 압축 규칙을 세게 만들면 여기가
    먼저 붉어지고, 그때 통과율보다 이 축이 먼저 움직였다는 것이 기록에 남는다.
    """
    compressor = get_compressor(compressor_name)
    report = load_tasks(ROOT / "data/public")
    dangling = 0
    for task in report.tasks:
        if not task.reference_pairs:
            continue
        compressed = [
            compressor.compress(text, kind=src.kind).text
            for text, src in zip(task.original_tool_texts(), task.tool_outputs)
        ]
        dangling += check(task.reference_pairs, compressed)[DANGLING]
    assert dangling == 0
