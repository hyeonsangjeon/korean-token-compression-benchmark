"""위치 판정 — 「어디가 문제인가」를 답한 것을 재는 판정기.

기존 판정기는 답의 머리 줄에 `파일:줄번호` 가 **문자 그대로** 있는지만 봤다. 그래서
결함을 맞게 짚고 줄 번호가 한 줄 어긋나면 실패로 찍혔다. 저비용 모델 대조에서 통과율
차이 4건 중 3건이 이것이었다 (`results/20260827-cheap-model-control-C.md` §4).
그 통과율은 모델의 결함 발견 능력이 아니라 **줄 세기 능력**을 잰 값이다.

여기서 고치는 것은 세 가지고, **완화는 그중 하나뿐이다.**

1. **표기 유연화.** `src/a.py:44` 만 받던 것을 `src/a.py line 44` · `a.py L44` ·
   `a.py#L44` · `` `a.py:44` `` · `a.py:44:9`(열 번호) · `a.py:41-44`(범위) ·
   파일 이름만(`config.py:44`) 까지 받는다. 같은 위치를 가리키는 다른 적는 법이다.
2. **줄 허용 오차.** 선언된 지점에서 ``line_tolerance`` 줄 안이면 그 지점을 가리킨
   것으로 본다. 이것만이 완화다.
3. **앵커 확인 — 완화를 되갚는 부분.** 줄 번호가 정확히 맞지 않은 경우에는, 응답이
   fixture 원문에서 **그 지점 근방의 코드를 실제로 인용/재진술했는지** 본다. 못 하면
   실패다. 즉 오차는 거저 주어지지 않고 근거로 산다. 근방은 허용 오차와 같은 폭이고,
   근거로 쓸 수 있는 줄은 짧지 않고(공백 제외 12자 이상) 그 fixture 안에서 유일한
   줄로 한정한다 — 짧은 줄은 다른 줄을 인용해도 맞아 버리기 때문이다.

여기에 완화가 정확도를 깎지 못하게 하는 규칙이 둘 더 붙는다.

4. **가장 가까운 선언 지점이 가져간다.** 답이 가리킨 줄은 정답 지점(``required``)과
   함정 지점(``excluded``) 중 **가장 가까운 쪽**에 귀속된다. 함정 쪽으로 흘러가면
   허용 오차 안이어도 함정을 짚은 것으로 센다. 오차 창이 서로 겹치는 fixture 는
   로드 단계에서 거부한다 (``validate``) — 그런 fixture 에서는 이 규칙이 성립하지 않고,
   조용히 통과하는 판정기는 판정기가 아니다.
5. **근거는 인정할 때만 요구한다.** 정답 지점을 오차로 인정받으려면 근방 코드를
   인용해야 하지만, 함정 지점을 짚은 것은 근거 없이도 짚은 것으로 센다. 대칭으로
   두면 허용 오차가 함정을 피하는 데 쓰인다.

**앵커 지도는 fixture 원문에서 만든다.** 압축된 입력이 아니라 원문이다. 판정은 모델이
무엇을 받았는지가 아니라 무엇이 정답인지를 기준으로 해야 하기 때문이다. 지도를 만들
수 있는 형식은 셋 — 디버깅 계열의 `경로:줄:코드` 목록, 코드 리뷰 계열의 통합 diff,
그리고 정적 분석 JSON 의 `file`/`line`/`snippet`.

이 판정기는 LLM 을 쓰지 않는다. 전부 결정론적이다.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

from .base import JudgeResult, Task

# 경로처럼 보이는 것. 확장자를 요구해 산문 속 낱말이 잡히는 것을 막는다.
_PATH = r"[A-Za-z0-9_][A-Za-z0-9_./\\-]*\.[A-Za-z][A-Za-z0-9]{0,4}"

# 위치 표기. 아래 순서대로 시도하고, 먼저 맞은 것을 쓴다.
_FORMS: tuple[tuple[str, str], ...] = (
    # a.py:41-44 / a.py:41~44  (범위)
    ("range", rf"(?P<path>{_PATH})\s*[:#]\s*[Ll]?(?P<a>\d+)\s*[-~–]\s*[Ll]?(?P<b>\d+)"),
    # a.py:44 / a.py:44:9 / a.py#L44 / a.py#44 / a.py:L44
    ("colon", rf"(?P<path>{_PATH})\s*[:#]\s*[Ll]?(?P<line>\d+)(?::\d+)?"),
    # a.py line 44 / a.py, line 44 / a.py 44행 / a.py 44번째 줄 / a.py L44
    ("worded", rf"(?P<path>{_PATH})\s*[,()\[\]]?\s*"
               rf"(?:line|lines|줄|라인|행|[Ll])\s*[:#]?\s*(?P<line>\d+)"),
    # a.py 44행 처럼 단위가 숫자 뒤에 오는 표기
    ("suffixed", rf"(?P<path>{_PATH})\s*[,()\[\]]?\s*(?P<line>\d+)\s*(?:행|번째\s*줄|번\s*줄|줄)"),
)

_COMPILED = tuple((name, re.compile(pat)) for name, pat in _FORMS)

# 코드 앵커 비교용 정규화: 공백을 없애고 문자를 접는다. 인용할 때 들여쓰기와
# 따옴표 종류가 바뀌는 일이 잦아서, 그 차이로 실패시키면 다시 표기를 재게 된다.
_FOLD = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'",
                       "`": "", " ": " "})   # 굽은 따옴표·백틱·줄바꿈 없는 공백



def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).translate(_FOLD)
    return re.sub(r"\s+", "", s).lower()


@dataclass(frozen=True)
class Site:
    """선언된 지점 하나. required 인지 excluded 인지를 함께 갖는다."""

    path: str
    line: int
    role: str          # required | excluded

    @property
    def key(self) -> str:
        return f"{self.path}:{self.line}"


@dataclass(frozen=True)
class Claim:
    """응답의 답 줄에서 읽어 낸 위치 하나."""

    raw: str
    path: str
    line: int
    form: str          # colon | worded | suffixed | range
    span: int = 0      # 범위로 적었을 때의 폭 (0 = 단일 줄)


def parse_site(text: str) -> Site | None:
    if ":" not in text:
        return None
    path, _, line = text.rpartition(":")
    if not line.isdigit():
        return None
    return Site(path=path.strip(), line=int(line), role="required")


def _norm_path(p: str) -> str:
    return p.replace("\\", "/").lstrip("./").lower()


def parse_claims(line_text: str, tolerance: int) -> tuple[list[Claim], list[str]]:
    """답 줄에서 위치를 모두 읽는다. (읽은 것, 버린 것)

    같은 자리를 두 표기가 겹쳐 잡지 않도록, 앞선 형식이 먹은 구간은 덮어 지운다.
    """
    claims: list[Claim] = []
    dropped: list[str] = []
    remaining = line_text
    for name, rx in _COMPILED:
        out = []
        pos = 0
        for m in rx.finditer(remaining):
            path = m.group("path")
            if name == "range":
                a, b = int(m.group("a")), int(m.group("b"))
                lo, hi = min(a, b), max(a, b)
                width = hi - lo + 1
                # 범위는 허용 오차만큼만 넓게 인정한다. 그보다 넓게 적으면 「어디든
                # 걸리는 답」이 되므로 위치를 지목한 것으로 치지 않는다.
                if width > 2 * tolerance + 1:
                    dropped.append(f"overbroad_range:{m.group(0)}")
                else:
                    mid = (lo + hi) // 2
                    claims.append(Claim(m.group(0), path, mid, "range", span=width))
            else:
                claims.append(Claim(m.group(0), path, int(m.group("line")), name))
            out.append(remaining[pos:m.start()])
            pos = m.end()
        out.append(remaining[pos:])
        remaining = " ".join(out)
    return claims, dropped


# --------------------------------------------------------------------------
# 앵커 지도 — fixture 원문에서 (경로, 줄) → 코드 한 줄
# --------------------------------------------------------------------------

_PREFIXED = re.compile(rf"^({_PATH}):(\d+):(.*)$")
_DIFF_NEW = re.compile(rf"^\+\+\+\s+(?:b/)?({_PATH})")
_HUNK = re.compile(r"^@@\s+-\d+(?:,\d+)?\s+\+(\d+)(?:,\d+)?\s+@@")

# 앵커로 인정할 최소 길이(공백 제거 후). 짧은 줄(`return resp`, `else:`)은 다른 줄의
# 일부로도 우연히 맞는다 — 근거로 쓰면 앵커 확인이 형식만 남는다.
_MIN_ANCHOR = 12


def _walk_json_findings(node, out):
    """JSON 도구 출력의 findings 류에서 file/line/snippet 을 줍는다.

    코드 리뷰 fixture 중에는 diff 없이 정적 분석 JSON 의 ``snippet`` 필드에만
    해당 줄의 코드가 있는 것이 있다. 그 경우 여기가 유일한 앵커 출처다.
    """
    if isinstance(node, dict):
        f, ln, sn = node.get("file"), node.get("line"), node.get("snippet")
        if isinstance(f, str) and isinstance(ln, int) and isinstance(sn, str):
            out.setdefault((_norm_path(f), ln), sn)
        for v in node.values():
            _walk_json_findings(v, out)
    elif isinstance(node, list):
        for v in node:
            _walk_json_findings(v, out)


def anchor_map(task: Task) -> dict[tuple[str, int], str]:
    """fixture 원문에서 (경로, 줄) → 그 줄의 코드.

    세 형식을 읽는다.
      - `경로:줄:코드` 목록 (디버깅 계열 source_excerpt)
      - 통합 diff (코드 리뷰 계열). `@@ -a,b +c,d @@` 의 새 파일 쪽 시작 줄에서
        세되, 삭제 줄(`-`)은 새 파일에 없으므로 세지 않는다
      - JSON findings 의 file / line / snippet

    **압축된 입력이 아니라 fixture 원문에서 만든다.** 판정 기준이 실행 옵션에 따라
    흔들리면 A 와 B 의 통과율을 나란히 놓을 수 없다.
    """
    out: dict[tuple[str, int], str] = {}
    for tool in task.tool_outputs:
        if tool.kind == "json":
            try:
                _walk_json_findings(json.loads(tool.content), out)
            except (json.JSONDecodeError, ValueError):
                pass
            continue
        path: str | None = None
        lineno: int | None = None
        for raw in tool.content.split("\n"):
            m = _PREFIXED.match(raw)
            if m:
                out.setdefault((_norm_path(m.group(1)), int(m.group(2))), m.group(3))
                continue
            m = _DIFF_NEW.match(raw)
            if m:
                path, lineno = _norm_path(m.group(1)), None
                continue
            m = _HUNK.match(raw)
            if m:
                lineno = int(m.group(1))
                continue
            if path is None or lineno is None:
                continue
            if raw.startswith("-"):
                continue                      # 삭제 줄은 새 파일에 없다
            if raw.startswith("+") or raw.startswith(" ") or raw == "":
                out.setdefault((path, lineno), raw[1:] if raw[:1] in "+ " else raw)
                lineno += 1
    return out


def distinctive_anchors(anchors: dict[tuple[str, int], str]) -> dict[tuple[str, int], str]:
    """근거로 쓸 수 있는 줄만 남긴다.

    두 조건이다. **길이** — 접은 뒤 ``_MIN_ANCHOR`` 자 이상. **유일성** — 이 fixture
    안의 다른 줄 안에 통째로 들어가 있지 않을 것. `return resp` 가 `return response`
    안에 들어가듯 짧은 줄은 다른 줄을 인용해도 맞아 버린다.
    """
    folded = {k: _fold(v) for k, v in anchors.items() if len(_fold(v)) >= _MIN_ANCHOR}
    out = {}
    for key, f in folded.items():
        if any(other != key and f in g for other, g in folded.items()):
            continue
        out[key] = anchors[key]
    return out


# --------------------------------------------------------------------------
# 판정기
# --------------------------------------------------------------------------

@dataclass
class Locations:
    """답 줄이 가리킨 위치를 선언된 지점에 맞춰 본다.

    통과 조건은 기존 판정기와 같다 — **정답 지점을 전부 짚고, 함정 지점을 짚지 않는다.**
    달라진 것은 「짚었다」의 정의뿐이다.
    """

    answer_line: str
    required: tuple[Site, ...]
    excluded: tuple[Site, ...] = ()
    line_tolerance: int = 2
    require_anchor_for_inexact: bool = True
    # 답 줄에 선언되지 않은 위치가 섞여 있어도 실패로 치지 않는다. 기존 판정기와 같은
    # 정책이다 — 여기서 바꾸면 유연화 효과와 새 실패가 한 표에서 섞인다. 세어서
    # detail 에 남기고, 정책을 바꿨을 때 무엇이 달라지는지는 재채점 기록에서 본다.
    max_extra: int | None = None
    name: str = "locations"
    version: int = 2
    _anchors: dict[str, dict[tuple[str, int], str]] = field(
        default_factory=dict, repr=False, compare=False
    )
    _usable: dict[str, dict[str, list[tuple[tuple[str, int], str]]]] = field(
        default_factory=dict, repr=False, compare=False
    )

    # -- 선언 지점 ---------------------------------------------------------
    @property
    def sites(self) -> tuple[Site, ...]:
        return tuple(self.required) + tuple(self.excluded)

    def validate(self, task: Task | None = None) -> list[str]:
        """이 fixture 에서 이 판정기가 성립하는지. 성립하지 않는 사유 목록을 낸다."""
        problems: list[str] = []
        if not self.answer_line.strip():
            problems.append("answer_line 이 비었다")
        if not self.required:
            problems.append("required 지점이 없다")
        by_path: dict[str, list[Site]] = {}
        for s in self.sites:
            by_path.setdefault(_norm_path(s.path), []).append(s)
        for path, group in by_path.items():
            group = sorted(group, key=lambda s: s.line)
            for a, b in zip(group, group[1:]):
                if b.line - a.line <= 2 * self.line_tolerance:
                    problems.append(
                        f"허용 오차 창이 겹친다: {a.key} 와 {b.key} 가 "
                        f"{b.line - a.line}줄 차이인데 오차는 ±{self.line_tolerance}"
                    )
        if task is not None and self.require_anchor_for_inexact:
            # 정답 지점마다 근거로 쓸 수 있는 줄이 하나는 있어야 한다. 없으면 허용
            # 오차가 **근거 없이** 주어지는 셈이라 그냥 완화가 된다.
            usable = self._usable_anchors(task)
            bare = [s.key for s in self.required if not usable.get(s.key)]
            if bare:
                problems.append(
                    "인용해 보일 코드 줄을 fixture 원문에서 찾지 못한 정답 지점: "
                    + ", ".join(bare)
                )
        return problems

    # -- 판정 -------------------------------------------------------------
    def _anchor_map(self, task: Task) -> dict[tuple[str, int], str]:
        cached = self._anchors.get(task.task_id)
        if cached is None:
            cached = anchor_map(task)
            self._anchors[task.task_id] = cached
        return cached

    def _usable_anchors(self, task: Task) -> dict[str, list[tuple[tuple[str, int], str]]]:
        """정답 지점 → 그 지점의 근거가 될 수 있는 (위치, 코드) 목록.

        지점의 허용 오차 창 안에 있으면서 **가장 가까운 선언 지점이 그 지점인** 줄만
        모은다. 함정 지점 쪽에 더 가까운 줄을 인용하고 정답을 인정받는 일이 없도록
        판정 본체와 같은 귀속 규칙을 쓴다.
        """
        cached = self._usable.get(task.task_id)
        if cached is not None:
            return cached
        pool = distinctive_anchors(self._anchor_map(task))
        out: dict[str, list[tuple[tuple[str, int], str]]] = {s.key: [] for s in self.sites}
        for (path, line), code in sorted(pool.items()):
            near = [s for s in self.sites if _norm_path(s.path) == path]
            if not near:
                continue
            best = min(near, key=lambda s: (abs(s.line - line), s.role != "excluded"))
            if abs(best.line - line) <= self.line_tolerance:
                out[best.key].append(((path, line), code))
        self._usable[task.task_id] = out
        return out

    def _known_paths(self) -> dict[str, str]:
        """파일 이름만 적은 답을 되살리기 위한 지도. 이름이 겹치면 넣지 않는다."""
        seen: dict[str, list[str]] = {}
        for s in self.sites:
            p = _norm_path(s.path)
            seen.setdefault(p.rsplit("/", 1)[-1], []).append(p)
        return {base: paths[0] for base, paths in seen.items() if len(set(paths)) == 1}

    def _resolve_path(self, claimed: str) -> str | None:
        c = _norm_path(claimed)
        declared = {_norm_path(s.path) for s in self.sites}
        if c in declared:
            return c
        # 앞이 잘린 경로(`orders/views.py`)와 파일 이름만(`views.py`) 을 되살린다.
        tail_hits = {d for d in declared if d.endswith("/" + c)}
        if len(tail_hits) == 1:
            return next(iter(tail_hits))
        base = self._known_paths().get(c.rsplit("/", 1)[-1])
        return base

    def _anchor_hit(self, response_text: str, site: Site, task: Task) -> tuple[bool, str | None]:
        """응답이 그 지점 근방의 코드를 실제로 인용했는가. (여부, 인용한 줄)"""
        folded_response = _fold(response_text)
        for key, code in self._usable_anchors(task).get(site.key, []):
            if _fold(code) in folded_response:
                return True, f"{key[0]}:{key[1]}"
        return False, None

    def judge(self, response_text: str, task: Task) -> JudgeResult:
        marker = re.compile(r"^\W{0,6}" + re.escape(self.answer_line), re.MULTILINE)
        m = marker.search(response_text)
        detail: dict[str, Any] = {
            "judge_version": self.version,
            "line_tolerance": self.line_tolerance,
            "require_anchor_for_inexact": self.require_anchor_for_inexact,
            "answer_line": self.answer_line,
            "required": [s.key for s in self.required],
            "excluded": [s.key for s in self.excluded],
        }
        if m is None:
            detail["failure"] = "answer_line_missing"
            return JudgeResult(passed=False, detail=detail)

        line_end = response_text.find("\n", m.end())
        answer = response_text[m.end(): line_end if line_end != -1 else len(response_text)]
        detail["answer_text"] = answer.strip()[:300]

        claims, dropped = parse_claims(answer, self.line_tolerance)
        matched: dict[str, dict[str, Any]] = {}
        extra: list[str] = []
        for c in claims:
            path = self._resolve_path(c.path)
            near = [s for s in self.sites if path and _norm_path(s.path) == path]
            if not near:
                extra.append(c.raw.strip())
                continue
            # 함정 지점과 거리가 같으면 함정 쪽으로 붙인다. 오차 창이 겹치는 fixture 는
            # validate 가 막으므로 실제로는 일어나지 않지만, 규칙을 한쪽으로 정해 둔다.
            best = min(near, key=lambda s: (abs(s.line - c.line), s.role != "excluded"))
            gap = abs(best.line - c.line)
            if gap > self.line_tolerance:
                extra.append(c.raw.strip())
                continue
            exact = gap == 0
            hit = {
                "claim": c.raw.strip(), "form": c.form, "site": best.key,
                "role": best.role, "line_gap": gap, "exact": exact,
            }
            # **근거는 인정할 때만 요구한다.** 정답 지점을 오차로 인정받으려면 그
            # 근방 코드를 인용해 보여야 하지만, 함정 지점을 짚은 것은 근거 없이도
            # 짚은 것으로 센다. 반대로 하면 허용 오차가 함정을 피하는 데 쓰인다.
            if not exact and best.role == "required":
                anchored, quoted = self._anchor_hit(response_text, best, task)
                hit["anchor_quoted"] = quoted
                if self.require_anchor_for_inexact and not anchored:
                    hit["rejected"] = "anchor_missing"
                    extra.append(c.raw.strip())
                    detail.setdefault("rejected", []).append(hit)
                    continue
            prev = matched.get(best.key)
            if prev is None or (not prev["exact"] and exact):
                matched[best.key] = hit

        named_required = [s.key for s in self.required if s.key in matched]
        named_excluded = [s.key for s in self.excluded if s.key in matched]
        missing = [s.key for s in self.required if s.key not in matched]

        detail.update({
            "claims": [c.raw.strip() for c in claims],
            "matched": list(matched.values()),
            "named_required": named_required,
            "named_excluded": named_excluded,
            "missing_required": missing,
            "extra_locations": extra,
            "extra_count": len(extra),
            "dropped": dropped,
            "inexact_count": sum(1 for h in matched.values() if not h["exact"]),
        })

        passed = not missing and not named_excluded
        if passed and self.max_extra is not None and len(extra) > self.max_extra:
            passed = False
            detail["failure"] = "too_many_extra_locations"
        elif not passed:
            detail["failure"] = (
                "named_excluded" if named_excluded else "missing_required"
            )
        return JudgeResult(passed=passed, detail=detail)


def _sites(values: Iterable[str] | None, role: str) -> tuple[Site, ...]:
    out = []
    for v in values or ():
        s = parse_site(v)
        if s is None:
            raise ValueError(f"위치 표기를 읽을 수 없다: {v!r}")
        out.append(Site(s.path, s.line, role))
    return tuple(out)


def build(spec: dict[str, Any]) -> Locations:
    return Locations(
        answer_line=spec["answer_line"],
        required=_sites(spec["required"], "required"),
        excluded=_sites(spec.get("excluded"), "excluded"),
        line_tolerance=int(spec.get("line_tolerance", 2)),
        require_anchor_for_inexact=bool(spec.get("require_anchor_for_inexact", True)),
        max_extra=None if spec.get("max_extra") is None else int(spec["max_extra"]),
    )
