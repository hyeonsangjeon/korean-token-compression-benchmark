"""한국어/영어 3중 대조표 — UTF-8 byte · 청구 토큰 · 청구액.

    python -m src.report.fertility results/<run>.jsonl -o results/<run>-fertility.md

무엇을 내는가: **같은 내용의 한국어/영어 쌍**에서 세 값이 각각 몇 배로 벌어지는지.
설계 문서 §3 **H1**("byte 절감률과 청구 토큰 절감률은 일치하지 않는다")이 겨냥하는
괴리가 여기서 숫자로 나온다. 절감률을 재기 전에, 같은 내용을 언어만 바꿔도 세 값이
따로 논다는 것부터 확인하는 자리다.

보고 규칙:

- **냉 호출 레코드만 쓴다.** 캐시가 맞은 레코드는 청구 토큰이 프롬프트 길이가 아니라
  캐시 적중률을 재게 된다. 캐시 지표를 안 주는 프로바이더의 레코드도 뺀다 — 냉 호출인지
  확인할 방법이 없으면 "확인 못 함"이지 "냉 호출"이 아니다.
- 3중 대조의 청구액은 **입력 쪽 금액**이다. 총 청구액에는 출력이 섞이는데, 출력 길이는
  프롬프트의 성질이 아니라 모델이 그때 얼마나 길게 썼는지다. 총액은 따로 낸다.
- 짝은 `task_id` 에서 언어 꼬리표(`_ko`/`_en`)를 뗀 것이 같고 **모델·실행 하네스·
  과금 방식·옵션이 전부 같은** 레코드끼리만 맺는다. 모델이 다르면 토크나이저가 달라서
  비율을 한 표에서 비교할 수 없다.
- 단어 수는 fixture 에서 다시 세되, 그 프롬프트의 byte 가 레코드의 `bytes_in` 과
  다르면 **단어당 토큰 수를 내지 않는다.** 실행 이후 fixture 가 바뀌었다는 뜻이다.
- `always_pass` 판정기 fixture(토큰 계측 전용)는 표에 남기되 **품질 수치가 아님을 표시**
  한다. 이 리포트는 품질을 집계하지 않는다 — 통과율은 `src.report.aggregate` 가 낸다.
"""

from __future__ import annotations

import argparse
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from ..harness.record import RunRecord, read_many
from ..harness.usage import NOT_REPORTED
from ..tasks.language_mix import measure
from ..tasks.registry import load_tasks

# 이 판정기를 쓴 fixture 는 토큰·byte·비용 계측 전용이다. 품질 수치가 아니다.
NON_QUALITY_JUDGES = {"always_pass"}

LANG_LEFT = "ko"
LANG_RIGHT = "en"

# 짝을 맺는 조건. 언어만 다르고 나머지가 전부 같아야 성립한다.
PAIR_DIMENSIONS = ("option", "model", "harness", "billing_mode")


def base_task_id(task_id: str) -> str:
    """`code_review_001_ko` → `code_review_001`."""
    for lang in (LANG_LEFT, LANG_RIGHT):
        if task_id.endswith(f"_{lang}"):
            return task_id[: -(len(lang) + 1)]
    return task_id


def is_cold(record: RunRecord) -> tuple[bool, str | None]:
    """냉 호출인가. 아니면 사유를 함께 돌려준다."""
    if record.cached_tokens_source != "reported":
        return False, f"캐시 지표 {record.cached_tokens_source or NOT_REPORTED}"
    if (record.cached_tokens or 0) > 0:
        return False, f"캐시 적중 {record.cached_tokens}토큰"
    return True, None


def input_side_cost(record: RunRecord) -> float | None:
    """입력 쪽 청구액 — 기본가·캐시 읽기·캐시 쓰기의 합. 출력은 빼고 본다."""
    breakdown = record.cost_breakdown
    if not breakdown:
        return None
    try:
        return (
            float(breakdown["input_usd"])
            + float(breakdown["cached_input_usd"])
            + float(breakdown["cache_write_usd"])
        )
    except (KeyError, TypeError, ValueError):
        return None


@dataclass
class Side:
    """짝의 한쪽 언어."""

    lang: str
    task_id: str
    n: int = 0
    bytes_in: list[int] = field(default_factory=list)
    input_tokens: list[int] = field(default_factory=list)
    output_tokens: list[int] = field(default_factory=list)
    input_costs: list[float] = field(default_factory=list)
    total_costs: list[float] = field(default_factory=list)
    cache_write: list[int] = field(default_factory=list)
    tokenizers: set[str] = field(default_factory=set)
    non_quality: bool = False

    def add(self, record: RunRecord) -> None:
        self.n += 1
        self.bytes_in.append(record.bytes_in)
        if record.billable_input_tokens is not None:
            self.input_tokens.append(record.billable_input_tokens)
        if record.billable_output_tokens is not None:
            self.output_tokens.append(record.billable_output_tokens)
        cost_in = input_side_cost(record)
        if cost_in is not None:
            self.input_costs.append(cost_in)
        if record.est_cost_usd is not None:
            self.total_costs.append(record.est_cost_usd)
        self.cache_write.append(record.cache_write_tokens or 0)
        self.tokenizers.add(record.tokenizer or "unverified")
        if (record.judge or {}).get("name") in NON_QUALITY_JUDGES:
            self.non_quality = True


@dataclass
class Pair:
    base_id: str
    family: str
    option: str
    model: str
    harness: str
    billing_mode: str
    left: Side                      # ko
    right: Side                     # en

    @property
    def n(self) -> int:
        return min(self.left.n, self.right.n)

    @property
    def complete(self) -> bool:
        return self.left.n > 0 and self.right.n > 0


@dataclass
class Fertility:
    """fixture 에서 다시 센 단어 수. 실행 당시 프롬프트와 같은지 byte 로 대조한다."""

    words: int
    hangul_words: int
    latin_words: int
    prompt_bytes: int


@dataclass
class Report:
    pairs: list[Pair]
    fertility: dict[str, Fertility]
    total_records: int
    used_records: int
    dropped: list[tuple[str, str]]
    run_ids: set[str]
    run_dates: set[str]
    unpaired: list[tuple[str, str]]


def _mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def _ratio(left: float | None, right: float | None) -> float | None:
    if left is None or right is None or not right:
        return None
    return left / right


def collect(records: Iterable[RunRecord], fixtures_dir: str | Path) -> Report:
    records = list(records)
    dropped: list[tuple[str, str]] = []
    sides: dict[tuple[str, ...], dict[str, Side]] = defaultdict(dict)
    families: dict[tuple[str, ...], str] = {}

    for r in records:
        if r.lang not in (LANG_LEFT, LANG_RIGHT):
            dropped.append((r.task_id, f"언어 {r.lang} — ko/en 쌍이 아니다"))
            continue
        cold, reason = is_cold(r)
        if not cold:
            dropped.append((r.task_id, reason or "냉 호출 아님"))
            continue
        key = (base_task_id(r.task_id),) + tuple(
            str(getattr(r, dim)) for dim in PAIR_DIMENSIONS
        )
        families.setdefault(key, r.task_family or "?")
        side = sides[key].setdefault(r.lang, Side(lang=r.lang, task_id=r.task_id))
        side.add(r)

    pairs: list[Pair] = []
    unpaired: list[tuple[str, str]] = []
    for key, by_lang in sorted(sides.items()):
        base, option, model, harness, billing = key
        left = by_lang.get(LANG_LEFT) or Side(lang=LANG_LEFT, task_id=f"{base}_{LANG_LEFT}")
        right = by_lang.get(LANG_RIGHT) or Side(lang=LANG_RIGHT, task_id=f"{base}_{LANG_RIGHT}")
        pair = Pair(
            base_id=base,
            family=families.get(key, "?"),
            option=option,
            model=model,
            harness=harness,
            billing_mode=billing,
            left=left,
            right=right,
        )
        if not pair.complete:
            missing = LANG_LEFT if left.n == 0 else LANG_RIGHT
            unpaired.append((f"{base} ({model})", f"{missing} 레코드 없음"))
            continue
        pairs.append(pair)

    report = load_tasks(fixtures_dir, require_judge=False)
    fertility: dict[str, Fertility] = {}
    for task in report.tasks:
        messages = task.build_messages(list(task.original_tool_texts()))
        prompt_text = "\n".join(m["content"] for m in messages)
        mix = measure(prompt_text)
        fertility[task.task_id] = Fertility(
            words=mix.words,
            hangul_words=mix.hangul_words,
            latin_words=mix.latin_words,
            prompt_bytes=len(prompt_text.encode("utf-8")),
        )

    used = sum(p.left.n + p.right.n for p in pairs)
    return Report(
        pairs=pairs,
        fertility=fertility,
        total_records=len(records),
        used_records=used,
        dropped=dropped,
        run_ids={r.run_id for r in records},
        run_dates={r.run_ts[:10] for r in records if r.run_ts},
        unpaired=unpaired,
    )


def _x(value: float | None) -> str:
    return "n/a" if value is None else f"×{value:.3f}"


def _num(value: float | None, digits: int = 1) -> str:
    return "n/a" if value is None else f"{value:,.{digits}f}"


def _usd(value: float | None) -> str:
    return "n/a" if value is None else f"${value:.6f}"


def _gap(token_ratio: float | None, byte_ratio: float | None) -> str:
    """토큰 비가 byte 비보다 얼마나 더 벌어지는가. H1 이 겨냥하는 칸이다."""
    if token_ratio is None or byte_ratio is None or not byte_ratio:
        return "n/a"
    return f"{(token_ratio / byte_ratio - 1) * 100:+.1f}%"


def _mark(pair: Pair) -> str:
    return " †" if pair.left.non_quality or pair.right.non_quality else ""


def render_markdown(report: Report, sources: list[str]) -> str:
    lines: list[str] = ["# 한국어/영어 3중 대조 — byte · 청구 토큰 · 청구액", ""]

    if not report.pairs:
        lines += ["짝을 맺을 수 있는 냉 호출 레코드가 없다.", ""]
        if report.dropped:
            lines += ["제외된 레코드:", ""]
            lines += [f"- `{t}` — {why}" for t, why in report.dropped[:20]]
            lines.append("")
        return "\n".join(lines)

    models = sorted({p.model for p in report.pairs})
    tokenizers = sorted(
        {t for p in report.pairs for t in (p.left.tokenizers | p.right.tokenizers)}
    )
    meta = [
        ("모델", ", ".join(models)),
        ("tokenizer", ", ".join(tokenizers)),
        ("실행일", ", ".join(sorted(report.run_dates)) or "n/a"),
        ("run_id", ", ".join(sorted(report.run_ids)) or "n/a"),
        ("source", ", ".join(sources)),
        (
            "레코드",
            f"{report.used_records} 사용 / {report.total_records} 기록 "
            f"(냉 호출만, 짝 {len(report.pairs)}개)",
        ),
    ]
    lines += ["| | |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in meta]
    lines += [
        "",
        "> 같은 내용의 한국어/영어 쌍에서 세 값이 각각 몇 배로 벌어지는지 본다.",
        "> 비율은 전부 **한국어 ÷ 영어**이고, 1보다 크면 한국어 쪽이 크다는 뜻이다.",
        "> 3중 대조의 청구액은 **입력 쪽 금액**이다 — 출력은 프롬프트의 성질이 아니라",
        "> 모델이 그때 얼마나 길게 썼는지라서 총액과 나눠 본다.",
        "",
    ]

    for model in models:
        subset = [p for p in report.pairs if p.model == model]
        lines += [f"## {model}", "", "### 3중 대조 (입력 쪽)", ""]
        lines += [
            "| 태스크 | family | ko byte | en byte | **byte 비** | ko 토큰 | en 토큰 "
            "| **토큰 비** | ko 입력액 | en 입력액 | **입력액 비** | 토큰−byte 괴리 | n |",
            "|:---|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for p in sorted(subset, key=lambda x: (x.family, x.base_id)):
            ko_byte, en_byte = _mean(p.left.bytes_in), _mean(p.right.bytes_in)
            ko_tok, en_tok = _mean(p.left.input_tokens), _mean(p.right.input_tokens)
            ko_cost, en_cost = _mean(p.left.input_costs), _mean(p.right.input_costs)
            br, tr, cr = _ratio(ko_byte, en_byte), _ratio(ko_tok, en_tok), _ratio(ko_cost, en_cost)
            lines.append(
                f"| `{p.base_id}`{_mark(p)} | {p.family} | {_num(ko_byte, 0)} | {_num(en_byte, 0)} "
                f"| {_x(br)} | {_num(ko_tok, 0)} | {_num(en_tok, 0)} | **{_x(tr)}** "
                f"| {_usd(ko_cost)} | {_usd(en_cost)} | {_x(cr)} | **{_gap(tr, br)}** | {p.n} |"
            )
        lines.append("")

        # family 별 분해 — 입력 형태(코드·JSON·로그·산문)에 따라 갈리는지 본다.
        by_family: dict[str, list[Pair]] = defaultdict(list)
        for p in subset:
            by_family[p.family].append(p)
        lines += ["### family 별 분해", ""]
        lines += [
            "| family | 태스크 수 | **byte 비** | **토큰 비** | **입력액 비** "
            "| 토큰−byte 괴리 | 레코드 n |",
            "|:---|---:|---:|---:|---:|---:|---:|",
        ]
        for family in sorted(by_family):
            group = by_family[family]
            ko_byte = _mean([v for p in group for v in p.left.bytes_in])
            en_byte = _mean([v for p in group for v in p.right.bytes_in])
            ko_tok = _mean([v for p in group for v in p.left.input_tokens])
            en_tok = _mean([v for p in group for v in p.right.input_tokens])
            ko_cost = _mean([v for p in group for v in p.left.input_costs])
            en_cost = _mean([v for p in group for v in p.right.input_costs])
            br, tr, cr = _ratio(ko_byte, en_byte), _ratio(ko_tok, en_tok), _ratio(ko_cost, en_cost)
            n = sum(p.left.n + p.right.n for p in group)
            lines.append(
                f"| {family} | {len(group)} | {_x(br)} | **{_x(tr)}** | {_x(cr)} "
                f"| **{_gap(tr, br)}** | {n} |"
            )
        lines.append("")

        # 단어당 토큰 수 — fixture 에서 다시 센 단어 수로 나눈다.
        lines += ["### 단어당 토큰 수", ""]
        lines += [
            "| 태스크 | 언어 | 단어 | 한글 어절 | 영어 어절 | 청구 입력 토큰 "
            "| **단어당 토큰** | 단어당 byte |",
            "|:---|:---|---:|---:|---:|---:|---:|---:|",
        ]
        stale: list[str] = []
        lang_totals: dict[str, tuple[int, float]] = {}
        acc: dict[str, list[tuple[int, float]]] = defaultdict(list)
        for p in sorted(subset, key=lambda x: (x.family, x.base_id)):
            for side in (p.left, p.right):
                fert = report.fertility.get(side.task_id)
                tokens = _mean(side.input_tokens)
                bytes_mean = _mean(side.bytes_in)
                if fert is None:
                    lines.append(
                        f"| `{side.task_id}` | {side.lang} | n/a (fixture 없음) "
                        "| | | | | |"
                    )
                    continue
                if bytes_mean is not None and fert.prompt_bytes != round(bytes_mean):
                    stale.append(
                        f"`{side.task_id}` (fixture {fert.prompt_bytes}B ≠ "
                        f"레코드 {round(bytes_mean)}B)"
                    )
                    lines.append(
                        f"| `{side.task_id}` | {side.lang} | {fert.words:,} "
                        f"| {fert.hangul_words:,} | {fert.latin_words:,} "
                        f"| {_num(tokens, 0)} | n/a (fixture 변경) | n/a |"
                    )
                    continue
                per_word = None if tokens is None or not fert.words else tokens / fert.words
                byte_per_word = (
                    None if bytes_mean is None or not fert.words else bytes_mean / fert.words
                )
                if per_word is not None:
                    acc[side.lang].append((fert.words, tokens))
                lines.append(
                    f"| `{side.task_id}` | {side.lang} | {fert.words:,} "
                    f"| {fert.hangul_words:,} | {fert.latin_words:,} "
                    f"| {_num(tokens, 0)} | **{_num(per_word, 3)}** "
                    f"| {_num(byte_per_word, 1)} |"
                )
        for lang, items in acc.items():
            words = sum(w for w, _ in items)
            tokens = sum(t for _, t in items)
            lang_totals[lang] = (words, tokens)
        if lang_totals:
            lines.append("")
            parts = []
            for lang in (LANG_LEFT, LANG_RIGHT):
                if lang not in lang_totals:
                    continue
                words, tokens = lang_totals[lang]
                parts.append(f"{lang} **{tokens / words:.3f}**(단어 {words:,}개)")
            summary = " / ".join(parts)
            both = all(l in lang_totals for l in (LANG_LEFT, LANG_RIGHT))
            if both:
                ko_words, ko_tok = lang_totals[LANG_LEFT]
                en_words, en_tok = lang_totals[LANG_RIGHT]
                summary += f" → 한국어가 영어의 **×{(ko_tok / ko_words) / (en_tok / en_words):.3f}**"
            lines += [f"- 전체 단어당 토큰: {summary}", ""]
        if stale:
            lines += [
                "- **fixture 가 실행 이후 바뀐 태스크가 있다.** 단어 수가 그때 보낸 "
                "프롬프트와 다르므로 단어당 토큰 수를 내지 않았다: " + ", ".join(stale),
                "",
            ]

    notes = _notes(report)
    if notes:
        lines += ["## 읽는 법과 한계", "", *notes, ""]
    return "\n".join(lines)


def _notes(report: Report) -> list[str]:
    notes: list[str] = []
    notes.append(
        "- `bytes_in` 은 **메시지 본문의 UTF-8 byte** 다. 채팅 템플릿 오버헤드"
        "(역할 표시·구분자)는 들어 있지 않다. 청구 토큰에는 그 오버헤드가 들어가므로, "
        "짧은 프롬프트일수록 단어당 토큰 수가 조금 높게 나온다."
    )
    notes.append(
        "- 단어는 한글 어절과 영어 낱말을 각각 1개로 센다"
        "(`src/tasks/language_mix.py` 와 같은 규칙). 한국어 fixture 본문에는 영어 기술 "
        "용어가 섞여 있고 도구 출력은 코드·JSON 이라 영어 어절이 많다 — **언어별 단어당 "
        "토큰 수는 순한국어 문서의 값이 아니라 이 워크로드 혼합의 값**이다."
    )
    thin = [p for p in report.pairs if p.n < 2]
    if thin:
        notes.append(
            f"- 표본이 1회뿐인 짝이 {len(thin)}개 있다"
            f"({', '.join(sorted('`' + p.base_id + '`' for p in thin))}). "
            "**방향성 확인 이상으로 인용하지 않는다.**"
        )
    non_quality = [p for p in report.pairs if p.left.non_quality or p.right.non_quality]
    if non_quality:
        notes.append(
            f"- † 표시 {len(non_quality)}개는 판정기가 `always_pass` 인 **토큰 계측 전용 "
            "fixture** 다. 토큰·byte·비용 계측에는 쓰고 품질 수치로는 쓰지 않는다. "
            "이 리포트는 애초에 품질을 집계하지 않는다."
        )
    write_pairs = [
        p for p in report.pairs
        if any(p.left.cache_write) or any(p.right.cache_write)
    ]
    if write_pairs:
        notes.append(
            f"- 냉 호출인데 **캐시 쓰기 토큰이 잡힌 짝이 {len(write_pairs)}개** 있다. "
            "캐시 쓰기는 기본 입력가보다 비싸므로 그 짝의 입력액 비는 토큰 비와 다르게 "
            "움직인다 — 청구액 열을 토큰 열의 다른 표현으로 읽으면 안 된다."
        )
    if report.dropped:
        reasons: dict[str, int] = defaultdict(int)
        for _, why in report.dropped:
            reasons[why] += 1
        detail = ", ".join(f"{why} {n}건" for why, n in sorted(reasons.items()))
        notes.append(f"- 제외한 레코드 {len(report.dropped)}건 — {detail}.")
    if report.unpaired:
        detail = ", ".join(f"{what} ({why})" for what, why in report.unpaired[:10])
        notes.append(
            f"- 짝을 못 맺은 태스크 {len(report.unpaired)}건 — {detail}. "
            "한쪽 언어만 있는 태스크는 비율을 낼 수 없다."
        )
    notes.append(
        "- 비율은 이 모델·이 fixture 셋의 값이다. **다른 모델로 옮겨 쓰지 않는다** — "
        "토크나이저가 다르면 같은 문장의 토큰 수가 달라진다. tokenizer 가 "
        "`unverified` 면 이름을 확인하지 못했다는 뜻이고, 그대로 적어 둔 것이다."
    )
    return notes


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m src.report.fertility",
        description="ko/en 쌍의 byte·청구 토큰·청구액 3중 대조",
    )
    p.add_argument("inputs", nargs="+", help="results/*.jsonl")
    p.add_argument("--fixtures", default="data/public", help="fixture 디렉터리")
    p.add_argument("-o", "--out", default=None, help="마크다운 출력 경로 (기본 stdout)")
    args = p.parse_args(argv)

    paths = [Path(x) for x in args.inputs]
    missing = [str(x) for x in paths if not x.exists()]
    if missing:
        print(f"[fertility] 입력 없음: {', '.join(missing)}", file=sys.stderr)
        return 2

    report = collect(read_many(paths), args.fixtures)
    markdown = render_markdown(report, [x.name for x in paths])

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown + "\n", encoding="utf-8")
        print(f"[fertility] {out}", file=sys.stderr)
    else:
        print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
