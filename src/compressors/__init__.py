"""압축기(옵션 B, 도구 출력 압축 및 전보체 프로토콜).

- `passthrough` — 무변환 통과. 옵션 A/C 의 분모.
- `structural_l1` / `structural` / `structural_l3` … `structural_l6` — 규칙 기반 구조 압축기
  (JSON·로그). 이름의 `l<숫자>` 가 압축률 조절점이고 기본은 level 2 다.
- `caveman_lite` / `caveman_full` / `caveman_ultra` — 규칙 기반 전보체(telegraphic)
  압축기 (산문·JSON·로그). 출력 측 간결 응답 프로토콜(`PROMPT_PROTOCOLS`)도 같은 모듈에 둔다.

레지스트리 등록은 모듈을 import 해야 일어난다. 실행 경로에서는
`src/harness/runner.py` 가 압축기 모듈을 모두 import 한다.
"""

from .base import CompressionResult, Compressor, get_compressor, register, available

__all__ = [
    "CompressionResult",
    "Compressor",
    "get_compressor",
    "register",
    "available",
]
