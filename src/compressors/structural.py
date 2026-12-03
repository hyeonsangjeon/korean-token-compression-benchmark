"""규칙 기반 구조 압축기 — 옵션 B(도구 출력 압축)의 첫 구현.

    python -m src.compressors.structural data/public/code_review/code_review_002_ko.json
    python -m src.compressors.structural --check data/public

노리는 칸은 **질의 비의존(query-agnostic) + 중앙처리장치 전용**이다 (조사 문서 §2).
세 제약을 전부 지킨다.

- **중앙처리장치에서만 돈다.** 압축하려고 모델을 부르면 절감액을 그 호출이 먹는다.
- **결정론적이다.** 같은 입력이면 같은 출력. 재현되지 않는 결과는 결과가 아니다.
- **질의에 의존하지 않는다.** 접두사가 질문마다 바뀌지 않아 프롬프트 캐시와 양립한다.
  질의 인식 압축은 호출마다 접두사를 바꿔 캐시를 깬다.

## 무엇을 건드리고 무엇을 안 건드리는가

`json` 과 `log` 만 줄인다. **`code` 와 `text` 는 손대지 않는다.** 코드 조각은 판정기가
`파일:줄번호` 로 정답을 확인하는 대상이라, 줄을 하나라도 지우거나 합치면 그 뒤의 줄
번호가 전부 밀린다. 절감이 아니라 정답을 옮기는 짓이다. 스택 트레이스(`text`)도 같다.

## 압축률 조절점 (`level`)

**level 은 손잡이를 하나씩 더 조이는 축이다.** level N 은 level N-1 이 하는 일을 전부
하고 거기에 하나를 더한다. 그래서 압축률이 단조로 올라가고 `--check` 가 그것을 확인한다.

| level | json | log | 손실 |
|---|---|---|---|
| 1 | 공백 정규화 (다시 찍기) | 줄 끝 공백 제거, 정렬용 연속 공백 1칸 | 무손실 |
| 2 (기본) | + 같은 키를 가진 객체 배열을 표로 | + 날짜가 하나면 머리로 올리고 시각만, 연속 중복 줄 축약 | 무손실 |
| 3 | + 전 행이 같은 열을 머리로, 빈 값 제거 | + 시각을 첫 줄 기준 상대 초로 | 무손실 |
| 4 | + 긴 문자열 값 절단 | + 긴 줄 절단 | **손실** |
| 5 | + 행 표본화 (앞 3 · 뒤 2) | + 줄 표본화 (앞 3 · 뒤 2) | **손실** |
| 6 | + 값 전부 제거, 열 이름과 행 수만 | + 줄 수와 심각도 분포만 | **손실** |

**1~3 과 4~6 은 성질이 다르다.** 1~3 은 같은 사실을 짧게 적은 것이라 되읽으면 원본이
나온다. 4 부터는 정보가 실제로 사라지고 되읽을 수 없다. 그래서 `--check` 의 불변식도
갈라진다 — 아래 「안전 장치」 참조.

**잘라 낸 자리는 반드시 표시한다.** 값을 자르면 `..+N`(N 자 더 있었다), 행을 빼면
머리말에 `shown=k`(원래 n 행 중 k 행만 남았다)를 적는다. 표시가 없으면 모델은 그것이
전부인 줄 안다 — 없는 사실을 만드는 쪽이 지우는 것보다 나쁘다.

레지스트리에 `structural_l1` / `structural` / `structural_l3` … `structural_l6` 으로
등록돼 있어 레코드의 `compression.compressor` 만 봐도 어느 지점인지 안다.

**1차 실측(2026-08-27~29)은 level 2 한 지점만 잰다.** 나머지는 압축률 구간 스윕용이다.

## 키 이름은 줄이지 않는다

키 축약(`severity` → `sev` 따위)은 넣지 않았다. 키가 반복되는 곳은 객체 배열뿐인데
그건 표로 바꾸면 키가 배열당 한 번만 남는다 — 이름까지 줄여서 더 버는 것이 거의 없다.
반면 줄인 이름은 모델이 무슨 필드인지 모르게 만들고, 그 손실은 품질 쪽에만 나타난다.
버는 것이 작고 잃는 것이 측정 대상인 규칙은 넣지 않는 편이 낫다.

## 표 머리말이 ASCII 인 이유

표 머리말(`#table ...`)에 한국어를 쓰면 **한국어 쪽 프롬프트에만 없던 한국어 토큰이
붙어** 한국어/영어 대조가 오염된다. 그래서 머리말은 두 언어에서 글자 하나까지 같은
ASCII 로 쓴다.

## 안전 장치

- JSON 파싱에 실패하면 **원문 그대로 돌려준다.** 반쯤 부순 JSON 을 내보내지 않는다.
- 표로 바꾸는 조건은 **키 집합이 완전히 같은 객체 2개 이상**이다. 키가 하나라도 다르면
  표로 만들지 않는다 — 빠진 키를 빈 칸으로 채우면 "값이 비었다"와 "키가 없다"가 같은
  모양이 되고, 그건 압축이 아니라 사실 변경이다.
- 표 칸의 값은 `\\`, `|`, 줄바꿈을 이스케이프한다. 되돌리는 함수를 같이 두고 `--check`
  가 왕복을 확인한다.
- **손실 단계(level 4 이상)의 불변식은 왕복이 아니다.** 되읽을 수 없으므로 대신
  이것들을 본다.
  - **남은 값은 원문 값의 접두사다.** 없던 글자를 만들지 않았다는 뜻이다
  - **뺀 만큼이 표시와 맞는다.** `..+N` 의 N 이 실제로 자른 글자 수이고,
    `shown=k` 일 때 원래 행 수 `n` 이 그대로 적혀 있다
  - **바이트가 단조로 준다.** level N 의 출력이 level N-1 보다 크면 그 축은 "강도"가
    아니다. `--check` 가 fixture 마다 1→6 을 전부 돌려 확인한다
- **줄이지 못하는 규칙은 적용하지 않는다.** 절단 표시가 원래 값보다 길어지는 짧은
  값에는 절단을 걸지 않고, 상대 시각 표기도 머리말에 붙는 `t0=…` 가 줄에서 아낀
  것보다 크면 걸지 않는다(줄이 서너 줄뿐인 로그가 그렇다). 단조성이 여기서 나온다.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .base import CompressionResult, register

DEFAULT_LEVEL = 2
MAX_LEVEL = 6

# 압축 대상 구간. 나머지 kind 는 그대로 통과시킨다.
COMPRESSIBLE_KINDS = ("json", "log")

# 표 칸 구분자. 값 안에 나오면 이스케이프한다.
CELL = "|"

# level 4 — 이 글자 수를 넘는 문자열 값과 로그 줄을 자른다.
TRUNCATE_CHARS = 48
# 자른 자리 표시. **ASCII 다** — 표 머리말이 ASCII 인 것과 같은 이유로, 한국어 쪽에만
# 없던 토큰이 붙으면 언어 대조가 오염된다.
TRUNC_MARK = "..+"

# level 5 — 표본으로 남길 앞·뒤 행 수.
SAMPLE_HEAD = 3
SAMPLE_TAIL = 2
# 남길 것보다 적으면 뺄 것이 없다. 최소 두 행은 실제로 빠져야 표본화를 건다.
SAMPLE_MIN_ROWS = SAMPLE_HEAD + SAMPLE_TAIL + 2

# level 6 — 로그를 심각도 분포로만 요약할 때 세는 이름들.
_SEVERITIES = ("FATAL", "CRITICAL", "ERROR", "WARNING", "WARN", "INFO", "DEBUG", "TRACE")

_TIMESTAMP = re.compile(
    r"^\[(?P<date>\d{4}-\d{2}-\d{2})T(?P<time>\d{2}:\d{2}:\d{2}(?:\.\d+)?)Z?\]\s*"
)
_RUN_OF_SPACES = re.compile(r"(?<=\S) {2,}")


# ------------------------------------------------------------------ 표 칸 이스케이프

def cell_text(value: Any) -> str:
    """값을 표 칸에 적을 글자로. 이스케이프 전 형태다 — 절단은 이 단계에서 한다."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    return str(value)


def escape_cell(value: Any) -> str:
    return _escape(cell_text(value))


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(CELL, "\\" + CELL)
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )


def unescape_cell(text: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            out.append({"n": "\n", "r": "\r", "\\": "\\", CELL: CELL}.get(nxt, "\\" + nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def split_row(line: str) -> list[str]:
    """이스케이프를 존중해서 한 줄을 칸으로 가른다."""
    cells: list[str] = []
    buf: list[str] = []
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line):
            buf.append(line[i : i + 2])
            i += 2
            continue
        if ch == CELL:
            cells.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf))
    return [unescape_cell(c) for c in cells]


# ------------------------------------------------------------- 손실 단계 공통 (level 4+)

def truncate_text(text: str, limit: int = TRUNCATE_CHARS) -> str:
    """limit 글자를 넘으면 자르고 **몇 글자를 뗐는지 적는다.**

    표시까지 붙였는데 원래 값보다 길거나 같으면 자르지 않는다. 그러면 압축이 아니라
    팽창이고 level 축의 단조성이 거기서 깨진다.
    """
    if len(text) <= limit:
        return text
    out = text[:limit] + f"{TRUNC_MARK}{len(text) - limit}"
    return out if len(out) < len(text) else text


def sample_rows(rows: list[Any], head: int = SAMPLE_HEAD, tail: int = SAMPLE_TAIL) -> list[Any]:
    """앞 head · 뒤 tail 만 남긴다. 뺄 것이 적으면 그대로 둔다.

    **몇 행이었는지는 부르는 쪽이 머리말에 적는다** (`n=` 과 `shown=`). 여기서는
    행만 고른다 — 표시를 빼먹으면 모델은 남은 것이 전부인 줄 안다.
    """
    if len(rows) < SAMPLE_MIN_ROWS or head + tail >= len(rows):
        return list(rows)
    return [*rows[:head], *rows[len(rows) - tail:]]


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "num"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return f"list[{len(value)}]"
    if isinstance(value, dict):
        return f"obj[{len(value)}]"
    return "?"


def _truncate_strings(value: Any) -> Any:
    """level 4: 문자열 값만 자른다. 키 이름은 건드리지 않는다."""
    if isinstance(value, dict):
        return {k: _truncate_strings(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_truncate_strings(v) for v in value]
    if isinstance(value, str):
        return truncate_text(value)
    return value


def _sample_lists(value: Any) -> tuple[Any, int]:
    """level 5: 표로 못 바꾼 배열도 앞뒤만 남긴다. 뺀 건수는 표시 원소로 남긴다."""
    omitted = 0
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            out[k], dropped = _sample_lists(v)
            omitted += dropped
        return out, omitted
    if isinstance(value, list):
        kept = sample_rows(value)
        dropped = len(value) - len(kept)
        items = []
        for v in kept:
            item, sub = _sample_lists(v)
            items.append(item)
            omitted += sub
        if dropped:
            # 표시를 남기지 않으면 남은 것이 전부인 줄 안다.
            items.insert(SAMPLE_HEAD, f"{TRUNC_MARK}{dropped}rows")
            omitted += dropped
        return items, omitted
    return value, omitted



# ------------------------------------------------------------------------- JSON

def _table_columns(value: Any) -> list[str] | None:
    """표로 바꿀 수 있으면 열 이름을, 아니면 None.

    조건: 객체 2개 이상, **키 집합이 전부 동일**, 값은 전부 스칼라.
    키가 하나라도 다르면 만들지 않는다 — 빈 칸으로 메우면 사실이 바뀐다.
    """
    if not isinstance(value, list) or len(value) < 2:
        return None
    if not all(isinstance(item, dict) and item for item in value):
        return None
    first = list(value[0].keys())
    key_set = set(first)
    for item in value:
        if set(item.keys()) != key_set:
            return None
        if any(isinstance(v, (dict, list)) for v in item.values()):
            return None
    return first


def _render_table(name: str, columns: list[str], rows: list[dict[str, Any]],
                  level: int) -> tuple[list[str], dict[str, Any]]:
    """표 블록을 줄 목록으로. 머리말은 두 언어에서 동일한 ASCII 다.

    두 번째 반환값은 이 표에서 무엇을 뗐는지다 — `--check` 가 표시와 실제를 맞대 본다.
    """
    const: dict[str, Any] = {}
    if level >= 3:
        candidates = [c for c in columns if len({escape_cell(r[c]) for r in rows}) == 1]
        # 열이 전부 상수여도 최소 한 열은 남긴다 — 빈 행을 찍지 않기 위해서다.
        for col in candidates[: len(columns) - 1]:
            const[col] = rows[0][col]
        if const:
            columns = [c for c in columns if c not in const]

    if level >= 6:
        shown: list[dict[str, Any]] = []          # 값 전부 제거. 열 이름과 행 수만 남는다
    elif level >= 5:
        shown = sample_rows(rows)
    else:
        shown = list(rows)

    truncated = 0

    def render(value: Any) -> str:
        nonlocal truncated
        raw = cell_text(value)
        if level >= 4:
            cut = truncate_text(raw)
            if cut != raw:
                truncated += 1
            raw = cut
        return _escape(raw)

    body = [CELL.join(render(row[col]) for col in columns) for row in shown]

    head = f"#table {name} n={len(rows)}"
    if len(shown) != len(rows):
        head += f" shown={len(shown)}"
    if const:
        head += " const=" + ",".join(f"{k}={escape_cell(v)}" for k, v in const.items())
    head += " cols=" + CELL.join(columns)

    note = {
        "name": name,
        "rows": len(rows),
        "shown": len(shown),
        "cols": columns,
        "const": list(const),
        "truncated_cells": truncated,
    }
    return [head, *body], note


def _strip_empty(value: Any) -> Any:
    """level 3: 빈 값 제거. None·빈 문자열·빈 배열·빈 객체만 뺀다 (0 과 false 는 남긴다)."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            v = _strip_empty(v)
            if v is None or v == "" or v == [] or v == {}:
                continue
            out[k] = v
        return out
    if isinstance(value, list):
        return [_strip_empty(v) for v in value]
    return value


def _render_skeleton(value: Any, level: int, detail: dict[str, Any]) -> str:
    """표로 못 바꾼 부분. level 이 오르면 값 → 잘린 값 → 표본 → 타입만 으로 준다.

    level 2·3 에서는 그냥 다시 찍는 것이라 값이 그대로 보존된다.
    """
    if level >= 6:
        detail["rules"].append("뼈대를 키·타입만 남김")
        detail["skeleton_schema_only"] = True
        if isinstance(value, dict):
            return "#object " + CELL.join(
                f"{k}:{_type_name(v)}" for k, v in value.items()
            )
        return "#value " + _type_name(value)
    data: Any = value
    if level >= 4:
        data = _truncate_strings(data)
    if level >= 5:
        data, omitted = _sample_lists(data)
        if omitted:
            detail["rules"].append("배열 표본화")
            detail["skeleton_rows_omitted"] = omitted
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def compress_json(text: str, level: int) -> tuple[str, dict[str, Any]]:
    detail: dict[str, Any] = {"rules": []}
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        # 반쯤 부순 JSON 을 내보내느니 원문을 그대로 보낸다.
        return text, {"rules": [], "skipped": f"json 파싱 실패: {exc.msg} (line {exc.lineno})"}

    if level >= 3:
        data = _strip_empty(data)
        detail["rules"].append("빈 값 제거")

    if level < 2:
        detail["rules"].append("공백 정규화")
        return json.dumps(data, ensure_ascii=False, separators=(",", ":")), detail

    detail["rules"].append("공백 정규화")

    if isinstance(data, list):
        columns = _table_columns(data)
        if columns:
            lines, note = _render_table("root", columns, data, level)
            detail["rules"].append("객체 배열 → 표")
            detail["tables"] = [note]
            _note_table_rules(detail, [note], level)
            return "\n".join(lines), detail
        return _render_skeleton(data, level, detail), detail

    if not isinstance(data, dict):
        return _render_skeleton(data, level, detail), detail

    skeleton: dict[str, Any] = {}
    blocks: list[list[str]] = []
    tables: list[dict[str, Any]] = []
    for key, value in data.items():
        columns = _table_columns(value)
        if columns is None:
            skeleton[key] = value
            continue
        lines, note = _render_table(key, columns, value, level)
        blocks.append(lines)
        tables.append(note)

    if not blocks:
        return _render_skeleton(skeleton, level, detail), detail

    detail["rules"].append("객체 배열 → 표")
    detail["tables"] = tables
    _note_table_rules(detail, tables, level)
    parts = [_render_skeleton(skeleton, level, detail)] if skeleton else []
    parts += ["\n".join(b) for b in blocks]
    return "\n".join(parts), detail


def _note_table_rules(detail: dict[str, Any], tables: list[dict[str, Any]],
                      level: int) -> None:
    """표에 어떤 손실 규칙이 실제로 발화했는지 적는다. 안 걸렸으면 적지 않는다."""
    truncated = sum(t["truncated_cells"] for t in tables)
    omitted = sum(t["rows"] - t["shown"] for t in tables)
    if truncated:
        detail["rules"].append("긴 값 절단")
        detail["truncated_cells"] = truncated
    if omitted:
        detail["rules"].append("행 표본화" if level < 6 else "값 전부 제거, 열 이름과 행 수만")
        detail["rows_omitted"] = omitted


# -------------------------------------------------------------------------- 로그

def _blen(lines: list[str]) -> int:
    return len("\n".join(lines).encode("utf-8"))


def _seconds(clock: str) -> int | None:
    try:
        h, m, s = clock.split(":")
        return int(h) * 3600 + int(m) * 60 + int(float(s))
    except (ValueError, TypeError):
        return None


def _truncate_log_line(line: str) -> str:
    """줄을 자르되 축약 표시(`#xN`)는 지키지 않는다면 붙여 둔 뜻이 없으므로 살린다."""
    mark = _REPEAT.search(line)
    if not mark:
        return truncate_text(line)
    base = _base_line(line)
    cut = truncate_text(base)
    return cut + mark.group(0) if cut != base else line


def _summarize_log(lines: list[str], detail: dict[str, Any]) -> str:
    """level 6: 줄을 전부 버리고 줄 수와 심각도 분포만 남긴다."""
    counts: dict[str, int] = {}
    for line in lines:
        for sev in _SEVERITIES:
            if sev in line:
                counts[sev] = counts.get(sev, 0) + 1
                break
    head = f"#log n={len(lines)} shown=0"
    if counts:
        head += " levels=" + CELL.join(f"{k}:{v}" for k, v in sorted(counts.items()))
    detail["rules"].append("줄 수와 심각도 분포만")
    detail["summary_only"] = True
    detail["severity_counts"] = dict(sorted(counts.items()))
    detail["lines_out"] = 1
    detail["header_lines"] = 1
    return head


def compress_log(text: str, level: int) -> tuple[str, dict[str, Any]]:
    detail: dict[str, Any] = {"rules": []}
    raw_lines = text.splitlines()
    lines = [_RUN_OF_SPACES.sub(" ", line.rstrip()) for line in raw_lines]
    detail["rules"].append("줄 끝·정렬 공백 정규화")
    detail["lines_in"] = len(raw_lines)

    if level < 2:
        detail["lines_out"] = len(lines)
        detail["header_lines"] = 0
        return "\n".join(lines), detail

    if level >= 6:
        return _summarize_log(lines, detail), detail

    matches = [_TIMESTAMP.match(line) for line in lines]
    header: list[str] = []
    if lines and all(m is not None for m in matches):
        dates = {m.group("date") for m in matches if m}
        times = [m.group("time") for m in matches if m]
        bodies = [line[m.end():] for line, m in zip(lines, matches) if m]
        if len(dates) == 1:
            date = next(iter(dates))
            header = [f"#log date={date}"]
            lines = [f"[{t}] {body}" for t, body in zip(times, bodies)]
            rule = "공통 날짜를 머리로"
            if level >= 3:
                base = _seconds(times[0])
                offsets = [_seconds(t) for t in times]
                if base is not None and all(o is not None for o in offsets):
                    alt_header = [f"#log date={date} t0={times[0]} times=+sec"]
                    alt_lines = [
                        f"[+{o - base}] {body}" for o, body in zip(offsets, bodies)  # type: ignore[operator]
                    ]
                    # 줄 수가 적으면 머리말에 붙는 t0 이 줄에서 아낀 것보다 크다.
                    # 줄이지 못하는 규칙은 적용하지 않는다 — 축을 단조로 유지한다.
                    if _blen(alt_header + alt_lines) < _blen(header + lines):
                        header, lines = alt_header, alt_lines
                        rule = "시각을 첫 줄 기준 상대 초로"
                    else:
                        detail["relative_time_skipped"] = "줄이지 못해서"
            detail["rules"].append(rule)
            detail["date_hoisted"] = date

    collapsed: list[str] = []
    repeats = 0
    for line in lines:
        if collapsed and _base_line(collapsed[-1]) == _base_line(line):
            repeats += 1
            count = _repeat_count(collapsed[-1]) + 1
            collapsed[-1] = f"{_base_line(collapsed[-1])} #x{count}"
            continue
        collapsed.append(line)
    if repeats:
        detail["rules"].append("연속 중복 줄 축약")
        detail["collapsed_lines"] = repeats

    if level >= 4:
        cut = [_truncate_log_line(line) for line in collapsed]
        truncated = sum(1 for a, b in zip(collapsed, cut) if a != b)
        collapsed = cut
        if truncated:
            detail["rules"].append("긴 줄 절단")
            detail["truncated_lines"] = truncated

    omitted = 0
    if level >= 5:
        kept = sample_rows(collapsed)
        omitted = len(collapsed) - len(kept)
        if omitted:
            detail["rules"].append("줄 표본화")
            detail["lines_omitted"] = omitted
            collapsed = kept

    if omitted:
        # 표시가 없으면 남은 것이 전부인 줄 안다.
        tail = f" n={len(collapsed) + omitted} shown={len(collapsed)}"
        header = [header[0] + tail] if header else [f"#log{tail}"]

    out_lines = header + collapsed
    detail["lines_out"] = len(out_lines)
    detail["header_lines"] = len(header)
    return "\n".join(out_lines), detail


_REPEAT = re.compile(r" #x(\d+)$")


def _base_line(line: str) -> str:
    return _REPEAT.sub("", line)


def _repeat_count(line: str) -> int:
    m = _REPEAT.search(line)
    return int(m.group(1)) if m else 1


# --------------------------------------------------------------------- 압축기

@dataclass
class StructuralCompressor:
    """규칙 기반 구조 압축기. level 이 곧 압축률 조절점이다."""

    level: int = DEFAULT_LEVEL

    @property
    def name(self) -> str:
        return f"structural_l{self.level}"

    def compress(self, text: str, kind: str = "text") -> CompressionResult:
        before = len(text.encode("utf-8"))
        if kind not in COMPRESSIBLE_KINDS:
            return CompressionResult(
                text=text,
                detail={
                    "kind": kind,
                    "level": self.level,
                    "noop": True,
                    # 코드·스택 트레이스는 판정기가 파일:줄번호로 정답을 확인하는
                    # 대상이다. 줄을 건드리면 그 뒤 줄 번호가 전부 밀린다.
                    "skipped": "압축 대상 kind 아님",
                    "bytes_in": before,
                    "bytes_out": before,
                },
            )

        if kind == "json":
            out, detail = compress_json(text, self.level)
        else:
            out, detail = compress_log(text, self.level)

        after = len(out.encode("utf-8"))
        detail.update(
            {
                "kind": kind,
                "level": self.level,
                "bytes_in": before,
                "bytes_out": after,
                "byte_saving_rate": 0.0 if not before else 1.0 - after / before,
                "noop": out == text,
            }
        )
        return CompressionResult(text=out, detail=detail)


@register("structural_l1")
def _factory_l1() -> StructuralCompressor:
    return StructuralCompressor(level=1)


@register("structural")
def _factory() -> StructuralCompressor:
    return StructuralCompressor(level=DEFAULT_LEVEL)


@register("structural_l2")
def _factory_l2() -> StructuralCompressor:
    return StructuralCompressor(level=2)


@register("structural_l3")
def _factory_l3() -> StructuralCompressor:
    return StructuralCompressor(level=3)


# level 4 부터는 손실이다. 이름에 그것이 드러나지 않으므로 결과 문서에서
# 단계 정의(위 표)를 함께 인용해야 한다.

@register("structural_l4")
def _factory_l4() -> StructuralCompressor:
    return StructuralCompressor(level=4)


@register("structural_l5")
def _factory_l5() -> StructuralCompressor:
    return StructuralCompressor(level=5)


@register("structural_l6")
def _factory_l6() -> StructuralCompressor:
    return StructuralCompressor(level=6)


# ------------------------------------------------------------------------- CLI

def _iter_fixtures(root: Path):
    paths = sorted(root.rglob("*.json")) if root.is_dir() else [root]
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict) or "tool_outputs" not in data:
            continue
        yield path, data


_TABLE_HEAD = re.compile(r"^#table (?P<name>\S+) n=(?P<n>\d+)(?P<rest>.*)$")


def parse_blocks(text: str) -> tuple[dict[str, Any], dict[str, list[dict[str, str]]]]:
    """압축 결과를 뼈대 객체와 표들로 되읽는다. `--check` 가 원본과 맞대 본다."""
    skeleton: dict[str, Any] = {}
    tables: dict[str, list[dict[str, str]]] = {}
    lines = text.splitlines()
    i = 0
    if lines and lines[0].startswith("{"):
        skeleton = json.loads(lines[0])
        i = 1
    elif lines and (lines[0].startswith("#object") or lines[0].startswith("#value")):
        # level 6 — 값이 없는 뼈대. 되읽을 값이 없으므로 원문만 들고 있는다.
        skeleton = {"__schema__": lines[0]}
        i = 1
    while i < len(lines):
        head = _TABLE_HEAD.match(lines[i])
        if not head:
            raise ValueError(f"표 머리말이 아니다: {lines[i][:40]!r}")
        rest = head.group("rest")
        const: dict[str, str] = {}
        const_part = re.search(r" const=(.*?)(?= cols=)", rest)
        if const_part:
            for chunk in const_part.group(1).split(","):
                k, _, v = chunk.partition("=")
                const[k] = unescape_cell(v)
        cols_part = re.search(r" cols=(.*)$", rest)
        cols = split_row(cols_part.group(1)) if cols_part else []
        shown_part = re.search(r" shown=(\d+)", rest)
        count = int(shown_part.group(1)) if shown_part else int(head.group("n"))
        rows: list[dict[str, str]] = []
        for line in lines[i + 1 : i + 1 + count]:
            cells = split_row(line)
            row = dict(const)
            row.update(dict(zip(cols, cells)))
            rows.append(row)
        tables[head.group("name")] = rows
        i += 1 + count
    return skeleton, tables


def _expected_rows(rows: list[Any], level: int) -> list[Any]:
    """그 level 에서 남아 있어야 할 행. 압축기와 같은 규칙을 쓴다."""
    if level >= 6:
        return []
    if level >= 5:
        return sample_rows(rows)
    return list(rows)


_TRUNC_TAIL = re.compile(re.escape(TRUNC_MARK) + r"(\d+)$")


def _source_tables(original: Any, result: CompressionResult) -> tuple[dict[str, Any], dict[str, Any]]:
    if isinstance(original, list):
        return {"root": original}, {}
    names = {t["name"] for t in result.detail.get("tables", [])}
    return ({n: original[n] for n in names},
            {k: v for k, v in original.items() if k not in names})


def _check_json_lossy(label: str, content: str, result: CompressionResult,
                      level: int, failures: list[str]) -> None:
    """손실 단계의 불변식 — 왕복이 아니라 「없는 글자를 만들지 않았는가」를 본다."""
    try:
        original = json.loads(content)
    except json.JSONDecodeError:
        if result.text != content:
            failures.append(f"{label}: 파싱 실패한 JSON 을 바꿨다")
        return
    if level >= 3:
        original = _strip_empty(original)
    if "tables" not in result.detail:
        return                      # 표가 없으면 여기서 볼 것이 없다 (뼈대는 단조성으로 본다)

    try:
        _, tables = parse_blocks(result.text)
    except (ValueError, json.JSONDecodeError) as exc:
        failures.append(f"{label}: 되읽기 실패 ({exc})")
        return

    source, _ = _source_tables(original, result)
    for note in result.detail["tables"]:
        name = note["name"]
        rows = source.get(name, [])
        if note["rows"] != len(rows):
            failures.append(f"{label}: 표 {name} 의 n={note['rows']} 이 원본 {len(rows)} 행과 다르다")
            continue
        got = tables.get(name)
        if got is None:
            failures.append(f"{label}: 표 {name} 이 없다")
            continue
        want = _expected_rows(rows, level)
        if len(got) != len(want):
            failures.append(
                f"{label}: 표 {name} 에 {len(got)} 행이 남았는데 규칙상 {len(want)} 행이어야 한다")
            continue
        for idx, (row, item) in enumerate(zip(got, want)):
            for col, value in item.items():
                have = row.get(col)
                if have is None:
                    failures.append(f"{label}: {name}[{idx}] 에 {col} 열이 없다")
                    return
                full = cell_text(value)
                mark = _TRUNC_TAIL.search(have)
                if mark:
                    base = have[: mark.start()]
                    if not full.startswith(base):
                        failures.append(
                            f"{label}: {name}[{idx}].{col} 이 원문의 접두사가 아니다")
                        return
                    if len(full) - len(base) != int(mark.group(1)):
                        failures.append(
                            f"{label}: {name}[{idx}].{col} 의 절단 표시가 실제와 다르다 "
                            f"({mark.group(1)} ≠ {len(full) - len(base)})")
                        return
                elif full != have:
                    failures.append(
                        f"{label}: {name}[{idx}].{col} 이 자르지도 않았는데 원문과 다르다")
                    return


def _check_json(label: str, content: str, result: CompressionResult,
                level: int, failures: list[str]) -> None:
    try:
        original = json.loads(content)
    except json.JSONDecodeError:
        if result.text != content:
            failures.append(f"{label}: 파싱 실패한 JSON 을 바꿨다")
        return
    if level >= 3:
        # level 3 은 빈 값을 의도적으로 뺀다. 그 규칙을 적용한 뒤와 맞대 본다.
        original = _strip_empty(original)

    if "tables" not in result.detail:
        # 표로 바뀌지 않았으면 여전히 JSON 이어야 하고 값이 같아야 한다.
        try:
            again = json.loads(result.text)
        except json.JSONDecodeError as exc:
            failures.append(f"{label}: 결과가 JSON 이 아니다 ({exc.msg})")
            return
        if again != original:
            failures.append(f"{label}: 값이 바뀌었다")
        return

    try:
        skeleton, tables = parse_blocks(result.text)
    except (ValueError, json.JSONDecodeError) as exc:
        failures.append(f"{label}: 되읽기 실패 ({exc})")
        return

    if isinstance(original, list):
        source_tables = {"root": original}
        source_scalars: dict[str, Any] = {}
    else:
        source_tables = {t["name"]: original[t["name"]] for t in result.detail["tables"]}
        source_scalars = {k: v for k, v in original.items() if k not in source_tables}

    if skeleton != source_scalars:
        missing = set(source_scalars) ^ set(skeleton)
        failures.append(f"{label}: 표 아닌 필드가 보존되지 않았다 ({missing or '값 불일치'})")
    for name, rows in source_tables.items():
        got = tables.get(name)
        if got is None:
            failures.append(f"{label}: 표 {name} 이 없다")
            continue
        if len(got) != len(rows):
            failures.append(f"{label}: 표 {name} 행 수 {len(got)} ≠ 원본 {len(rows)}")
            continue
        for idx, (row, item) in enumerate(zip(got, rows)):
            for col, value in item.items():
                want = unescape_cell(escape_cell(value))
                if row.get(col) != want:
                    failures.append(
                        f"{label}: {name}[{idx}].{col} 이 왕복되지 않는다 "
                        f"({row.get(col)!r} ≠ {want!r})"
                    )
                    return


def _check_log(label: str, result: CompressionResult, failures: list[str]) -> None:
    """줄이 설명되지 않게 사라지지 않았는지. 뺀 줄은 표시와 수가 맞아야 한다."""
    detail = result.detail
    if detail.get("summary_only"):
        if len(result.text.splitlines()) != 1 or not result.text.startswith("#log n="):
            failures.append(f"{label}: 요약만 남겼는데 머리말 한 줄이 아니다")
        counted = sum(detail.get("severity_counts", {}).values())
        if counted > detail.get("lines_in", 0):
            failures.append(f"{label}: 심각도 합계가 원본 줄 수보다 크다")
        return

    lines_in = detail.get("lines_in", 0)
    lines_out = detail.get("lines_out", 0)
    collapsed = detail.get("collapsed_lines", 0)
    omitted = detail.get("lines_omitted", 0)
    header = detail.get("header_lines", 0)
    if lines_out - header != lines_in - collapsed - omitted:
        failures.append(
            f"{label}: 로그 줄이 설명되지 않게 사라졌다 "
            f"({lines_in} → {lines_out}, 축약 {collapsed}, 표본 제외 {omitted}, 머리말 {header})"
        )
    date = detail.get("date_hoisted")
    if date and f"#log date={date}" not in result.text:
        failures.append(f"{label}: 날짜를 뗐는데 머리말이 없다")
    if omitted:
        want = f"n={lines_out - header + omitted} shown={lines_out - header}"
        if want not in result.text:
            failures.append(f"{label}: 줄을 뺐는데 표시가 없거나 수가 안 맞는다 ({want})")


def _check(root: Path, level: int) -> int:
    """되돌릴 수 있는지, 사실이 바뀌지 않는지, 축이 단조인지 확인한다."""
    failures: list[str] = []
    checked = 0
    compressor = StructuralCompressor(level=level)
    # 단조성 — 같은 구간을 level 1..MAX 로 돌려 바이트가 늘지 않는지 본다.
    ladders = [StructuralCompressor(level=n) for n in range(1, MAX_LEVEL + 1)]
    for path, data in _iter_fixtures(root):
        for tool in data.get("tool_outputs", []):
            kind, content = tool.get("kind", "text"), tool.get("content", "")
            label = f"{path.name}/{tool.get('label', '?')}"
            result = compressor.compress(content, kind=kind)
            checked += 1

            # 결정론 — 같은 입력을 두 번 넣으면 같은 출력이어야 한다.
            if compressor.compress(content, kind=kind).text != result.text:
                failures.append(f"{label}: 같은 입력에 다른 출력")

            if kind not in COMPRESSIBLE_KINDS:
                if result.text != content:
                    failures.append(f"{label}: 압축 대상 아닌 kind 를 바꿨다")
                continue

            sizes = [len(c.compress(content, kind=kind).text.encode("utf-8")) for c in ladders]
            for n in range(1, len(sizes)):
                if sizes[n] > sizes[n - 1]:
                    failures.append(
                        f"{label}: level {n + 1} 이 level {n} 보다 크다 "
                        f"({sizes[n - 1]}B → {sizes[n]}B) — 축이 단조가 아니다")
                    break

            if kind == "json":
                if level >= 4:
                    _check_json_lossy(label, content, result, level, failures)
                else:
                    _check_json(label, content, result, level, failures)
                continue

            _check_log(label, result, failures)

    probe = "a|b\\c\nd|"
    if unescape_cell(escape_cell(probe)) != probe:
        failures.append("이스케이프 왕복 실패")
    if split_row(escape_cell("x|y") + CELL + escape_cell("z")) != ["x|y", "z"]:
        failures.append("칸 가르기 실패")
    if truncate_text("abc", 2) != "abc":
        failures.append("짧은 값에 절단 표시를 붙여 늘렸다")

    kinds = "손실" if level >= 4 else "무손실"
    print(f"[structural] level={level} ({kinds}) 구간 {checked}개 확인, 실패 {len(failures)}건")
    for f in failures:
        print(f"  - {f}")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m src.compressors.structural",
        description="규칙 기반 구조 압축기 — 압축 전후를 눈으로 확인한다",
    )
    p.add_argument("path", help="fixture 파일 또는 디렉터리")
    p.add_argument("--level", type=int, default=DEFAULT_LEVEL,
                   choices=tuple(range(1, MAX_LEVEL + 1)),
                   help=f"압축 강도 1~{MAX_LEVEL} (4 부터 손실)")
    p.add_argument("--check", action="store_true", help="값이 보존되는지만 확인하고 끝낸다")
    p.add_argument("--show", action="store_true", help="압축 후 본문을 그대로 출력한다")
    args = p.parse_args(argv)

    root = Path(args.path)
    if not root.exists():
        print(f"[structural] 경로 없음: {root}", file=sys.stderr)
        return 2
    if args.check:
        return _check(root, args.level)

    compressor = StructuralCompressor(level=args.level)
    total_in = total_out = 0
    for path, data in _iter_fixtures(root):
        print(f"# {path}")
        for tool in data.get("tool_outputs", []):
            kind, content = tool.get("kind", "text"), tool.get("content", "")
            result = compressor.compress(content, kind=kind)
            b_in = result.detail.get("bytes_in", 0)
            b_out = result.detail.get("bytes_out", 0)
            total_in += b_in
            total_out += b_out
            rate = 0.0 if not b_in else (1 - b_out / b_in) * 100
            rules = ", ".join(result.detail.get("rules", [])) or result.detail.get("skipped", "-")
            print(f"  {tool.get('label','?'):16} {kind:5} {b_in:6,}B → {b_out:6,}B "
                  f"({rate:5.1f}%)  {rules}")
            if args.show and kind in COMPRESSIBLE_KINDS:
                print("  " + "-" * 60)
                for line in result.text.splitlines():
                    print("  | " + line)
                print("  " + "-" * 60)
    if total_in:
        print(f"\n합계 {total_in:,}B → {total_out:,}B "
              f"({(1 - total_out / total_in) * 100:.1f}% 절감, level={args.level})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
