"""참조 쌍(정의–사용) 축 — 압축이 참조 대상을 끊었는지 본다.

**이것은 판정기가 아니다.** 통과/실패에 손대지 않고 별도 축으로만 기록한다.
그렇게 두는 이유가 이 축의 존재 이유다.

## 무엇을 재는가

도구 출력에는 **혼자서는 뜻이 서지 않는 문장**이 있다. 어떤 줄이 `cfg["retry_after_ms"]`
를 읽는다는 사실은, 스키마가 그 키를 `retry_after_msec` 로 선언했다는 사실과 **함께
있을 때만** 결함이 된다. 앞의 줄이 사용부고 뒤의 줄이 정의부다.

독립 스코어링 방식 압축기는 이 둘을 따로 채점한다. 답이 든 문장(사용부)은 점수가 높아
남고, 그 문장이 가리키는 대상을 정의하는 문장(정의부)은 그 자체로는 심심해서 지워진다.
남은 것은 **가리키는 대상이 사라진 지시**다 (조사 문서 §6, arXiv:2608.04569 —
압축률 0.30 에서 bridge 예제의 34~54%가 끊긴다).

여기서 세는 것은 그 상태다. 압축된 도구 출력 안에서

- **정의부와 사용부가 둘 다 살아 있으면** ``intact``
- **사용부는 남고 정의부가 사라졌으면** ``dangling`` — 이 축이 잡으려는 것
- 정의부는 남고 사용부가 사라졌으면 ``use_lost``
- 둘 다 사라졌으면 ``both_lost``

## 왜 통과/실패와 섞지 않는가

**끊긴 참조가 항상 오답으로 이어지지는 않는다.** 모델이 사전 지식이나 문맥으로 메워
맞히는 일이 있다. 그래서 이 축을 통과율에 섞으면 두 가지가 한꺼번에 망가진다 —
통과율은 압축 손상이 아닌 것까지 실패로 세게 되고, 끊김 신호는 「그래도 맞혔다」에
가려 사라진다.

이 축은 **압축률을 더 올리면 터질 지점을 미리 보여주는 선행 지표**다. 지금 통과율이
멀쩡해도 끊김이 늘고 있으면 그 지점이 한계다. 그 신호를 살려 두려면 따로 세야 한다.

## 비교 방식

문자열이 그대로 남았는지가 아니라 **접어서** 비교한다 (`locations` 와 같은 규칙 —
공백 제거, 굽은 따옴표와 백틱 정규화). 구조 압축기는 같은 키를 가진 객체 배열을 표로
바꾸므로 공백과 구분자가 통째로 달라지지만 정보는 남아 있다. 글자 그대로 비교하면
**정보가 살아 있는데 끊겼다고 세게 된다.**

거기에 하나를 더 접는다 — **JSON 문자열 이스케이프.** 표로 바꾸는 압축은 값을 JSON
문자열 *밖으로* 꺼내고, 그러면 원문의 ``\\"`` 가 ``"`` 로 풀린다. 실제로 봤다:
``code_review_002`` 의 사용부 ``delay = cfg["retry_after_ms"] / 1000.0`` 은 압축 뒤에도
표 칸에 그대로 남아 있는데, 이스케이프를 접기 전에는 ``use_lost`` 로 찍혔다.
정보 손실이 아니라 표기 변화였다.

**이 접기는 한쪽으로 치우친 선택이다.** 글자가 달라도 뜻이 같으면 살아 있다고 세므로,
틀릴 때는 「끊겼는데 안 끊겼다고 하는」 쪽으로 틀린다. 이 축이 재려는 것이 표기가 아니라
정보이기 때문에 그 방향을 택했다 — 없는 끊김을 만들어 내는 쪽이 더 나쁘다. ``\\uXXXX``
형식은 풀지 않는다. 지금 fixture 에 없고, 넣으면 접는 폭이 근거 없이 넓어진다.

## fixture 가 거짓말하지 못하게

선언한 정의부·사용부 문자열은 **압축 전 원문에 실제로 있어야 한다.** 없으면 그 쌍은
압축과 무관하게 항상 「사라졌다」로 찍히고, 그건 압축기가 아니라 fixture 를 재는 것이다.
로드 단계에서 거부한다 (``validate_pairs``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from .locations import _fold

INTACT = "intact"
DANGLING = "dangling"
USE_LOST = "use_lost"
BOTH_LOST = "both_lost"

# JSON 문자열 안에서만 쓰이는 이스케이프. 표로 접는 압축은 값을 문자열 밖으로 꺼내
# 이 표기를 지우므로, 접지 않으면 같은 정보가 다른 글자로 보인다 (모듈 머리글 참조).
_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "n": "\n", "t": "\t", "r": "\r"}


def _unescape(text: str) -> str:
    """``\\"`` → ``"``. 왼쪽에서 한 번만 훑는다.

    ``str.replace`` 를 차례로 부르면 ``\\\\n`` (이스케이프된 역슬래시 + 글자 n) 이
    줄바꿈으로 바뀐다. 한 번만 훑으면 역슬래시를 소비한 자리를 다시 보지 않는다.
    """
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        if text[i] == "\\" and i + 1 < n and text[i + 1] in _ESCAPES:
            out.append(_ESCAPES[text[i + 1]])
            i += 2
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def _normalize(text: str) -> str:
    """이스케이프를 먼저 풀고 접는다. 순서가 뒤바뀌면 안 된다 — ``_fold`` 가 공백을
    지운 뒤에는 ``\\n`` 을 풀어도 남은 줄바꿈을 치울 사람이 없다."""
    return _fold(_unescape(text))


@dataclass(frozen=True)
class ReferencePair:
    """정의부와 사용부 한 쌍.

    ``definition`` 과 ``use`` 는 fixture 원문에 있는 문자열 조각이다. 줄 번호가 아니라
    문자열인 이유는, 압축기가 줄을 지우거나 합치면 줄 번호가 밀려서 「몇 번째 줄이
    남았는가」로는 생존을 물을 수 없기 때문이다.
    """

    name: str
    definition: str
    use: str
    note: str = ""

    def status(self, normalized_haystack: str) -> str:
        d = _normalize(self.definition) in normalized_haystack
        u = _normalize(self.use) in normalized_haystack
        if d and u:
            return INTACT
        if u:
            return DANGLING
        if d:
            return USE_LOST
        return BOTH_LOST


def parse_pairs(raw: Iterable[dict[str, Any]] | None) -> tuple[ReferencePair, ...]:
    out = []
    for item in raw or ():
        missing = [k for k in ("name", "definition", "use") if not item.get(k)]
        if missing:
            raise ValueError(f"참조 쌍에 {', '.join(missing)} 이(가) 없다: {item!r}")
        out.append(ReferencePair(
            name=item["name"], definition=item["definition"],
            use=item["use"], note=item.get("note") or "",
        ))
    return tuple(out)


def validate_pairs(pairs: Iterable[ReferencePair], originals: Iterable[str]) -> list[str]:
    """선언한 쌍이 압축 전 원문에 실제로 있는지. 없는 사유 목록을 낸다."""
    hay = _normalize("\n".join(originals))
    problems = []
    for p in pairs:
        for role, text in (("정의부", p.definition), ("사용부", p.use)):
            if _normalize(text) not in hay:
                problems.append(
                    f"참조 쌍 {p.name!r} 의 {role}를 압축 전 원문에서 찾지 못했다: {text!r}"
                )
    return problems


def check(pairs: Iterable[ReferencePair], compressed_texts: Iterable[str]) -> dict[str, Any] | None:
    """압축된 도구 출력에서 각 쌍의 생존 상태를 센다.

    쌍을 선언하지 않은 fixture 는 ``None`` 을 낸다 — 0 으로 적으면 「끊김이 없었다」와
    「애초에 재지 않았다」가 같은 모양이 된다.
    """
    pairs = tuple(pairs)
    if not pairs:
        return None
    hay = _normalize("\n".join(compressed_texts))
    rows = [{"name": p.name, "status": p.status(hay), "note": p.note} for p in pairs]
    counts = {k: sum(1 for r in rows if r["status"] == k)
              for k in (INTACT, DANGLING, USE_LOST, BOTH_LOST)}
    return {
        "declared": len(pairs),
        **counts,
        # 끊김률. 압축률을 올릴 때 이 값이 먼저 움직이는지 보려는 것이다.
        "dangling_rate": round(counts[DANGLING] / len(pairs), 6),
        "pairs": rows,
    }
