"""OpenAI 호환 chat completions 클라이언트.

특정 벤더 SDK에 묶지 않고 wire format만 맞춘다. 타깃 모델이 미정이고 멀티 프로바이더
가능성이 있어서, 교체 지점은 config의 base_url 하나여야 한다.

응답의 ``usage``는 **가공 없이 그대로** 반환한다. 정규화는 usage.py가 따로 한다.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from .config import GenerationConfig, ModelConfig, ProviderConfig

Message = dict[str, str]


class ProviderError(RuntimeError):
    """호출 실패. 재시도 여부는 status로 판단한다."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status
        # 마지막 실패까지의 시도 기록. 실패로 끝난 실행도 청구는 발생할 수 있어서
        # 예외에 붙여 보낸다 — 여기서 떨어뜨리면 그 청구분은 어디에도 안 남는다.
        self.attempt_log: list[dict[str, Any]] = []

    @property
    def retryable(self) -> bool:
        if self.status is None:
            return True  # 네트워크/타임아웃
        return self.status == 429 or 500 <= self.status < 600


@dataclass
class ChatResponse:
    text: str
    raw_usage: Any
    raw_response: dict[str, Any]
    latency_ms: float
    model_reported: str | None = None
    finish_reason: str | None = None
    attempts: int = 1
    # 시도별 기록. 성공한 시도까지 포함해 이 호출이 몇 번 왕복했고 각각 무엇을
    # 청구했는지가 남는다. 실패 응답에 usage 가 실려 오면 그것도 그대로 담는다.
    attempt_log: list[dict[str, Any]] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


class ChatClient:
    """provider.type에 따라 실제 HTTP 호출 또는 mock 응답을 낸다."""

    def __init__(self, provider: ProviderConfig, timeout_s: float = 120.0, max_retries: int = 0):
        self.provider = provider
        self.timeout_s = timeout_s
        self.max_retries = max_retries

    # ------------------------------------------------------------------ public

    def complete(
        self,
        model: ModelConfig,
        messages: list[Message],
        generation: GenerationConfig,
    ) -> ChatResponse:
        if self.provider.type == "mock":
            return _mock_complete(model, messages, generation)
        if self.provider.type != "openai_compat":
            raise ProviderError(f"지원하지 않는 provider type: {self.provider.type!r}")
        return self._http_complete(model, messages, generation)

    # ----------------------------------------------------------------- private

    def _http_complete(
        self,
        model: ModelConfig,
        messages: list[Message],
        generation: GenerationConfig,
    ) -> ChatResponse:
        if not self.provider.base_url:
            raise ProviderError(f"providers.{self.provider.key}: base_url 미설정")

        url = self.provider.base_url.rstrip("/") + "/chat/completions"
        payload: dict[str, Any] = {
            "model": model.name,
            "messages": messages,
            **generation.as_payload(),
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        headers = {"Content-Type": "application/json", **self.provider.extra_headers}
        if self.provider.api_key:
            headers["Authorization"] = f"Bearer {self.provider.api_key}"

        last_error: ProviderError | None = None
        attempt_log: list[dict[str, Any]] = []
        for attempt in range(1, self.max_retries + 2):
            request = urllib.request.Request(url, data=body, headers=headers, method="POST")
            started = time.perf_counter()
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_s) as resp:
                    latency_ms = (time.perf_counter() - started) * 1000
                    data = json.loads(resp.read().decode("utf-8"))
                attempt_log.append(_attempt_entry(attempt, "ok", resp.status, latency_ms,
                                                  data.get("usage")))
                return _parse_response(data, latency_ms, attempt, attempt_log)
            except urllib.error.HTTPError as exc:
                latency_ms = (time.perf_counter() - started) * 1000
                detail = exc.read().decode("utf-8", errors="replace")[:500]
                attempt_log.append(_attempt_entry(attempt, "http_error", exc.code, latency_ms,
                                                  _usage_in_error(detail)))
                last_error = ProviderError(f"HTTP {exc.code}: {detail}", status=exc.code)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                latency_ms = (time.perf_counter() - started) * 1000
                # 응답 자체가 안 왔으니 usage 는 관측 불가다. 0으로 적지 않는다 —
                # "안 쓴 것"과 "못 센 것"은 다르다.
                attempt_log.append(_attempt_entry(attempt, "network_error", None, latency_ms, None))
                last_error = ProviderError(f"{type(exc).__name__}: {exc}")

            if not last_error.retryable or attempt > self.max_retries:
                break
            time.sleep(min(2 ** (attempt - 1), 8))

        assert last_error is not None
        last_error.attempt_log = attempt_log
        raise last_error


def _attempt_entry(
    attempt: int,
    outcome: str,
    status: int | None,
    latency_ms: float,
    usage: Any,
) -> dict[str, Any]:
    return {
        "attempt": attempt,
        "outcome": outcome,          # ok | http_error | network_error
        "status": status,
        "latency_ms": round(latency_ms, 3),
        # usage 원본 그대로. None 은 "프로바이더가 안 줬다"는 뜻이며 0이 아니다.
        "usage": usage,
    }


def _usage_in_error(detail: str) -> Any:
    """오류 응답 본문에 usage 가 실려 있으면 꺼낸다.

    실패한 시도도 청구되는 경우가 있고(생성 도중 끊긴 응답 등), 그 청구분은 이
    자리에서만 관측된다. 대부분의 프로바이더는 주지 않으므로 보통 None 이 되며,
    **없을 때 추정하지 않는다.**
    """
    try:
        parsed = json.loads(detail)
    except (json.JSONDecodeError, TypeError):
        return None
    if isinstance(parsed, dict):
        usage = parsed.get("usage")
        if usage is None and isinstance(parsed.get("error"), dict):
            usage = parsed["error"].get("usage")
        return usage
    return None


def _parse_response(
    data: dict[str, Any],
    latency_ms: float,
    attempts: int,
    attempt_log: list[dict[str, Any]] | None = None,
) -> ChatResponse:
    choices = data.get("choices") or []
    text = ""
    finish_reason = None
    if choices:
        first = choices[0] or {}
        finish_reason = first.get("finish_reason")
        message = first.get("message") or {}
        text = message.get("content") or ""
        if isinstance(text, list):  # 일부 프로바이더는 content를 파트 배열로 준다
            text = "".join(part.get("text", "") for part in text if isinstance(part, dict))

    return ChatResponse(
        text=text,
        raw_usage=data.get("usage"),
        raw_response=data,
        latency_ms=latency_ms,
        model_reported=data.get("model"),
        finish_reason=finish_reason,
        attempts=attempts,
        attempt_log=attempt_log or [],
    )


def _mock_complete(
    model: ModelConfig,
    messages: list[Message],
    generation: GenerationConfig,
) -> ChatResponse:
    """네트워크 없이 하네스 배선(usage 수집 → 레코드 → 리포트)을 검증하는 응답.

    여기서 만든 토큰 수는 **측정값이 아니다.** 결과 레코드의 model에 mock 이름이
    남으므로 실측과 섞이지 않는다. 캐시 필드는 일부러 주지 않아
    not_reported 경로가 실제로 동작하는지 함께 검증한다.
    """
    prompt = "\n".join(m.get("content", "") for m in messages)
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()

    # 결정론적이되 언어별 바이트/토큰 괴리를 흉내내도록: 바이트가 아니라 문자 수 기반.
    prompt_tokens = max(1, len(prompt) // 2)
    completion_tokens = min(generation.max_tokens or 1024, 32)

    text = f"[mock:{model.name}] {digest[:8]}"
    data = {
        "id": f"mock-{digest[:12]}",
        "model": model.name,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                     "finish_reason": "stop"}],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }
    return ChatResponse(
        text=text,
        raw_usage=data["usage"],
        raw_response=data,
        latency_ms=0.0,
        model_reported=model.name,
        finish_reason="stop",
        attempt_log=[_attempt_entry(1, "ok", 200, 0.0, data["usage"])],
        extra={"mock": True},
    )
