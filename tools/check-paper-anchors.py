#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""문서 안 링크가 실제로 있는 제목을 가리키는지 본다 — docs/PAPER.md

절 번호를 바꾸면 제목의 앵커가 통째로 달라진다. `### 5.7 …` 의 앵커는 `#57-…` 이고
`### 1.7 …` 의 앵커는 `#17-…` 이라, 번호만 고치고 링크를 안 고치면 **문서는 멀쩡히
빌드되고 링크만 조용히 죽는다.** 사람이 다 눌러 보기 전에는 드러나지 않는다.
그래서 제목에서 앵커를 다시 만들어 링크와 맞대 본다.

앵커 만드는 규칙은 GitHub 방식이다. 소문자로 내리고, 낱말 문자·하이픈·공백이 아닌
글자를 지우고, 공백을 하이픈으로 바꾼다. 줄표(—)와 마침표는 낱말 문자가 아니라
지워지므로 `5.10` 은 `510` 이 되고 양쪽에 공백이 있는 줄표 자리에는 하이픈이 둘
남는다. 같은 앵커가 두 번 나오면 뒤엣것에 `-1`, `-2` 가 붙는다.

    python3 tools/check-paper-anchors.py [파일 …]     # 기본값 docs/PAPER.md

종료 코드: 0 = 깨진 링크 없음 / 1 = 깨진 링크 있음
"""

import re
import sys
import unicodedata

DEFAULT_FILES = ["docs/PAPER.md"]

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")

# 문서 안 링크만 본다. `](#...)` 형태이고 파일명이 앞에 붙지 않은 것이다.
LINK = re.compile(r"\]\(#([^)\s]+)\)")

# 제목에 남는 마크다운 표시. GitHub 은 제목을 HTML 로 만든 뒤 글자만 가져가므로
# 굵게·기울임·코드 표시는 앵커에 들어가지 않는다.
INLINE_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
CODE_SPAN = re.compile(r"`([^`]*)`")
EMPHASIS = re.compile(r"(\*\*|\*|~~)")


def heading_text(raw):
    """제목 줄에서 앵커의 재료가 되는 글자만 남긴다."""
    text = INLINE_LINK.sub(r"\1", raw)
    text = CODE_SPAN.sub(r"\1", text)
    return EMPHASIS.sub("", text)


def slug(text):
    out = []
    for ch in text:
        if ch in "-_" or ch.isspace():
            out.append("-" if ch.isspace() else ch)
        elif unicodedata.category(ch)[0] in ("L", "N", "M"):
            out.append(ch.lower())
    return "".join(out)


def anchors_of(lines):
    """제목에서 앵커를 만든다. 같은 앵커가 겹치면 GitHub 처럼 번호를 붙인다."""
    seen, out = {}, []
    fenced = False
    for number, line in enumerate(lines, 1):
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = HEADING.match(line)
        if not match:
            continue
        base = slug(heading_text(match.group(2)))
        count = seen.get(base, 0)
        seen[base] = count + 1
        out.append((base if count == 0 else f"{base}-{count}", number, line.strip()))
    return out


def check(path):
    lines = open(path, encoding="utf-8").read().splitlines()
    table = anchors_of(lines)
    known = {anchor for anchor, _, _ in table}

    broken = []
    fenced = False
    for number, line in enumerate(lines, 1):
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        for match in LINK.finditer(line):
            target = match.group(1)
            if target not in known:
                broken.append((number, target, line.strip()[:70]))

    total = sum(len(LINK.findall(line)) for line in lines)
    print(f"[anchors] {path} — 제목 {len(table)}개 · 문서 안 링크 {total}개")
    if broken:
        print(f"[anchors] {path} — 가리키는 제목이 없는 링크 {len(broken)}건")
        for number, target, context in broken:
            print(f"    {number:>5}줄  #{target}")
            print(f"           {context}")
        return False
    print(f"[anchors] {path} — 깨진 링크 없음")
    return True


def main():
    files = sys.argv[1:] or DEFAULT_FILES
    results = [check(path) for path in files]
    print()
    print(f"[anchors] 파일 {len(files)}개 · 걸린 파일 {results.count(False)}개")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
