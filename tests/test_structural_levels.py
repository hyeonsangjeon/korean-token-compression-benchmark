"""압축 강도 축(level 1~6) 자체 시험.

**이 시험이 무엇을 지키는지.** level 은 압축률 구간 스윕의 가로축이다. 축이 축이려면
두 가지가 서야 한다 — **강도가 올라가면 결과가 작아지고**(단조), **잘라 낸 자리에
표시가 남는다**(없는 사실을 만들지 않음). 둘 중 하나라도 무너지면 구간별 수치를
나란히 놓을 수 없으므로 여기서 확인한다.

손실 단계(4~6)는 되읽을 수 없어서 왕복 시험을 쓸 수 없다. 대신 세 가지를 본다.

- 남은 값이 원문 값의 **접두사**인가 (없던 글자를 만들지 않았나)
- `..+N` 의 N 과 `shown=k` 의 k 가 **실제로 뺀 양과 맞는가**
- 줄이지 못하는 규칙을 **걸지 않는가** (짧은 값 절단, 짧은 로그의 상대 시각)

실행: python3 -m pytest tests/test_structural_levels.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.compressors import get_compressor                # noqa: E402
from src.compressors import structural as _structural      # noqa: E402,F401
from src.compressors.structural import (                   # noqa: E402
    MAX_LEVEL, SAMPLE_HEAD, SAMPLE_TAIL, TRUNCATE_CHARS, TRUNC_MARK,
    StructuralCompressor, parse_blocks, sample_rows, truncate_text,
)

LEVELS = list(range(1, MAX_LEVEL + 1))
LOSSY = [n for n in LEVELS if n >= 4]
TRUNCATING = [4, 5]   # level 6 은 값을 통째로 버려서 절단 표시가 나올 자리가 없다

# 표로 접히는 객체 배열 + 자를 만큼 긴 문자열 값 + 표본화가 걸릴 만큼 많은 행.
ROWS = [
    {"id": i, "severity": "ERROR", "message": f"handler {i} failed " + "x" * 80}
    for i in range(12)
]
JSON_DOC = json.dumps({"findings": ROWS, "note": "y" * 200}, ensure_ascii=False, indent=2)

LOG_DOC = "\n".join(
    [f"[2026-08-30T04:00:{i:02d}Z] ERROR worker: task {i} timed out " + "z" * 80
     for i in range(12)]
)

SHORT_LOG = "\n".join([
    "[2026-08-30T04:00:11Z] INFO  boot: profile is not set",
    "[2026-08-30T04:00:11Z] INFO  config: resolved profile=default",
    "[2026-08-30T04:00:12Z] ERROR dispatch: KeyError in route()",
])


def compress(text: str, kind: str, level: int) -> object:
    return StructuralCompressor(level=level).compress(text, kind=kind)


def blen(text: str) -> int:
    return len(text.encode("utf-8"))


# ------------------------------------------------------------------- 축이 축인가

@pytest.mark.parametrize("kind,doc", [("json", JSON_DOC), ("log", LOG_DOC)])
def test_bytes_are_monotone_across_levels(kind: str, doc: str) -> None:
    """강도를 올렸는데 커지면 그건 강도 축이 아니다."""
    sizes = [blen(compress(doc, kind, n).text) for n in LEVELS]
    for prev, cur, n in zip(sizes, sizes[1:], LEVELS[1:]):
        assert cur <= prev, f"level {n} 이 level {n - 1} 보다 크다 ({prev}B → {cur}B)"
    assert sizes[-1] < sizes[0], "가장 센 단계가 가장 약한 단계보다 작지 않다"


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("kind,doc", [("json", JSON_DOC), ("log", LOG_DOC)])
def test_deterministic(kind: str, doc: str, level: int) -> None:
    assert compress(doc, kind, level).text == compress(doc, kind, level).text


@pytest.mark.parametrize("level", LEVELS)
def test_untouched_kinds_pass_through(level: int) -> None:
    """코드·텍스트는 어느 강도에서도 안 건드린다 — 줄 번호가 정답이기 때문이다."""
    code = "def f():\n    return 1\n"
    for kind in ("code", "text", "html"):
        result = compress(code, kind, level)
        assert result.text == code
        assert result.detail["noop"] is True


@pytest.mark.parametrize("level", LEVELS)
def test_registry_name_matches_level(level: int) -> None:
    name = "structural" if level == 2 else f"structural_l{level}"
    assert get_compressor(name).level == level
    assert get_compressor(f"structural_l{level}").name == f"structural_l{level}"


# ----------------------------------------------------- 잘라 낸 자리에 표시가 남는가

@pytest.mark.parametrize("level", TRUNCATING)
def test_truncated_cells_carry_the_omitted_count(level: int) -> None:
    """`..+N` 의 N 이 실제로 뺀 글자 수여야 한다."""
    text = compress(JSON_DOC, "json", level).text
    _, tables = parse_blocks(text)
    marked = [cell for rows in tables.values() for row in rows
              for cell in row.values() if TRUNC_MARK in cell]
    assert marked, "자를 만큼 긴 값을 넣었는데 절단 표시가 하나도 없다"
    for cell in marked:
        base, _, count = cell.rpartition(TRUNC_MARK)
        assert len(base) == TRUNCATE_CHARS
        original = next(r["message"] for r in ROWS if r["message"].startswith(base))
        assert int(count) == len(original) - len(base)


@pytest.mark.parametrize("level", TRUNCATING)
def test_truncated_value_is_a_prefix_of_the_original(level: int) -> None:
    """없던 글자를 만들지 않았는가."""
    text = compress(JSON_DOC, "json", level).text
    _, tables = parse_blocks(text)
    cells = [row["message"] for rows in tables.values() for row in rows]
    assert cells, "볼 칸이 없다"
    for cell in cells:
        base = cell.split(TRUNC_MARK)[0]
        assert any(r["message"].startswith(base) for r in ROWS)


def test_sampled_rows_declare_the_original_count() -> None:
    """행을 빼면 `n=` 은 원래 수, `shown=` 은 남은 수다."""
    text = compress(JSON_DOC, "json", 5).text
    assert f"n={len(ROWS)}" in text
    assert f"shown={SAMPLE_HEAD + SAMPLE_TAIL}" in text
    _, tables = parse_blocks(text)
    kept = next(iter(tables.values()))
    assert len(kept) == SAMPLE_HEAD + SAMPLE_TAIL


def test_sampled_log_declares_the_original_count() -> None:
    result = compress(LOG_DOC, "log", 5)
    body = [l for l in result.text.splitlines() if not l.startswith("#log")]
    assert result.detail["lines_omitted"] == 12 - len(body)
    assert f"n=12 shown={len(body)}" in result.text


def test_level6_keeps_the_shape_not_the_values() -> None:
    """가장 센 단계는 열 이름과 개수만 남긴다 — 값이 없어졌다는 것이 보여야 한다."""
    text = compress(JSON_DOC, "json", 6).text
    assert "shown=0" in text and f"n={len(ROWS)}" in text
    assert "handler 0 failed" not in text

    log = compress(LOG_DOC, "log", 6)
    assert log.detail["summary_only"] is True
    assert len(log.text.splitlines()) == 1
    assert "ERROR:12" in log.text
    assert "timed out" not in log.text


# --------------------------------------------- 줄이지 못하는 규칙은 걸지 않는가

def test_short_value_is_not_padded_by_the_truncation_mark() -> None:
    assert truncate_text("abc", 2) == "abc"
    assert truncate_text("a" * 100, 10).startswith("a" * 10 + TRUNC_MARK)


def test_few_rows_are_not_sampled() -> None:
    rows = [1, 2, 3, 4]
    assert sample_rows(rows) == rows


def test_relative_time_is_skipped_when_it_does_not_help() -> None:
    """머리말에 붙는 `t0=` 가 줄에서 아낀 것보다 크면 걸지 않는다."""
    l2 = compress(SHORT_LOG, "log", 2)
    l3 = compress(SHORT_LOG, "log", 3)
    assert blen(l3.text) <= blen(l2.text)
    assert l3.detail.get("relative_time_skipped")
    assert "times=+sec" not in l3.text

    long_l3 = compress(LOG_DOC, "log", 3)
    assert "times=+sec" in long_l3.text, "줄이 많으면 상대 시각이 이득이어야 한다"


# ----------------------------------------------------- 무손실 단계는 여전히 무손실

@pytest.mark.parametrize("level", [1, 2, 3])
def test_lossless_levels_keep_every_value(level: int) -> None:
    text = compress(JSON_DOC, "json", level).text
    _, tables = parse_blocks(text)
    if tables:
        kept = next(iter(tables.values()))
        assert len(kept) == len(ROWS)
        assert kept[0]["message"] == ROWS[0]["message"]
    assert TRUNC_MARK not in text


@pytest.mark.parametrize("level", [1, 2, 3])
def test_lossless_levels_keep_every_log_line(level: int) -> None:
    result = compress(LOG_DOC, "log", level)
    body = [l for l in result.text.splitlines() if not l.startswith("#log")]
    assert len(body) == 12
    assert "lines_omitted" not in result.detail
