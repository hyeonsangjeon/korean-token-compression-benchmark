"""fixture 언어 분포 측정.

    python -m src.tasks.language_mix data/public

왜 재는가: 적용 대상 워크로드의 실제 입력 분포가 "한국어 본문 + 영어 IT 용어
혼합"으로 확인됐다(2026-08-27). 한국어 fixture 의 본문이 순한국어이기만 하면 그
분포가 아니고, 분포가 다르면 A(무압축 기준선)가 내는 한국어 토큰 수치가 실제
입력을 대표하지 못한다.
분포를 눈대중으로 말하지 않기 위해 코드로 재고, 그 수치를 결과와 함께 남긴다.

두 구간을 나눠 잰다. **본문**(system + instruction)은 사람이 쓴 산문이고 압축 대상이
아니다. **도구 출력**은 옵션 B 의 유일한 압축 대상이며, 코드·JSON·로그라서 식별자가
영어인 것이 정상이다. 둘을 합쳐서 한 숫자로 말하면 본문이 도구 출력에 묻힌다.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# 한글 음절 + 자모. 한자·가나는 여기 포함하지 않는다 (이 fixture 셋에 없다).
_HANGUL = re.compile(r"[가-힣㄰-㆏]")
_LATIN = re.compile(r"[A-Za-z]")

# 어절 단위 판정용. 영어 IT 용어는 `snake_case`, `file.py:41`, `HTTP/1.1` 처럼
# 구분자를 물고 나타나므로 첫 글자가 라틴이면 하나의 라틴 어절로 센다.
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_./:+-]*|[가-힣]+")


@dataclass
class Mix:
    """한 구간의 문자·어절 분포."""

    hangul_chars: int = 0
    latin_chars: int = 0
    total_chars: int = 0
    hangul_words: int = 0
    latin_words: int = 0

    @property
    def words(self) -> int:
        return self.hangul_words + self.latin_words

    @property
    def latin_word_ratio(self) -> float | None:
        """어절 중 영어(라틴) 비율. 본문에서는 이게 'IT 용어 혼합' 정도다."""
        return None if self.words == 0 else self.latin_words / self.words

    @property
    def hangul_char_ratio(self) -> float | None:
        letters = self.hangul_chars + self.latin_chars
        return None if letters == 0 else self.hangul_chars / letters


def measure(text: str) -> Mix:
    words = _WORD.findall(text)
    return Mix(
        hangul_chars=len(_HANGUL.findall(text)),
        latin_chars=len(_LATIN.findall(text)),
        total_chars=len(text),
        hangul_words=sum(1 for w in words if not w[0].isascii()),
        latin_words=sum(1 for w in words if w[0].isascii()),
    )


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def scan(root: Path, lang: str) -> list[tuple[str, str, Mix, Mix]]:
    rows = []
    for path in sorted(root.glob(f"*/*_{lang}.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        prose = f"{data.get('system', '')}\n{data.get('instruction', '')}"
        tools = "\n".join(t["content"] for t in data.get("tool_outputs", []))
        rows.append((data["task_id"], data["family"], measure(prose), measure(tools)))
    return rows


def render(rows: list[tuple[str, str, Mix, Mix]], lang: str) -> str:
    lines = [
        f"# fixture 언어 분포 — lang={lang}",
        "",
        "본문 = system + instruction (압축 대상 아님) / 도구 출력 = 옵션 B 압축 대상.",
        "",
        "| task_id | family | 본문 어절 | 본문 영어 어절 | 도구 출력 한글 문자 | 도구 출력 영어 문자 |",
        "|:---|:---|---:|---:|---:|---:|",
    ]
    for task_id, family, prose, tools in rows:
        lines.append(
            f"| {task_id} | {family} | {prose.words} | "
            f"{prose.latin_words} ({_pct(prose.latin_word_ratio)}) | "
            f"{tools.hangul_chars} | {tools.latin_chars} "
            f"({_pct(tools.hangul_char_ratio)} 한글) |"
        )

    prose_words = sum(p.words for _, _, p, _ in rows)
    prose_latin = sum(p.latin_words for _, _, p, _ in rows)
    tool_hangul = sum(t.hangul_chars for _, _, _, t in rows)
    tool_latin = sum(t.latin_chars for _, _, _, t in rows)
    lines += [
        "",
        f"- 본문 어절 {prose_words}개 중 영어 어절 {prose_latin}개 "
        f"= **{_pct(prose_latin / prose_words if prose_words else None)}**",
        f"- 도구 출력 글자 중 한글 비율 "
        f"**{_pct(tool_hangul / (tool_hangul + tool_latin) if tool_hangul + tool_latin else None)}**",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m src.tasks.language_mix",
        description="fixture 의 한국어/영어 섞임 정도를 잰다",
    )
    p.add_argument("root", nargs="?", default="data/public")
    p.add_argument("--lang", default="ko")
    args = p.parse_args(argv)

    root = Path(args.root)
    if not root.is_dir():
        print(f"[language_mix] 디렉터리 없음: {root}", file=sys.stderr)
        return 2

    rows = scan(root, args.lang)
    if not rows:
        print(f"[language_mix] lang={args.lang} fixture 없음", file=sys.stderr)
        return 1
    print(render(rows, args.lang))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
