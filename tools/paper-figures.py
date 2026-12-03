#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""페이퍼(docs/PAPER.md) 시각 자료 생성기 — docs/assets/paper/*.svg

**이 스크립트는 새 수치를 만들지 않는다.** 아래 SOURCES 블록의 값은 전부
docs/PAPER.md 와 results/ 기록에서 그대로 옮긴 것이고, 각 항목에 출처 절을 달았다.
그림에 숫자를 넣고 싶으면 먼저 본문에 그 숫자가 있어야 한다.

유일한 예외는 그림 2 의 곡선인데, 이것도 새 값이 아니라 **본문 §7.3 이 글로 적어 둔
식을 그대로 그린 것**이다. 눈금을 붙인 점은 본문 표에 있는 w = 1·2·3·4·6 뿐이고,
표에 없는 w = 5 에는 값을 적지 않는다.

색: 라이트/다크 배경 어디에 놓여도 읽히도록 중간 밝기 한 벌만 쓴다. 배경을 칠하지
않으므로(투명) 문서 테마를 따라간다. prefers-color-scheme 미디어 질의는 쓰지 않았다 —
그림이 <img> 로 걸리면 그 질의가 문서 테마가 아니라 운영체제 설정을 따라가서,
밝은 문서 + 어두운 운영체제 조합에서 글씨가 사라진다.

대비(WCAG 상대 휘도 기준, 흰 배경 #ffffff / 어두운 배경 #0d1117 양쪽):
  #767676  4.58 : 4.13   본문 글씨 — 양쪽 모두 일반 글씨 기준(4.5) 언저리
  #4f8a8b  3.89 : 4.86   막대
  #9c6f3f  4.40 : 4.29   막대
  #6b7fa8  4.04 : 4.05   막대

색만으로 구분하지 않는다. 막대마다 이름·수치를 직접 달고, **빗금은 계산값, 채움은
실측값**으로 뜻을 준다(본문 §7.4 와 기계 가독판 규칙 R8). 그림 3 에서는 표식 모양
(네모·동그라미)이 두 측정 지점을 가른다.

세로 배치: 아래쪽 요소는 전부 Flow 를 거쳐 쌓고 **캔버스 높이는 마지막 줄에서
되받는다.** 첫 판에서 네 그림 모두 아래쪽이 겹쳤는데, 본문 요소는 그래프 바닥에서
아래로 잡고 캡션은 캔버스 높이에서 거꾸로 잡아 서로를 몰랐기 때문이다.

사용: python3 tools/paper-figures.py [출력 디렉터리]
"""

import os
import sys

OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else "docs/assets/paper"

# ---------------------------------------------------------------------------
# SOURCES — 본문에서 그대로 옮긴 값. 오른쪽 주석이 출처 절이다.
# ---------------------------------------------------------------------------
S = {
    # 그림 1 — 한 장 요약
    "bytes_cut_pct": 12.6,          # PAPER.md 한 장 요약 ① / §5.2
    "billed_input_cut_pct": 15.7,   # PAPER.md 한 장 요약 ② / §5.2
    "payg_ceiling_pct": 5.3,        # PAPER.md 한 장 요약 ③ / §7.2 (정밀값 5.29)
    "observed_cut_pct": 2.1,        # 한 장 요약 ④ — ko −1.7 / en −2.5 의 평균 (2026-09-05 정정, 본문의 「약 −2%」는 어림)
    # 그림 2 — §7.2 · §7.3
    "input_tokens": 26547,          # PAPER.md §7.3 (무압축 입력)
    "output_tokens": 8695,          # PAPER.md §7.3 (무압축 출력)
    "input_cut_rate_pct": 15.69,    # PAPER.md §7.2 (입력 토큰 절감률)
    "payg_ceiling_exact_pct": 5.29,  # PAPER.md §7.2 (총 청구액 절감 상한)
    "price_ratio": 6,               # PAPER.md §7.2 (출력이 입력보다 6배 비싸다)
    "w_table": [                    # PAPER.md §7.3 표 — 표에 있는 w 만 눈금을 붙인다
        (1, 75.3, 11.8),
        (2, 60.4, 9.5),
        (3, 50.4, 7.9),
        (4, 43.3, 6.8),
        (6, 33.7, 5.3),
    ],
    # 그림 3 — §5.1
    "mixed_share_lo": 37.0,         # PAPER.md §5.1 (실무형 혼합, 한글 어절 비중 37~40%)
    "mixed_share_hi": 40.0,
    "mixed_gap_pct": 2.6,
    "mixed_byte_ratio": 1.064,
    "mixed_token_ratio": 1.092,
    "prose_share": 94.9,            # PAPER.md §5.1 (한국어 산문)
    "prose_gap_pct": 13.1,
    "prose_byte_ratio": 1.113,
    "prose_token_ratio": 1.259,
    # 그림 4 — §5.4
    "cost": [                       # (언어, 옵션, 통과, 전체, 비용, 기준선 대비)
        ("한국어", "A 무압축", 9, 9, 0.006131, None),
        ("한국어", "B 압축", 9, 9, 0.006027, -1.7),
        ("한국어", "C 저비용 모델", 8, 9, 0.001760, -71.3),
        ("영어", "A 무압축", 9, 9, 0.005483, None),
        ("영어", "B 압축", 9, 9, 0.005347, -2.5),
        ("영어", "C 저비용 모델", 6, 9, 0.001804, -67.1),
    ],
    "miss_line_number_only": 3,     # PAPER.md §5.4 (줄 번호만 어긋난 실패)
    "miss_real": 1,                 # PAPER.md §5.4 (실제 오답)
}

FG = "#767676"          # 글씨·축 — 양쪽 배경에서 4:1 이상
C_BRONZE = "#9c6f3f"
C_TEAL = "#4f8a8b"
C_SLATE = "#6b7fa8"
C_GRAY = "#767676"

FONT = ("'Noto Sans KR','Apple SD Gothic Neo','Malgun Gothic',"
        "'NanumGothic','Nanum Gothic','Noto Sans CJK KR',sans-serif")
MONO = "'DejaVu Sans Mono','D2Coding','Consolas',monospace"


class Flow:
    """세로로 흘려 쌓는 자리.

    그림 아래쪽(축 아래 설명·범례·캡션)은 전부 여기를 거친다. 좌표를 두 곳에서
    잡으면 서로를 모른 채 같은 자리를 쓴다 — 첫 판이 그래서 넷 다 겹쳤다.
    캔버스 높이도 마지막에 여기서 받는다.
    """

    def __init__(self, y):
        self.y = y

    def at(self, gap):
        self.y += gap
        return self.y


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def txt(x, y, s, size=14, anchor="start", color=None, weight="normal",
        family=None, opacity=None):
    a = [f'x="{x:g}"', f'y="{y:g}"', f'font-size="{size:g}"',
         f'fill="{color or FG}"', f'font-family="{family or FONT}"']
    if anchor != "start":
        a.append(f'text-anchor="{anchor}"')
    if weight != "normal":
        a.append(f'font-weight="{weight}"')
    if opacity is not None:
        a.append(f'opacity="{opacity:g}"')
    return f'  <text {" ".join(a)}>{esc(s)}</text>'


def vtxt(x, y, s, size=13, opacity=0.9):
    """세로축 제목. 가로로 쓰면 긴 한국어 제목이 그림틀을 넘기므로 세워서 쓴다."""
    return (f'  <text x="{x:g}" y="{y:g}" font-size="{size:g}" fill="{FG}" '
            f'opacity="{opacity:g}" text-anchor="middle" font-family="{FONT}" '
            f'transform="rotate(-90 {x:g} {y:g})">{esc(s)}</text>')


def rect(x, y, w, h, fill, opacity=None, rx=0):
    a = [f'x="{x:g}"', f'y="{y:g}"', f'width="{max(w, 0):g}"',
         f'height="{max(h, 0):g}"', f'fill="{fill}"']
    if rx:
        a.append(f'rx="{rx:g}"')
    if opacity is not None:
        a.append(f'opacity="{opacity:g}"')
    return f'  <rect {" ".join(a)}/>'


def line(x1, y1, x2, y2, color=None, width=1, dash=None, opacity=None, cap=None):
    a = [f'x1="{x1:g}"', f'y1="{y1:g}"', f'x2="{x2:g}"', f'y2="{y2:g}"',
         f'stroke="{color or FG}"', f'stroke-width="{width:g}"']
    if dash:
        a.append(f'stroke-dasharray="{dash}"')
    if opacity is not None:
        a.append(f'opacity="{opacity:g}"')
    if cap:
        a.append(f'stroke-linecap="{cap}"')
    return f'  <line {" ".join(a)}/>'


def hatch_defs():
    """빗금 무늬 — 계산값 표시용. 색이 아니라 무늬가 뜻을 진다."""
    out = ['  <defs>']
    for name, color in (("bronze", C_BRONZE), ("teal", C_TEAL),
                        ("slate", C_SLATE), ("gray", C_GRAY)):
        out.append(
            f'    <pattern id="hatch-{name}" width="7" height="7" '
            f'patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<rect width="7" height="7" fill="{color}" opacity="0.22"/>'
            f'<line x1="0" y1="0" x2="0" y2="7" stroke="{color}" '
            f'stroke-width="3.2"/></pattern>')
    out.append('  </defs>')
    return out


def caption(flow, x, lines, lead=32, size=12, gap=17):
    """조건 캡션. 첫 줄만 앞 요소에서 lead 만큼 띄우고 나머지는 줄 간격으로 쌓는다."""
    out = []
    for i, s in enumerate(lines):
        out.append(txt(x, flow.at(lead if i == 0 else gap), s,
                       size=size, opacity=0.92))
    return out


def write(name, w, h, title, desc, body):
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" '
        f'width="{w:g}" height="{h:g}" role="img" '
        f'aria-labelledby="t d" font-family={chr(34)}{FONT}{chr(34)}>',
        f'  <title id="t">{esc(title)}</title>',
        f'  <desc id="d">{esc(desc)}</desc>',
    ] + hatch_defs() + body
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(parts) + "\n</svg>\n")
    return path


# ---------------------------------------------------------------------------
# 그림 1 — 같은 압축 한 번을, 네 가지 단위로 잰 값
# ---------------------------------------------------------------------------
def figure_1():
    W = 980
    rows = [
        ("①", S["bytes_cut_pct"], "압축기가 지운 바이트",
         "압축 도구들이 흔히 \"절감률\"로 보고하는 값", "실측", C_BRONZE, "bronze"),
        ("②", S["billed_input_cut_pct"], "실제로 줄어든 청구 입력 토큰",
         "①보다 크다 — 두 값은 같이 움직이지 않는다", "실측", C_TEAL, "teal"),
        ("③", S["payg_ceiling_pct"], "총 청구액이 줄어들 수 있는 최대치",
         "입력이 청구액의 3분의 1뿐이라서", "계산", C_SLATE, "slate"),
        ("④", S["observed_cut_pct"], "실제로 관측된 절감",
         "통과 1건당 비용 — 여기까지가 말할 수 있는 것", "실측", C_GRAY, "gray"),
    ]
    x0, bar_max = 210, 400          # 막대 시작 x, 최대 길이
    label_x = x0 + bar_max + 30     # 라벨은 막대 길이와 무관하게 같은 x 에서 시작
    top, row_h, bar_h = 148, 76, 34
    scale = bar_max / S["billed_input_cut_pct"]

    p = []
    p.append(txt(40, 46, "그림 1 — 같은 압축 한 번을, 네 가지 단위로 잰 값",
                 size=21, weight="bold"))
    p.append(txt(40, 74, "아래로 갈수록 청구서에 가까운 값입니다.", size=14,
                 opacity=0.9))

    # 방향 표시 — 아래로 갈수록 청구서에 가깝다
    ax = 52
    p.append(line(ax, top - 6, ax, top + row_h * 3 + 24, width=1.4, opacity=0.55))
    p.append(f'  <path d="M {ax - 5} {top + row_h * 3 + 20} L {ax} '
             f'{top + row_h * 3 + 30} L {ax + 5} {top + row_h * 3 + 20} Z" '
             f'fill="{FG}" opacity="0.55"/>')
    p.append(f'  <text x="{ax - 12}" y="{top + row_h * 1.5}" font-size="13" '
             f'fill="{FG}" opacity="0.9" text-anchor="middle" '
             f'font-family="{FONT}" '
             f'transform="rotate(-90 {ax - 12} {top + row_h * 1.5})">'
             f'청구서에 가까워짐</text>')

    for i, (mark, val, label, sub, kind, color, pat) in enumerate(rows):
        cy = top + i * row_h
        bw = val * scale
        fill = f"url(#hatch-{pat})" if kind == "계산" else color
        p.append(rect(x0, cy, bw, bar_h, fill, rx=2))
        p.append(txt(x0 - 16, cy + bar_h * 0.78, f"{val:.1f}%",
                     size=25, anchor="end", weight="bold"))
        p.append(txt(x0 - 108, cy + bar_h * 0.72, mark, size=20, anchor="middle",
                     opacity=0.75))
        p.append(txt(label_x, cy + 15, label, size=15, weight="bold"))
        p.append(txt(label_x, cy + 34, sub, size=12.5, opacity=0.88))

    flow = Flow(top + row_h * 3 + bar_h)        # 마지막 막대 아래

    # 범례 — 무늬가 뜻을 진다
    ly = flow.at(44)
    p.append(rect(x0, ly - 11, 26, 14, C_GRAY, rx=2))
    p.append(txt(x0 + 34, ly, "채움 = 실측값", size=12.5, opacity=0.9))
    p.append(rect(x0 + 150, ly - 11, 26, 14, "url(#hatch-slate)", rx=2))
    p.append(txt(x0 + 184, ly, "빗금 = 계산값 (실측이 아님)", size=12.5, opacity=0.9))

    p += caption(flow, 40, [
        "조건: 모델 gpt-5.4 · 토크나이저 unverified(확인 수단 없음) · 실행일 2026-08-27 ·",
        "표본 판정 대상 12개 과제 × 3회 = 36건 · 과금 방식 Pay-as-you-go · "
        "프롬프트 캐시가 전부 꺼진 상태.",
        "④ 는 한국어 −1.7% · 영어 −2.5% 의 평균입니다. "
        "③ 은 출력이 전혀 늘지 않았을 때의 상한입니다.",
    ])
    H = flow.at(22)
    return write("figure-1-four-rulers.svg", W, H,
                 "그림 1 — 같은 압축 한 번을, 네 가지 단위로 잰 값",
                 "같은 압축 실행 하나를 바이트, 청구 입력 토큰, 총 청구액 상한, "
                 "관측된 통과 1건당 비용의 네 가지 기준으로 잰 값을 막대로 비교한 그림.",
                 p)


# ---------------------------------------------------------------------------
# 그림 2 — PTU에서의 상한은 계약이 정하는 함수
# ---------------------------------------------------------------------------
def ceiling_pct(w):
    """PAPER.md §7.3 의 식 그대로. 새 식이 아니다."""
    i, o = S["input_tokens"], S["output_tokens"]
    return i / (i + w * o) * S["input_cut_rate_pct"]


def figure_2():
    W = 960
    L, R, T, B = 118, 830, 100, 380      # 그림틀
    w_lo, w_hi, y_hi = 1.0, 6.0, 14.0

    def px(w):
        return L + (w - w_lo) / (w_hi - w_lo) * (R - L)

    def py(v):
        return B - v / y_hi * (B - T)

    p = []
    p.append(txt(40, 46, "그림 2 — PTU에서의 절감 상한은 계약이 정하는 함수",
                 size=21, weight="bold"))
    p.append(txt(40, 74, "같은 압축인데, 출력 1토큰을 입력 몇 토큰으로 세느냐에 따라 "
                         "상한이 두 배 넘게 달라집니다.", size=14, opacity=0.9))

    # 눈금
    for v in range(0, 15, 2):
        y = py(v)
        p.append(line(L, y, R, y, width=1, opacity=0.16))
        p.append(txt(L - 12, y + 4, f"{v}%", size=12, anchor="end", opacity=0.85))
    for w in range(1, 7):
        x = px(w)
        p.append(line(x, B, x, B + 6, width=1, opacity=0.45))
    p.append(line(L, T, L, B, width=1.2, opacity=0.5))
    p.append(line(L, B, R, B, width=1.2, opacity=0.5))
    p.append(vtxt(70, (T + B) / 2, "용량 절감 상한"))

    # Pay-as-you-go 상한 — 파선(색이 아니라 선 모양으로 구분)
    yp = py(S["payg_ceiling_exact_pct"])
    p.append(line(L, yp, R, yp, color=C_BRONZE, width=2.2, dash="9 6"))
    p.append(txt(L + 10, yp - 10,
                 f"Pay-as-you-go 상한 {S['payg_ceiling_pct']:.1f}% — 환산비와 무관한 상수",
                 size=13, color=C_BRONZE, weight="bold"))

    # 곡선
    pts = []
    steps = 100
    for k in range(steps + 1):
        w = w_lo + (w_hi - w_lo) * k / steps
        pts.append(f"{px(w):.2f},{py(ceiling_pct(w)):.2f}")
    p.append(f'  <polyline points="{" ".join(pts)}" fill="none" '
             f'stroke="{C_TEAL}" stroke-width="2.8"/>')
    p.append(txt(px(1.7), py(ceiling_pct(1.7)) - 30,
                 "PTU 상한", size=13.5, color=C_TEAL, weight="bold"))

    # 본문 표에 있는 점에만 눈금을 붙인다 (w = 5 는 표에 없어 값을 적지 않는다)
    tick_flow = Flow(B)
    y_tick = tick_flow.at(24)
    y_share = tick_flow.at(20)
    for w, share, val in S["w_table"]:
        x, y = px(w), py(val)
        last = (w == 6)
        p.append(f'  <circle cx="{x:.2f}" cy="{y:.2f}" r="{6.5 if last else 4.6:g}" '
                 f'fill="{C_TEAL}"/>')
        if last:
            p.append(f'  <circle cx="{x:.2f}" cy="{y:.2f}" r="12" fill="none" '
                     f'stroke="{FG}" stroke-width="1.6"/>')
        if w == 1:
            # 왼쪽 끝 — 가운데 맞춤이면 세로축 눈금과 부딪힌다
            p.append(txt(x + 12, y - 6, f"{val:.1f}%", size=13.5, weight="bold"))
        else:
            p.append(txt(x, y - (24 if last else 15), f"{val:.1f}%", size=13.5,
                         anchor="middle", weight="bold"))
    for w in range(1, 7):
        p.append(txt(px(w), y_tick, str(w), size=13, anchor="middle", opacity=0.9))
    for w, share, _ in S["w_table"]:
        p.append(txt(px(w), y_share, f"입력 몫 {share:.1f}%", size=11.5,
                     anchor="middle", opacity=0.8))

    # 교점 설명
    xm = px(6)
    p.append(line(xm, yp + 16, xm - 92, yp + 58, width=1.1, opacity=0.55))
    p.append(txt(xm - 96, yp + 64,
                 f"환산비가 gpt-5.4의 가격비({S['price_ratio']})와",
                 size=12.5, anchor="end", weight="bold"))
    p.append(txt(xm - 96, yp + 81,
                 "같아지는 지점에서 두 상한이 만납니다.", size=12.5, anchor="end"))
    p.append(txt(xm - 96, yp + 98,
                 "우연이 아니라 두 식이 같아지는 지점입니다.", size=12.5,
                 anchor="end", opacity=0.88))

    flow = Flow(y_share)
    ax_title = flow.at(28)
    p.append(txt((L + R) / 2, ax_title,
                 "환산비 w — 출력 1토큰을 입력 몇 토큰으로 세는가",
                 size=13.5, anchor="middle", opacity=0.92))

    by = flow.at(34)
    p.append(rect(L, by - 11, 26, 14, "url(#hatch-slate)", rx=2))
    p.append(txt(L + 34, by, "빗금 = 계산값. 이 그림은 전체가 계산값입니다 — "
                             "실측이 아닙니다", size=12.5, weight="bold"))
    p.append(txt(L, flow.at(30),
                 "용량 절감 상한 = 입력토큰 ÷ (입력토큰 + w × 출력토큰) × 입력 토큰 절감률",
                 size=12.5, family=MONO, opacity=0.92))

    p += caption(flow, 40, [
        "조건: 모델 gpt-5.4 · 토크나이저 unverified · 실행일 2026-08-27 · "
        "표본 판정 대상 12개 과제 × 3회 = 36건 · 과금 방식 Pay-as-you-go.",
        f"실측에서 가져온 값은 무압축 입력 {S['input_tokens']:,}토큰 · 출력 "
        f"{S['output_tokens']:,}토큰 · 입력 토큰 절감률 "
        f"{S['input_cut_rate_pct']:.2f}% 셋뿐이고,",
        "곡선은 그 셋을 위 식에 넣은 계산입니다. 우리 측정 기록은 전부 Pay-as-you-go이며 "
        "PTU 환경은 재지 않았습니다.",
    ])
    H = flow.at(22)
    return write("figure-2-provisioned-throughput-ceiling.svg", W, H,
                 "그림 2 — PTU에서의 절감 상한은 계약이 정하는 함수",
                 "출력 1토큰을 입력 몇 토큰으로 환산하느냐(환산비 w)에 따라 PTU의 "
                 "용량 절감 상한이 11.8%에서 5.3%까지 내려가고, 환산비가 가격비 6과 "
                 "같아지는 지점에서 Pay-as-you-go 상한 5.3%와 만나는 것을 보인 곡선.",
                 p)


# ---------------------------------------------------------------------------
# 그림 3 — 한글 어절 비중이 달라지면 괴리도 달라진다
# ---------------------------------------------------------------------------
def figure_3():
    W = 960
    L, R, T, B = 118, 830, 126, 380
    x_hi, y_hi = 100.0, 15.0

    def px(v):
        return L + v / x_hi * (R - L)

    def py(v):
        return B - v / y_hi * (B - T)

    p = []
    p.append(txt(40, 46, "그림 3 — \"한국어 할증률\" 하나로 말할 수 없습니다",
                 size=21, weight="bold"))
    p.append(txt(40, 74, "같은 모델·같은 실행인데 문서 구성이 달라지면 괴리가 "
                         "다섯 배로 갈립니다.", size=14, opacity=0.9))
    p.append(txt(40, 96, "여기서 괴리는 청구 토큰 비가 바이트 비를 얼마나 넘는지입니다 "
                         "(청구 토큰 비 ÷ 바이트 비 − 1).", size=12.5, opacity=0.85))

    for v in range(0, 16, 3):
        y = py(v)
        p.append(line(L, y, R, y, width=1, opacity=0.16))
        p.append(txt(L - 12, y + 4, f"+{v}%", size=12, anchor="end", opacity=0.85))
    for v in range(0, 101, 20):
        x = px(v)
        p.append(line(x, B, x, B + 6, width=1, opacity=0.45))
    p.append(line(L, T, L, B, width=1.2, opacity=0.5))
    p.append(line(L, B, R, B, width=1.2, opacity=0.5))
    p.append(vtxt(62, (T + B) / 2, "바이트와 청구 토큰의 괴리"))

    # 점 1 — 실무형 혼합 (가로 범위가 있다). 네모 표식.
    x1a, x1b = px(S["mixed_share_lo"]), px(S["mixed_share_hi"])
    y1 = py(S["mixed_gap_pct"])
    p.append(line(x1a, y1, x1b, y1, color=C_SLATE, width=3.4, cap="round"))
    p.append(line(x1a, y1 - 7, x1a, y1 + 7, color=C_SLATE, width=2))
    p.append(line(x1b, y1 - 7, x1b, y1 + 7, color=C_SLATE, width=2))
    xm1 = (x1a + x1b) / 2
    p.append(f'  <rect x="{xm1 - 7:.2f}" y="{y1 - 7:.2f}" width="14" height="14" '
             f'fill="{C_SLATE}"/>')
    p.append(txt(xm1, y1 - 22, f"+{S['mixed_gap_pct']:.1f}%", size=17,
                 anchor="middle", weight="bold"))
    p.append(txt(xm1, y1 + 26, "실무형 혼합 (코드 리뷰·디버깅)", size=13.5,
                 anchor="middle", weight="bold"))

    # 점 2 — 한국어 산문. 동그라미 표식.
    x2, y2 = px(S["prose_share"]), py(S["prose_gap_pct"])
    p.append(f'  <circle cx="{x2:.2f}" cy="{y2:.2f}" r="8.5" fill="{C_TEAL}"/>')
    p.append(txt(x2, y2 - 20, f"+{S['prose_gap_pct']:.1f}%", size=17,
                 anchor="middle", weight="bold"))
    p.append(txt(x2, y2 - 42, "한국어 산문", size=13.5, anchor="middle",
                 weight="bold"))

    # 다섯 배 — 세로 괄호
    bx = R - 26
    p.append(line(bx, y1, bx, y2, width=1.4, opacity=0.6))
    p.append(line(bx - 6, y1, bx, y1, width=1.4, opacity=0.6))
    p.append(line(bx - 6, y2, bx, y2, width=1.4, opacity=0.6))
    p.append(txt(bx + 10, (y1 + y2) / 2 - 4, "약", size=12.5, opacity=0.9))
    p.append(txt(bx + 10, (y1 + y2) / 2 + 13, "다섯 배", size=13.5, weight="bold"))

    # 보간 금지 — 이 그림에서 가장 중요한 주석
    p.append(line(x1b + 10, y1 - 8, x2 - 14, y2 + 12, width=1.6, dash="3 7",
                  opacity=0.42))

    flow = Flow(B)
    y_tick = flow.at(24)
    for v in range(0, 101, 20):
        p.append(txt(px(v), y_tick, f"{v}%", size=12, anchor="middle", opacity=0.85))
    p.append(txt((L + R) / 2, flow.at(26), "문서의 한글 어절 비중", size=13.5,
                 anchor="middle", opacity=0.92))

    # 두 지점의 상세 — 표식 모양으로 잇는다 (색만으로 구분하지 않는다)
    k1 = flow.at(32)
    p.append(f'  <rect x="{L}" y="{k1 - 10:g}" width="12" height="12" '
             f'fill="{C_SLATE}"/>')
    p.append(txt(L + 24, k1,
                 f"실무형 혼합 (코드 리뷰·디버깅) — 한글 어절 "
                 f"{S['mixed_share_lo']:.0f}~{S['mixed_share_hi']:.0f}% · "
                 f"바이트 비 ×{S['mixed_byte_ratio']:.3f} → "
                 f"청구 토큰 비 ×{S['mixed_token_ratio']:.3f}", size=12,
                 opacity=0.92))
    k2 = flow.at(22)
    p.append(f'  <circle cx="{L + 6}" cy="{k2 - 4:g}" r="6" fill="{C_TEAL}"/>')
    p.append(txt(L + 24, k2,
                 f"한국어 산문 — 한글 어절 {S['prose_share']:.1f}% · "
                 f"바이트 비 ×{S['prose_byte_ratio']:.3f} → "
                 f"청구 토큰 비 ×{S['prose_token_ratio']:.3f}", size=12,
                 opacity=0.92))

    p.append(txt(L, flow.at(32),
                 "두 점 사이를 선으로 잇지 않았습니다 — 그 구간은 재지 않았습니다.",
                 size=13, weight="bold"))
    p.append(txt(L, flow.at(20),
                 "점선은 두 점이 있다는 표시일 뿐이고, 중간 비중에서 괴리가 얼마인지는 "
                 "이 측정으로 말할 수 없습니다.", size=12.5, opacity=0.9))

    p += caption(flow, 40, [
        "조건: 모델 gpt-5-6-sol · gpt-5.4 (기준선 실행) · 토크나이저 unverified · "
        "실행일 2026-08-27 ·",
        "표본 같은 내용을 한국어와 영어로 각각 쓴 여덟 쌍 · 무압축 · 과금 방식 Pay-as-you-go · "
        "프롬프트 캐시 전부 꺼진 상태.",
        "한국어 fixture 는 영어본을 옮겨 쓴 것이라 번역체 편향이 있습니다 — "
        "각 언어로 따로 쓴 문서와는 어절 구성이 다를 수 있습니다.",
    ])
    H = flow.at(22)
    return write("figure-3-korean-word-share-vs-gap.svg", W, H,
                 "그림 3 — 한글 어절 비중이 달라지면 괴리도 달라진다",
                 "한글 어절 비중이 37~40%인 실무형 혼합 문서에서 바이트와 청구 토큰의 "
                 "괴리가 +2.6%, 94.9%인 한국어 산문에서 +13.1%로 약 다섯 배 벌어진 것을 "
                 "두 점으로 보인 그림. 두 점 사이는 측정하지 않아 잇지 않았다.",
                 p)


# ---------------------------------------------------------------------------
# 그림 4 — 통과 1건당 비용
# ---------------------------------------------------------------------------
def figure_4():
    W = 960
    L, T, B = 130, 120, 372
    y_hi = 0.007
    group_w, bar_w, gap = 300, 66, 26

    def py(v):
        return B - v / y_hi * (B - T)

    p = []
    p.append(txt(40, 46, "그림 4 — 통과 1건당 비용", size=21, weight="bold"))
    p.append(txt(40, 74, "품질 기준을 통과한 결과 하나를 얻는 데 든 돈입니다. "
                         "낮을수록 좋습니다.", size=14, opacity=0.9))
    p.append(txt(40, 96, "디버깅 계열 과제 3개 × 3회 = 셀당 9건. "
                         "통과율은 막대 아래에 함께 적었습니다.", size=12.5,
                 opacity=0.85))

    for k in range(0, 8):
        v = 0.001 * k
        y = py(v)
        p.append(line(L, y, W - 70, y, width=1, opacity=0.16))
        p.append(txt(L - 12, y + 4, f"${v:.4f}", size=11.5, anchor="end",
                     opacity=0.85))
    p.append(line(L, T - 12, L, B, width=1.2, opacity=0.5))
    p.append(line(L, B, W - 70, B, width=1.2, opacity=0.5))
    p.append(vtxt(54, (T + B) / 2, "통과 1건당 비용"))

    p.append(rect(W - 300, 92, 26, 14, "url(#hatch-bronze)", rx=2))
    p.append(txt(W - 266, 104, "빗금 = 다른 모델로 돌린 결과", size=12, opacity=0.9))

    flow = Flow(B)
    y_opt = flow.at(22)
    y_name = flow.at(18)
    y_pass = flow.at(22)
    y_lang = flow.at(32)

    styles = {
        "A 무압축": (C_SLATE, None),
        "B 압축": (C_TEAL, None),
        "C 저비용 모델": (C_BRONZE, "hatch-bronze"),   # 모델이 다르다 — 무늬로 구분
    }
    for gi, lang in enumerate(("한국어", "영어")):
        gx = L + 46 + gi * (group_w + 74)
        rows = [r for r in S["cost"] if r[0] == lang]
        p.append(txt(gx + group_w / 2 - bar_w / 2, y_lang, lang, size=15.5,
                     anchor="middle", weight="bold"))
        for bi, (_, opt, passed, total, cost, delta) in enumerate(rows):
            x = gx + bi * (bar_w + gap)
            y = py(cost)
            color, pat = styles[opt]
            p.append(rect(x, y, bar_w, B - y, f"url(#{pat})" if pat else color, rx=2))
            p.append(txt(x + bar_w / 2, y - 24, f"${cost:.6f}", size=12.5,
                         anchor="middle", weight="bold"))
            if delta is not None:
                p.append(txt(x + bar_w / 2, y - 8, f"{delta:+.1f}%", size=12,
                             anchor="middle", opacity=0.88))
            p.append(txt(x + bar_w / 2, y_opt, opt.split(" ")[0], size=14,
                         anchor="middle", weight="bold"))
            p.append(txt(x + bar_w / 2, y_name, opt.split(" ", 1)[1], size=11.5,
                         anchor="middle", opacity=0.88))
            p.append(txt(x + bar_w / 2, y_pass, f"통과 {passed}/{total}", size=12.5,
                         anchor="middle", opacity=0.95))

    # 통과율 해석 주의 — 본문 §5.4·§5.5 의 핵심
    p.append(line(L, flow.at(20), W - 70, flow.y, width=1, opacity=0.3))
    p.append(txt(L, flow.at(20), "이 그림의 통과율을 모델 능력 차이로 읽으면 안 됩니다.",
                 size=13.5, weight="bold"))
    p.append(txt(L, flow.at(20),
                 f"저비용 모델이 놓친 4건을 전수 확인한 결과 "
                 f"{S['miss_line_number_only']}건은 결함을 맞게 짚고 줄 번호만 "
                 f"어긋난 것이고, 실제 오답은 {S['miss_real']}건이었습니다.",
                 size=12.5, opacity=0.92))
    p.append(txt(L, flow.at(18),
                 "판정 기준을 고치기 전까지 모델이 다른 옵션 사이의 통과율은 "
                 "인용하지 않습니다.", size=12.5, opacity=0.92))

    p += caption(flow, 40, [
        "조건: 모델 gpt-5.4 (A·B) · gpt-5.4-mini (C) · 토크나이저 unverified · "
        "실행일 2026-08-27 ·",
        "표본 디버깅 과제 3개 × 3회 = 셀당 9건 · 과금 방식 Pay-as-you-go · "
        "프롬프트 캐시 전부 꺼진 상태.",
    ])
    H = flow.at(22)
    return write("figure-4-cost-per-passed-task.svg", W, H,
                 "그림 4 — 통과 1건당 비용",
                 "무압축·압축·저비용 모델 세 옵션의 통과 1건당 비용을 한국어와 영어로 "
                 "나눠 비교한 막대그래프. 통과율을 함께 적었고, 저비용 모델의 통과율 "
                 "차이를 능력 차이로 읽으면 안 되는 이유를 함께 표시했다.",
                 p)


DELIVERY_DIR = os.path.join(os.path.dirname(OUT_DIR.rstrip("/")), "paper-delivery")
DELIVERY_MD = os.path.join(os.path.dirname(os.path.dirname(OUT_DIR.rstrip("/"))), "PAPER-DELIVERY-rev.md")
# 배포본(PAPER-DELIVERY-rev)의 그림 번호는 원고와 다르다. 번호는 배포본 md 에 그림이 등장하는 순서로
# 자동으로 매긴다 — 그림을 더 넣거나 순서를 바꿔도 여기서 다시 맞는다(2026-09-06. 손으로 짝지은
# 사전을 쓰다가 그림을 하나 더 넣으면서 깨진 일이 있었다). 용어는 그대로고 「그림 N」 번호만 바뀐다.
# 원고 자산(OUT_DIR)에서 복사하는 그림과, 배포본 전용으로 DELIVERY_DIR 에 직접 쓴 그림이 함께 대상이다.
DELIVERY_COPY_FROM_MANUSCRIPT = (
    "figure-1-four-rulers.svg",
    "figure-3-korean-word-share-vs-gap.svg",
    "figure-2-provisioned-throughput-ceiling.svg",
)


STRENGTH = {
    "stage": [1, 2, 3, 4, 5, 6],
    "ratio_ko": [1.16, 1.38, 1.42, 1.44, 3.29, 6.08],
    "ratio_en": [1.18, 1.44, 1.49, 1.61, 3.46, 5.89],
    "cost_ko": [-13.8, -27.3, -29.4, -30.4, -69.6, -66.0],   # gpt-5-6-sol, 무압축 대비 입력 쪽 청구액 변화율
    "cost_en": [-15.6, -30.7, -33.1, -37.7, -40.3, -64.9],
}
FIG4 = {
    "title": "그림 4 — 5단계에서 6단계로: 압축비는 오르고 절감은 줄어듭니다",
    "sub": "한국어 기준. 위는 압축비, 아래는 청구액 변화율입니다. 4단계와 5단계 사이에는 눈금이 없어 선으로 잇지 않았습니다.",
    "left": "압축비 (배)",
    "right": "입력 쪽 청구액 변화율 (무압축 대비)",
    "note": "압축비는 두 배포가 같고, 청구액 변화율은 gpt-5-6-sol의 값입니다. 영어 값은 「압축 강도 여섯 단계」 표에 있습니다.",
    "gap": "4~5단계 사이 눈금 없음",
    "cond": "조건: 실행일 2026-08-30 · 모델 gpt-5-6-sol · gpt-5.4 · 토크나이저 unverified · 540건 · Pay-as-you-go",
}


def figure_delivery_4():
    """강도 축 두 패널 — 위 압축비, 아래 무압축 대비 입력 쪽 청구액 변화율. 한국어만.

    이중축으로 겹치면 6단계에서 두 선이 축 배율 탓에 만나 교차점처럼 보인다(2026-09-06 검수).
    번호 문구는 renumber_delivery_figures() 가 등장 순서로 다시 매기므로 여기 숫자는 자리표시다.
    """
    W = 1000
    L, R = 150, 900
    T1, B1 = 130, 330
    T2, B2 = 380, 580
    st = STRENGTH["stage"]
    def px(i):
        return L + (i - 1) * (R - L) / 5
    def py_ratio(v):
        return B1 - (v - 1.0) / 6.0 * (B1 - T1)
    def py_cost(v):
        return B2 - (-v) / 80.0 * (B2 - T2)
    p = []
    p.append(txt(40, 46, FIG4["title"], size=21, weight="bold"))
    p.append(txt(40, 74, FIG4["sub"], size=14, opacity=0.9))
    for (T, B, ycb, ticks, fmt, label, color) in (
        (T1, B1, py_ratio, (1, 3, 5, 7), lambda v: f"{v}배", FIG4["left"], C_TEAL),
        (T2, B2, py_cost, (0, -20, -40, -60, -80), lambda v: f"{v:g}%", FIG4["right"], C_BRONZE),
    ):
        p.append(txt(L, T - 14, label, size=12.5, color=color, weight="bold"))
        p.append(line(L, T, L, B, width=1.2, opacity=0.5)); p.append(line(L, B, R, B, width=1.2, opacity=0.5))
        for v in ticks:
            p.append(line(L - 5, ycb(v), R, ycb(v), width=1, opacity=0.12))
            p.append(txt(L - 10, ycb(v) + 4, fmt(v), size=11.5, anchor="end", opacity=0.85))
        gx0, gx1 = px(4) + 18, px(5) - 18
        p.append(rect(gx0, T, gx1 - gx0, B - T, "#d9d9d9", opacity=0.45))
        p.append(txt((gx0 + gx1) / 2, T + 16, FIG4["gap"], size=11, anchor="middle", opacity=0.9))
    for i in st:
        p.append(txt(px(i), B2 + 22, f"{i}단계", size=12.5, anchor="middle", opacity=0.9))
    def series(key, ycb, color):
        vals = STRENGTH[key]
        for a, b in ((1, 2), (2, 3), (3, 4), (5, 6)):   # 4→5 는 잇지 않는다
            p.append(line(px(a), ycb(vals[a - 1]), px(b), ycb(vals[b - 1]), color=color, width=3))
        for i, v in zip(st, vals):
            p.append(f'  <circle cx="{px(i):g}" cy="{ycb(v):g}" r="5" fill="{color}"/>')
    series("ratio_ko", py_ratio, C_TEAL)
    series("cost_ko", py_cost, C_BRONZE)
    for i in (5, 6):
        rv, cv = STRENGTH["ratio_ko"][i - 1], STRENGTH["cost_ko"][i - 1]
        p.append(txt(px(i), py_ratio(rv) - 12, f"{rv:.2f}배", size=12, color=C_TEAL, weight="bold", anchor="middle"))
        p.append(txt(px(i), py_cost(cv) - 12, f"−{abs(cv):.1f}%", size=12, color=C_BRONZE, weight="bold", anchor="middle"))
    flow = Flow(B2 + 52)
    p.append(txt(40, flow.at(0), FIG4["note"], size=12.5, opacity=0.92))
    p.append(txt(40, flow.at(20), "5단계에서 6단계로 압축비는 3.29배에서 6.08배로 오르는데 청구액 변화율은 −69.6%에서 −66.0%로 물러섭니다.", size=12.5, opacity=0.92))
    p += caption(flow, 40, [FIG4["cond"]])
    H = flow.at(22)
    desc = (f"{FIG4['sub']} 위 패널은 압축 강도 1~6단계의 압축비, 아래 패널은 무압축 대비 입력 쪽 청구액 변화율입니다. "
            f"한국어 압축비 " + ", ".join(f"{v:g}배" for v in STRENGTH["ratio_ko"]) + "; 한국어 청구액 변화율 " +
            ", ".join(f"{v:g}%" for v in STRENGTH["cost_ko"]) + ". 5단계에서 6단계로 압축비는 오르는데 절감은 3.6퍼센트포인트 줄어듭니다. "
            f"4단계와 5단계 사이는 눈금이 없어 선으로 잇지 않았습니다. {FIG4['note']} {FIG4['cond']}")
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:g} {H:g}" width="{W:g}" height="{H:g}" role="img" aria-labelledby="t d" font-family="{FONT}">',
             f'  <title id="t">{esc(FIG4["title"])}</title>', f'  <desc id="d">{esc(desc)}</desc>'] + hatch_defs() + p
    os.makedirs(DELIVERY_DIR, exist_ok=True)
    path = os.path.join(DELIVERY_DIR, "figure-5-strength-vs-input-cost.svg")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts) + "\n</svg>\n")
    return path


def write_delivery_copies():
    os.makedirs(DELIVERY_DIR, exist_ok=True)
    for name in DELIVERY_COPY_FROM_MANUSCRIPT:
        src = os.path.join(OUT_DIR, name)
        if os.path.isfile(src):
            with open(src, encoding="utf-8") as fh, open(os.path.join(DELIVERY_DIR, name), "w", encoding="utf-8") as out:
                out.write(fh.read())


def renumber_delivery_figures():
    """배포본 md 의 등장 순서대로 DELIVERY_DIR 의 그림 안 「그림 N —」을 다시 매긴다."""
    import re as _re
    if not os.path.isfile(DELIVERY_MD):
        print(f"배포본 md 가 없어 번호를 매기지 못했다: {DELIVERY_MD}")
        return
    md = open(DELIVERY_MD, encoding="utf-8").read()
    order = _re.findall(r"!\[[^\]]*\]\(assets/paper-delivery/([^)\s]+)\)", md)
    for idx, name in enumerate(order, 1):
        path = os.path.join(DELIVERY_DIR, name)
        if not os.path.isfile(path):
            raise SystemExit(f"배포본 md 가 가리키는 그림이 없다: {name}")
        body = open(path, encoding="utf-8").read()
        body, n = _re.subn(r"그림 \d+ —", f"그림 {idx} —", body)
        if n == 0:
            raise SystemExit(f"그림 번호 문구를 찾지 못했다: {name}")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body)
        print(f"delivery figure {idx}: {name}")
    caps = _re.findall(r"^\*그림 (\d+) —", md, flags=_re.M)
    if [int(c) for c in caps] != list(range(1, len(order) + 1)):
        raise SystemExit(f"배포본 md 캡션 번호가 등장 순서와 다르다: {caps}")



if __name__ == "__main__":
    for fn in (figure_1, figure_2, figure_3, figure_4):
        print(fn())

    write_delivery_copies()
    figure_delivery_4()
    renumber_delivery_figures()
