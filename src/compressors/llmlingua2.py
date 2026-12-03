"""LLMLingua-2 압축기 (Microsoft Research, MIT).

    python -m src.compressors.llmlingua2 data/public/debugging/debugging_001_ko.json
    python -m src.compressors.llmlingua2 --rate 0.5 --model base <fixture>

`src/compressors/base.py` 가 압축기에 요구하는 세 조건을 이 압축기가 어떻게
만족하는지 먼저 적는다. 이 압축기는 **모델을 쓰기 때문에** 조건 해석이 규칙 기반
압축기와 다르다.

- **CPU 기반.** 만족한다. 다만 뜻이 다르다. 원 조건의 취지는 "압축하려고 API 를
  부르면 절감액을 그 호출이 먹는다"였다. LLMLingua-2 는 로컬 인코더 모델이라
  API 호출이 없고 청구 토큰도 늘지 않는다. **대신 지연이 늘고 메모리를 먹는다.**
  그 비용은 금액이 아니라 `total_ms` 와 상주 메모리로 나타나므로, 이 압축기를 쓴
  결과는 절감액만 보지 말고 지연을 같이 봐야 한다.
- **결정론적.** 만족한다. 토큰 분류 모델의 확률에 고정 임계값을 적용해 남길 토큰을
  고르는 방식이고 표집이 없다. 같은 입력·같은 rate·같은 모델이면 같은 출력이다.
  이 모듈의 `--check` 가 같은 입력을 두 번 돌려 그 성질을 실제로 확인한다.
- **도구 출력 구간에만 적용.** 호출 측 책임이다. 이 클래스는 넘어온 문자열만 줄인다.

## 왜 kind 로 걸러 내는가

LLMLingua-2 의 공개 체크포인트는 **MeetingBank(회의록) 로 학습됐다.** 학습 분포가
산문이라 코드·스택 트레이스·구조화 로그에 쓰면 두 가지가 같이 깨진다.

1. 줄 번호가 밀린다. 판정기가 `파일:줄번호` 로 정답을 확인하므로 곧바로 오답이 된다
2. 식별자 중간이 잘린다. `get_json` 이 `get` 이 되면 참조 대상이 사라진다

그래서 기본값은 `text` 계열에만 적용이다. 코드·JSON 을 넣고 싶으면 호출 측이
`force_kinds` 로 명시해야 한다 — 기본값으로 조용히 망가뜨리지 않는다.

## 한국어

체크포인트가 두 가지다. 둘 다 다국어 어휘라 한국어가 들어간다.

- `xlm-roberta-large` 계열 — 약 2.25 GB. 이 저장소의 실측 기준값
- `bert-base-multilingual-cased` 계열 — 약 0.71 GB. 가볍지만 한국어에서 조사를
  더 많이 떨어뜨린다 (`docs/TOOL-GUIDE.md` 참조)

한국어는 조사가 문법 기능을 지므로 토큰 단위로 지우면 격이 사라진다. 절감률만 보고
쓰면 안 되는 이유이고, 이 압축기를 품질 판정과 반드시 같이 돌려야 하는 이유다.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .base import CompressionResult, register

# 체크포인트 별칭. 물리 이름을 코드 여기저기 흩지 않는다.
MODELS = {
    "large": "microsoft/llmlingua-2-xlm-roberta-large-meetingbank",
    "base": "microsoft/llmlingua-2-bert-base-multilingual-cased-meetingbank",
}
DEFAULT_MODEL = "large"
DEFAULT_RATE = 0.5

# 산문 계열에만 적용한다. 위 「왜 kind 로 걸러 내는가」 참조.
COMPRESSIBLE_KINDS = frozenset({"text"})

# 지워지면 문장이 깨지는 토큰. LLMLingua-2 의 force_tokens 로 넘긴다.
FORCE_TOKENS = ["\n", "?", ".", ","]


@dataclass
class LLMLingua2Compressor:
    """LLMLingua-2 토큰 분류 압축기.

    모델 로드가 수십 초 걸리므로 인스턴스당 한 번만 로드하고 재사용한다.
    """

    rate: float = DEFAULT_RATE
    model_key: str = DEFAULT_MODEL
    device: str = "cpu"
    force_kinds: frozenset[str] = field(default_factory=lambda: COMPRESSIBLE_KINDS)
    _engine: Any = field(default=None, init=False, repr=False)
    _load_s: float = field(default=0.0, init=False, repr=False)

    @property
    def name(self) -> str:
        return f"llmlingua2_{self.model_key}_r{self.rate:g}"

    @property
    def model_id(self) -> str:
        return MODELS[self.model_key]

    def _load(self) -> Any:
        if self._engine is None:
            try:
                from llmlingua import PromptCompressor
            except ImportError as exc:  # 설치 안내를 결과에 남긴다
                raise RuntimeError(
                    "llmlingua 가 없다. docs/TOOL-GUIDE.md 의 설치 절을 따른다: "
                    "virtualenv .venv-llmlingua && .venv-llmlingua/bin/pip install llmlingua"
                ) from exc
            t0 = time.perf_counter()
            self._engine = PromptCompressor(
                model_name=self.model_id, use_llmlingua2=True, device_map=self.device
            )
            self._load_s = time.perf_counter() - t0
        return self._engine

    def compress(self, text: str, kind: str = "text") -> CompressionResult:
        before = len(text.encode("utf-8"))
        base_detail: dict[str, Any] = {
            "kind": kind,
            "model": self.model_id,
            "rate_target": self.rate,
            "bytes_in": before,
        }

        if kind not in self.force_kinds:
            return CompressionResult(
                text=text,
                detail={
                    **base_detail,
                    "noop": True,
                    # 코드·JSON·로그를 조용히 통과시키는 것이 아니라, 통과시킨 사유를
                    # 레코드에 남긴다. 절감률 0 의 원인이 결과에서 보여야 한다.
                    "skipped": "산문 계열이 아님 (MeetingBank 학습 분포 밖)",
                    "bytes_out": before,
                    "bytes_saved_pct": 0.0,
                },
            )

        engine = self._load()
        t0 = time.perf_counter()
        out = engine.compress_prompt(text, rate=self.rate, force_tokens=list(FORCE_TOKENS))
        elapsed_ms = (time.perf_counter() - t0) * 1000

        compressed = out["compressed_prompt"]
        after = len(compressed.encode("utf-8"))
        return CompressionResult(
            text=compressed,
            detail={
                **base_detail,
                "noop": False,
                "bytes_out": after,
                "bytes_saved_pct": round((before - after) / before * 100, 2) if before else 0.0,
                # 도구가 스스로 보고하는 수치. 우리 청구 토큰과 **다른 단위**다.
                # 안내서의 「보고 단위 3단 사다리」에서 두 번째 칸에 해당한다.
                "tool_reported": {
                    "origin_tokens": out.get("origin_tokens"),
                    "compressed_tokens": out.get("compressed_tokens"),
                    "rate": out.get("rate"),
                    "ratio": out.get("ratio"),
                    "counted_by": "llmlingua2 내부 토크나이저 (API 청구 토큰 아님)",
                },
                "compress_ms": round(elapsed_ms, 1),
                "model_load_s": round(self._load_s, 1),
            },
        )


@register("llmlingua2")
def _factory_large() -> LLMLingua2Compressor:
    return LLMLingua2Compressor(rate=DEFAULT_RATE, model_key="large")


@register("llmlingua2_base")
def _factory_base() -> LLMLingua2Compressor:
    return LLMLingua2Compressor(rate=DEFAULT_RATE, model_key="base")


# ------------------------------------------------------------------- 확인 실행


def _check_determinism(compressor: LLMLingua2Compressor, text: str, kind: str) -> bool:
    """같은 입력을 두 번 돌려 출력이 같은지 본다. 결정론 조건의 실제 확인이다."""
    first = compressor.compress(text, kind=kind).text
    second = compressor.compress(text, kind=kind).text
    return first == second


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.compressors.llmlingua2")
    ap.add_argument("fixture", type=Path, help="data/public/... 의 fixture JSON")
    ap.add_argument("--rate", type=float, default=DEFAULT_RATE, help="남길 비율 (기본 0.5)")
    ap.add_argument("--model", choices=sorted(MODELS), default=DEFAULT_MODEL)
    ap.add_argument("--kinds", nargs="*", default=None, help="적용할 kind 목록 (기본 text)")
    ap.add_argument("--check", action="store_true", help="결정론 확인까지 수행")
    args = ap.parse_args(argv)

    fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
    kinds = frozenset(args.kinds) if args.kinds else COMPRESSIBLE_KINDS
    compressor = LLMLingua2Compressor(rate=args.rate, model_key=args.model, force_kinds=kinds)

    print(f"# {args.fixture}  ({fixture.get('lang')}, {fixture.get('family')})")
    print(f"# 압축기 {compressor.name}  모델 {compressor.model_id}\n")

    for tool in fixture.get("tool_outputs", []):
        result = compressor.compress(tool["content"], kind=tool["kind"])
        detail = result.detail
        head = f"{tool['label']} (kind={tool['kind']})"
        if detail.get("noop"):
            print(f"{head}: 통과 — {detail.get('skipped')}")
            continue
        tr = detail["tool_reported"]
        print(
            f"{head}: {detail['bytes_in']} → {detail['bytes_out']} bytes "
            f"(절감 {detail['bytes_saved_pct']:.1f}%) | "
            f"도구 보고 {tr['origin_tokens']} → {tr['compressed_tokens']} 토큰 "
            f"({tr['rate']}) | {detail['compress_ms']:.0f} ms"
        )
        if args.check:
            ok = _check_determinism(compressor, tool["content"], tool["kind"])
            print(f"    결정론 확인: {'같은 출력' if ok else '★ 출력이 갈림'}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
