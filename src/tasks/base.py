"""태스크 정의와 판정기 인터페이스.

repo 규칙: **판정기 없는 태스크는 결과에 넣지 않는다.** 그래서 Task는 judge 없이
생성될 수 없고, 레지스트리는 judge가 빠진 fixture를 로드 단계에서 걸러낸다.

**실행 하네스 비종속.** fixture 와 Task 는 선언적이다 — 지시문, 이름표 붙은 도구
출력, 판정기뿐이고 특정 클라이언트의 요청 형식을 담지 않는다. 하네스에 종속되는
부분은 아래 ``Task.build_messages`` 하나로 몰아 뒀다. 에이전트 하네스에서 같은
fixture 를 돌리려면 그 함수를 대체해 도구 출력을 도구 호출 결과로 되돌려주면 되고,
``ToolOutput.label`` 이 그때 도구 이름 자리에 들어간다. 판정기는 응답 텍스트만
받으므로(``Judge.judge``) 어느 쪽이든 그대로 쓴다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from ..compressors.caveman import DEFAULT_PROMPT_PROTOCOL, apply_prompt_protocol


@dataclass(frozen=True)
class ToolOutput:
    """압축 대상 구간. 옵션 B는 오직 이 부분만 건드린다.

    kind는 압축기의 선별 처리 힌트: json | log | html | code | text
    """

    label: str
    kind: str
    content: str


@dataclass(frozen=True)
class JudgeResult:
    passed: bool
    detail: dict[str, Any] = field(default_factory=dict)


class Judge(Protocol):
    name: str

    def judge(self, response_text: str, task: "Task") -> JudgeResult: ...


@dataclass(frozen=True)
class Task:
    task_id: str
    family: str          # code_review | test_generation | debugging | tokens_per_word
    lang: str            # ko | en
    system: str
    instruction: str
    tool_outputs: tuple[ToolOutput, ...]
    judge: Judge
    source: dict[str, Any] = field(default_factory=dict)   # 출처·라이선스·생성 방식
    meta: dict[str, Any] = field(default_factory=dict)
    # 정의–사용 참조 쌍. **판정에 쓰지 않는다** — 압축이 참조 대상을 끊었는지 세는
    # 별도 축이다 (src/tasks/references.py). 선언하지 않은 fixture 는 빈 값이고,
    # 그 경우 기록도 남지 않는다 — 0 으로 적으면 「끊김 없음」과 구분되지 않는다.
    reference_pairs: tuple[Any, ...] = ()

    def build_messages(
        self,
        compressed_outputs: list[str],
        prompt_protocol: str = DEFAULT_PROMPT_PROTOCOL,
    ) -> list[dict[str, str]]:
        """system + user 메시지를 만든다.

        compressed_outputs는 tool_outputs와 같은 길이여야 한다. 옵션 A/C에서는
        원본과 동일한 문자열이 들어온다 (passthrough).
        prompt_protocol 이 ``standard`` 가 아니면 언어에 맞는 출력 측 지시문을
        system 메시지에 덧붙인다 (캐시 접두사 변경).
        """
        if len(compressed_outputs) != len(self.tool_outputs):
            raise ValueError(
                f"{self.task_id}: tool_outputs {len(self.tool_outputs)}개인데 "
                f"압축 결과 {len(compressed_outputs)}개"
            )

        system_text, _ = apply_prompt_protocol(self.system, self.lang, prompt_protocol)
        blocks = [
            f"<tool_output label=\"{src.label}\" kind=\"{src.kind}\">\n{text}\n</tool_output>"
            for src, text in zip(self.tool_outputs, compressed_outputs)
        ]
        user = "\n\n".join([*blocks, self.instruction]) if blocks else self.instruction
        return [
            {"role": "system", "content": system_text},
            {"role": "user", "content": user},
        ]

    def original_tool_texts(self) -> list[str]:
        return [t.content for t in self.tool_outputs]
