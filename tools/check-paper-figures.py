#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""시각 자료 점검 — docs/assets/paper/*.svg

세 가지를 본다.

1. **숫자 출처 검사.** 그림의 글자에 들어간 숫자가 전부 docs/PAPER.md 에 있는지 본다.
   본문에 없는 숫자가 그림에 있으면 그것이 곧 「새로 만든 수치」다. 눈금(축 라벨)은
   주장이 아니라 자이므로 그림마다 AXIS_TICKS 에 적어 두고 제외한다 — **제외 목록을
   여기 적어 두는 이유는, 적지 않으면 무엇을 봐주고 넘어갔는지 남지 않기 때문이다.**
   본문에 넣은 그림 참조의 대체 텍스트는 근거에서 뺀다 — 그림을 보고 쓴 글이라
   그대로 두면 그림이 자기를 정당화한다.

2. **넘침 검사.** 이 기기에 한국어 글꼴이 없어 렌더로는 배치를 볼 수 없다. 글자 폭을
   한글 1.0em · 그 외 0.55em 으로 어림해 그림틀 밖으로 나가는 글자를 찾는다.

3. **겹침 검사.** 글자끼리, 그리고 글자와 범례 견본이 같은 자리를 쓰는지 본다.
   **첫 판에서 네 그림 모두 아래쪽이 겹쳤는데 2번을 통과했다** — 그림틀 안에서
   서로 겹치는 것은 넘침이 아니기 때문이다. 그래서 이 검사를 따로 뒀다.

세 검사 모두 폭 어림에 기대므로 통과가 「배치가 예쁘다」를 뜻하지는 않는다.
회전한 글자(세로축 제목)는 어림이 통하지 않아 겹침·넘침 검사에서 뺀다.

사용: python3 tools/check-paper-figures.py
종료 코드: 0 = 걸린 것 없음 / 1 = 걸린 것 있음
"""

import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

PAPER = "docs/PAPER.md"
FIG_DIR = "docs/assets/paper"
LIVE_MANIFEST = os.path.join(FIG_DIR, "recorded-live-summary.json")
HEADLINE_PARETO = "headline-pareto-ko-en.svg"
NS = "{http://www.w3.org/2000/svg}"

# headline-pareto-ko-en.svg 에 반드시 실려야 하는 이중 출처 표기
PARETO_REQUIRED_LABELS = (
    "LIVE API RECORDED",
    "tokenizer: unverified",
    "OFFLINE TOKENIZER MODEL",
    "o200k_base",
    "0 LIVE API CALLS",
)

# 축 눈금 — 주장이 아니라 자. 그림별로 적어 둔다.
AXIS_TICKS = {
    "figure-2-provisioned-throughput-ceiling.svg":
        {"0", "1", "2", "3", "4", "5", "6", "8", "10", "12", "14"},
    "figure-3-korean-word-share-vs-gap.svg":
        {"0", "3", "6", "9", "12", "15", "20", "40", "60", "80", "100"},
    "figure-4-cost-per-passed-task.svg":
        {"0.0000", "0.0010", "0.0020", "0.0030", "0.0040", "0.0050", "0.0060",
         "0.0070"},
}

NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")

# 마크다운 그림 참조 `![대체 텍스트](경로)` — 대체 텍스트는 **그림을 보고 쓴 글**이라
# 본문 근거가 될 수 없다. 그대로 두면 그림이 자기 대체 텍스트로 자기 숫자를
# 정당화하는 순환이 되어 1번 검사가 무력해진다. 그래서 숫자를 모으기 전에 지운다.
IMG = re.compile(r"!\[[^\]]*\]\([^)]*\)")

SWATCH_MAX_W = 40       # 이보다 넓은 사각형은 막대다 — 막대는 라벨을 품는 자리라 뺀다
SLACK = 2.0             # 이만큼 겹치는 것은 어림 오차로 보고 넘긴다


def norm(tok):
    return tok.replace(",", "")


def paper_numbers(text):
    """본문에 나오는 숫자를 정규화해 모은다. 쉼표 있는 표기도 같이 넣는다.

    그림 참조의 대체 텍스트는 먼저 지운다 (IMG 주석 참조).
    """
    out = set()
    for m in NUM.finditer(IMG.sub(" ", text)):
        raw = m.group(0)
        out.add(norm(raw))
        out.add(raw)
    return out


def est_width(s, size):
    w = 0.0
    for ch in s:
        o = ord(ch)
        if ch == " ":
            w += 0.30
        elif o > 0x1100:          # 한글·기호 등 전각 폭으로 본다
            w += 1.00
        else:
            w += 0.55
    return w * size


def drawn(root):
    """실제로 그려지는 요소만. <defs> 안은 무늬 정의라 자리를 차지하지 않는다."""
    for child in root:
        if child.tag == f"{NS}defs":
            continue
        yield from child.iter()      # iter() 는 자기 자신을 포함한다


def boxes(root):
    """글자와 견본의 자리. (이름, 왼쪽, 위, 오른쪽, 아래)"""
    els = list(drawn(root))
    out = []
    for el in (e for e in els if e.tag == f"{NS}text"):
        s = "".join(el.itertext())
        if not s.strip() or el.get("transform") is not None:
            continue
        size = float(el.get("font-size", "14"))
        anchor = el.get("text-anchor", "start")
        x, y = float(el.get("x", 0)), float(el.get("y", 0))
        w = est_width(s, size)
        left = x if anchor == "start" else (x - w if anchor == "end" else x - w / 2)
        # 기준선 기준 위 0.80em · 아래 0.22em 으로 글자 높이를 어림한다
        out.append((s[:40], left, y - 0.80 * size, left + w, y + 0.22 * size))
    for el in (e for e in els if e.tag == f"{NS}rect"):
        w, h = float(el.get("width", 0)), float(el.get("height", 0))
        if w > SWATCH_MAX_W:
            continue
        x, y = float(el.get("x", 0)), float(el.get("y", 0))
        out.append(("[견본]", x, y, x + w, y + h))
    return out


def _check_geometry(root):
    """XML viewBox 경계 넘침과 글자·견본 겹침을 검사한다."""
    vb = (root.get("viewBox") or "").split()
    if len(vb) != 4:
        return None, None, [("invalid viewBox", 0.0, 0.0)], []
    vw, vh = float(vb[2]), float(vb[3])
    if vw <= 0 or vh <= 0:
        return vw, vh, [("non-positive viewBox", vw, vh)], []

    overflow = []
    for el in root.iter(f"{NS}text"):
        s = "".join(el.itertext())
        if not s.strip():
            continue
        size = float(el.get("font-size", "14"))
        anchor = el.get("text-anchor", "start")
        x, y = float(el.get("x", 0)), float(el.get("y", 0))
        w = est_width(s, size)
        left = x if anchor == "start" else (x - w if anchor == "end" else x - w / 2)
        right = left + w
        rotated = el.get("transform") is not None
        if not rotated and (left < 4 or right > vw - 4 or y > vh - 2 or y < 8):
            overflow.append((s[:46], round(left, 1), round(right, 1)))

    bs = boxes(root)
    collide = []
    for i in range(len(bs)):
        n1, l1, t1, r1, b1 = bs[i]
        for j in range(i + 1, len(bs)):
            n2, l2, t2, r2, b2 = bs[j]
            dx = min(r1, r2) - max(l1, l2)
            dy = min(b1, b2) - max(t1, t2)
            if dx > SLACK and dy > SLACK:
                collide.append((n1, n2, round(dx, 1), round(dy, 1)))
    return vw, vh, overflow, collide


def check_headline_pareto(path):
    """headline-pareto-ko-en.svg 전용 검사.

    Panel A(실측 live API) 와 Panel B(오프라인 토크나이저 모델, 0 live API calls) 를
    함께 그리는 그림이므로 PAPER.md 단독 숫자 대조 대신 다음 네 가지를 본다:
      1. XML 문법·viewBox 유효성
      2. 넘침 검사 (viewBox 경계)
      3. 겹침 검사 (글자·견본 충돌)
      4. 이중 출처 표기(LIVE API RECORDED · OFFLINE TOKENIZER MODEL · 0 LIVE API CALLS 등) 및
         recorded-live-summary.json 핵심 실측값 일치 여부
    """
    name = os.path.basename(path)
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        print(f"[figures] {name} — XML 파싱 실패: {exc}")
        return False

    vw, vh, overflow, collide = _check_geometry(root)
    all_text = "\n".join("".join(el.itertext()) for el in root.iter(f"{NS}text"))

    missing_labels = [lbl for lbl in PARETO_REQUIRED_LABELS if lbl not in all_text]
    manifest_errors = []
    if not os.path.isfile(LIVE_MANIFEST):
        manifest_errors.append(f"매니페스트 없음: {LIVE_MANIFEST}")
    else:
        try:
            manifest = json.loads(open(LIVE_MANIFEST, encoding="utf-8").read())
            if manifest.get("measurement_mode") != "live_api_recorded" or manifest.get("measured_live_api") is not True:
                manifest_errors.append("recorded-live-summary.json 출처 필드가 live_api_recorded 가 아님")
            paired = (manifest.get("variance_6run") or {}).get("paired_B_vs_A_same_model") or {}
            for key in ("debugging_en", "debugging_ko", "test_generation_en", "test_generation_ko"):
                val = paired.get(key, {}).get("cost_per_passed_delta_pct")
                if val is None or f"{val:+.1f}%" not in all_text:
                    manifest_errors.append(f"Panel A 핵심 실측값 누락: {key} ({val})")
            cliff = (manifest.get("compression_sweep") or {}).get("l5_to_l6_cache_write_cliff") or {}
            for k in ("l5_input_cost_delta_pct", "l6_input_cost_delta_pct"):
                val = cliff.get(k)
                if val is None or f"{val:+.1f}%" not in all_text:
                    manifest_errors.append(f"Panel A L5→L6 절벽 실측값 누락: {k} ({val})")
        except Exception as exc:
            manifest_errors.append(f"매니페스트 읽기 실패: {exc}")

    ok = True
    if missing_labels:
        ok = False
        print(f"[figures] {name} — 필수 출처 라벨 누락 {len(missing_labels)}건")
        for lbl in missing_labels:
            print(f"    missing: {lbl}")
    if manifest_errors:
        ok = False
        print(f"[figures] {name} — live 매니페스트 대조 실패 {len(manifest_errors)}건")
        for err in manifest_errors:
            print(f"    {err}")
    if overflow:
        ok = False
        print(f"[figures] {name} — 그림틀을 벗어난 글자 {len(overflow)}건 "
              f"(폭 어림, viewBox {vw}x{vh})")
        for s, l, r in overflow:
            print(f"    left={l:>7} right={r:>7}   {s}")
    if collide:
        ok = False
        print(f"[figures] {name} — 서로 겹치는 자리 {len(collide)}건")
        for n1, n2, dx, dy in collide:
            print(f"    가로 {dx:>6} · 세로 {dy:>6}   {n1}  ×  {n2}")
    if ok:
        print(f"[figures] {name} — 걸린 것 없음 (XML·경계·겹침·이중 출처·매니페스트 일치 확인)")
    return ok


def check(path, allowed, ticks):
    name = os.path.basename(path)
    if name == HEADLINE_PARETO:
        return check_headline_pareto(path)

    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        print(f"[figures] {name} — XML 파싱 실패: {exc}")
        return False

    vw, vh, overflow, collide = _check_geometry(root)
    unknown = []

    for el in root.iter(f"{NS}text"):
        s = "".join(el.itertext())
        if not s.strip():
            continue
        for m in NUM.finditer(s):
            tok = norm(m.group(0))
            if tok in ticks or tok in allowed:
                continue
            unknown.append((tok, s[:46]))

    ok = True
    if unknown:
        ok = False
        print(f"[figures] {name} — 본문에서 찾지 못한 숫자 {len(unknown)}건")
        for tok, ctx in unknown:
            print(f"    {tok:>12}   in: {ctx}")
    if overflow:
        ok = False
        print(f"[figures] {name} — 그림틀을 벗어난 글자 {len(overflow)}건 "
              f"(폭 어림, viewBox {vw:g}x{vh:g})")
        for s, l, r in overflow:
            print(f"    left={l:>7} right={r:>7}   {s}")
    if collide:
        ok = False
        print(f"[figures] {name} — 서로 겹치는 자리 {len(collide)}건")
        for n1, n2, dx, dy in collide:
            print(f"    가로 {dx:>6} · 세로 {dy:>6}   {n1}  ×  {n2}")
    if ok:
        print(f"[figures] {name} — 걸린 것 없음")
    return ok


def main():
    if not os.path.exists(PAPER):
        print(f"[figures] 본문을 찾지 못했다: {PAPER}", file=sys.stderr)
        return 2
    allowed = paper_numbers(open(PAPER, encoding="utf-8").read())
    files = sorted(glob.glob(os.path.join(FIG_DIR, "*.svg")))
    if not files:
        print(f"[figures] 그림이 없다: {FIG_DIR}", file=sys.stderr)
        return 2
    expected_pareto = os.path.join(FIG_DIR, HEADLINE_PARETO)
    if expected_pareto not in files:
        print(f"[figures] 필수 파레토 그림을 찾지 못했다: {expected_pareto}", file=sys.stderr)
        return 1
    results = [check(f, allowed, AXIS_TICKS.get(os.path.basename(f), set()))
               for f in files]
    print()
    print(f"[figures] 그림 {len(files)}개 · 걸린 그림 {results.count(False)}개")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
