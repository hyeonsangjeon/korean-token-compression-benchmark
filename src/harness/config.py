"""config.yaml 로더.

엔드포인트·모델명·토크나이저·단가를 전부 config에서 읽는다. 코드에 하드코딩된
프로바이더나 모델은 없어야 한다 (타깃 모델 미정 상태이므로).

비밀값은 ``${VAR}`` / ``${VAR:-default}`` 형태로만 참조하며 로드 시 환경변수로 치환된다.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..compressors.caveman import DEFAULT_PROMPT_PROTOCOL, PROMPT_PROTOCOLS
from .record import BILLING_MODES, BILLING_PAYGO, HARNESS_DIRECT_SDK

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


class ConfigError(ValueError):
    """config.yaml이 하네스가 요구하는 형태가 아닐 때."""


def _expand(value: Any) -> Any:
    """문자열 안의 ${VAR} / ${VAR:-default} 를 환경변수로 치환한다.

    값 전체가 하나의 참조이고 결과가 빈 문자열이면 None으로 접는다.
    (미설정 키를 빈 문자열로 넘겨 인증 오류를 헷갈리게 만들지 않기 위해)
    """
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand(v) for v in value]
    if not isinstance(value, str):
        return value

    whole_match = _ENV_PATTERN.fullmatch(value)

    def repl(m: re.Match[str]) -> str:
        return os.environ.get(m.group(1)) or (m.group(2) or "")

    expanded = _ENV_PATTERN.sub(repl, value)
    if whole_match and expanded == "":
        return None
    return expanded


@dataclass(frozen=True)
class TokenizerRef:
    """토크나이저 식별자.

    label은 결과에 반드시 남는 기록용 이름이고, local_estimator는 진단용 로컬
    카운터 지정이다. billable token 계산에는 어느 쪽도 쓰이지 않는다.
    """

    label: str
    local_estimator: str = "none"


@dataclass(frozen=True)
class Pricing:
    """USD / 1M tokens. 미설정 항목은 None이며 0으로 대체하지 않는다."""

    input_per_1m: float | None = None
    output_per_1m: float | None = None
    cached_input_per_1m: float | None = None
    # 캐시 쓰기 단가 (할증). None 은 **"할증 없음 = 기본 입력가"** 로 계산된다 —
    # config.yaml 이 확인된 메터가 없을 때만 null 을 쓰기 때문이다(추정 금지).
    # 단가를 모르는 프로바이더를 넣게 되면 여기서 조용히 할증 0으로 잡히므로,
    # config 쪽에 어느 쪽인지 주석으로 남겨야 한다.
    cache_write_per_1m: float | None = None

    @property
    def is_configured(self) -> bool:
        return self.input_per_1m is not None or self.output_per_1m is not None


@dataclass(frozen=True)
class ProviderConfig:
    key: str
    type: str
    base_url: str | None = None
    api_key: str | None = None
    extra_headers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class GenerationConfig:
    """요청 본문의 생성 파라미터.

    모델마다 받는 파라미터가 다르다. 예를 들어 어떤 배포는 ``max_tokens`` 를 거부하고
    ``max_completion_tokens`` 를 요구하며, ``temperature`` 를 기본값 외의 값으로 주면
    400을 돌려준다. 그래서 값 자체(``temperature``)와 **필드 이름**(``max_tokens_field``)을
    둘 다 config에서 바꿀 수 있게 두고, None인 항목은 요청에서 아예 뺀다.

    "보내지 않음"과 "0을 보냄"은 다른 요청이다 — None으로 구분한다.
    """

    temperature: float | None = 0.0
    max_tokens: int | None = 1024
    max_tokens_field: str = "max_tokens"
    seed: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def merged(self, override: dict[str, Any] | None) -> "GenerationConfig":
        """모델별 override를 얹는다. **키가 있으면** 적용한다 (값이 None이어도)."""
        if not override:
            return self
        data = {
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "max_tokens_field": self.max_tokens_field,
            "seed": self.seed,
            "extra": {**self.extra, **(override.get("extra") or {})},
        }
        for key in ("temperature", "max_tokens", "max_tokens_field", "seed"):
            if key in override:
                data[key] = override[key]
        if data["max_tokens_field"] is None:
            data["max_tokens_field"] = "max_tokens"
        return GenerationConfig(**data)

    def as_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        if self.max_tokens is not None:
            payload[self.max_tokens_field] = self.max_tokens
        if self.seed is not None:
            payload["seed"] = self.seed
        payload.update(self.extra)
        return payload


@dataclass(frozen=True)
class ModelConfig:
    role: str
    provider: ProviderConfig
    name: str
    tokenizer: TokenizerRef
    pricing: Pricing
    generation: GenerationConfig = field(default_factory=GenerationConfig)


@dataclass(frozen=True)
class OptionConfig:
    key: str
    label: str
    models: tuple[ModelConfig, ...]
    compressor: str
    prompt_protocol: str = DEFAULT_PROMPT_PROTOCOL

    @property
    def model(self) -> ModelConfig:
        """대표 모델. 모델을 하나만 쓰는 옵션에서는 그게 곧 이 옵션의 모델이다."""
        return self.models[0]


@dataclass(frozen=True)
class RunConfig:
    results_dir: Path
    raw_dir: Path
    repeats: int = 1
    max_retries: int = 2
    timeout_s: float = 120.0
    # 실행 조건. 레코드에 그대로 실려 결과의 비교 단위를 가른다 (record.py 참조).
    harness: str = HARNESS_DIRECT_SDK
    billing_mode: str = BILLING_PAYGO


@dataclass(frozen=True)
class TasksConfig:
    fixtures_dir: Path
    languages: tuple[str, ...]
    require_judge: bool = True


@dataclass(frozen=True)
class Config:
    path: Path
    run: RunConfig
    providers: dict[str, ProviderConfig]
    models: dict[str, ModelConfig]
    options: dict[str, OptionConfig]
    tasks: TasksConfig
    generation: GenerationConfig

    def option(self, key: str) -> OptionConfig:
        try:
            return self.options[key]
        except KeyError:
            known = ", ".join(sorted(self.options)) or "(없음)"
            raise ConfigError(f"옵션 {key!r} 미정의. config.yaml options: {known}") from None


def _require(mapping: dict[str, Any], key: str, where: str) -> Any:
    if key not in mapping:
        raise ConfigError(f"{where}: 필수 키 {key!r} 누락")
    return mapping[key]


def load_config(path: str | Path) -> Config:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"config 파일 없음: {path}")

    raw = _expand(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: 최상위가 매핑이 아님")

    providers: dict[str, ProviderConfig] = {}
    for key, spec in (raw.get("providers") or {}).items():
        spec = spec or {}
        providers[key] = ProviderConfig(
            key=key,
            type=_require(spec, "type", f"providers.{key}"),
            base_url=spec.get("base_url"),
            api_key=spec.get("api_key"),
            extra_headers=spec.get("extra_headers") or {},
        )
    if not providers:
        raise ConfigError(f"{path}: providers 가 비어 있음")

    gen_spec = raw.get("generation") or {}
    generation = GenerationConfig().merged(gen_spec)

    models: dict[str, ModelConfig] = {}
    for role, spec in (raw.get("models") or {}).items():
        spec = spec or {}
        provider_key = _require(spec, "provider", f"models.{role}")
        if provider_key not in providers:
            raise ConfigError(f"models.{role}: 알 수 없는 provider {provider_key!r}")
        tok = spec.get("tokenizer") or {}
        price = spec.get("pricing") or {}
        models[role] = ModelConfig(
            role=role,
            provider=providers[provider_key],
            name=_require(spec, "name", f"models.{role}"),
            tokenizer=TokenizerRef(
                label=tok.get("label") or "unspecified",
                local_estimator=tok.get("local_estimator") or "none",
            ),
            pricing=Pricing(
                input_per_1m=price.get("input_per_1m"),
                output_per_1m=price.get("output_per_1m"),
                cached_input_per_1m=price.get("cached_input_per_1m"),
                cache_write_per_1m=price.get("cache_write_per_1m"),
            ),
            # 모델별 generation override. 배포마다 받는 파라미터가 달라서 필요하다.
            generation=generation.merged(spec.get("generation")),
        )
    if not models:
        raise ConfigError(f"{path}: models 가 비어 있음")

    options: dict[str, OptionConfig] = {}
    for key, spec in (raw.get("options") or {}).items():
        spec = spec or {}
        # 한 옵션이 여러 모델을 쓸 수 있다 (예: 무압축 기준선을 대상 모델 2종에서 잰다).
        # `models:` 목록과 `model:` 단수를 둘 다 받되 하나만 쓰게 한다.
        if "models" in spec and "model" in spec:
            raise ConfigError(f"options.{key}: model 과 models 를 함께 쓸 수 없다")
        if "models" in spec:
            roles = spec.get("models") or []
            if not isinstance(roles, list) or not roles:
                raise ConfigError(f"options.{key}: models 는 비어 있지 않은 목록이어야 한다")
        else:
            roles = [_require(spec, "model", f"options.{key}")]
        unknown = [r for r in roles if r not in models]
        if unknown:
            raise ConfigError(
                f"options.{key}: 알 수 없는 model role {', '.join(map(repr, unknown))}"
            )
        if len(set(roles)) != len(roles):
            raise ConfigError(f"options.{key}: models 에 같은 role 이 중복됐다")
        prompt_protocol = str(spec.get("prompt_protocol") or DEFAULT_PROMPT_PROTOCOL).strip()
        if prompt_protocol not in PROMPT_PROTOCOLS:
            known = ", ".join(sorted(PROMPT_PROTOCOLS))
            raise ConfigError(
                f"options.{key}: 알 수 없는 prompt_protocol {prompt_protocol!r}. "
                f"허용: {known}"
            )
        options[key] = OptionConfig(
            key=key,
            label=spec.get("label") or key,
            models=tuple(models[r] for r in roles),
            compressor=spec.get("compressor") or "passthrough",
            prompt_protocol=prompt_protocol,
        )
    if not options:
        raise ConfigError(f"{path}: options 가 비어 있음")

    run_spec = raw.get("run") or {}
    billing_mode = str(run_spec.get("billing_mode") or BILLING_PAYGO).lower()
    if billing_mode not in BILLING_MODES:
        raise ConfigError(
            f"run.billing_mode: {billing_mode!r} 는 알 수 없는 값. "
            f"허용: {', '.join(BILLING_MODES)}"
        )
    harness = str(run_spec.get("harness") or HARNESS_DIRECT_SDK).strip()
    if not harness:
        raise ConfigError("run.harness: 빈 값 불가 (직접 호출이면 'none')")
    run = RunConfig(
        results_dir=Path(run_spec.get("results_dir") or "results"),
        raw_dir=Path(run_spec.get("raw_dir") or "results/raw"),
        repeats=int(run_spec.get("repeats") or 1),
        max_retries=int(run_spec.get("max_retries") or 0),
        timeout_s=float(run_spec.get("timeout_s") or 120),
        harness=harness,
        billing_mode=billing_mode,
    )

    tasks_spec = raw.get("tasks") or {}
    tasks = TasksConfig(
        fixtures_dir=Path(tasks_spec.get("fixtures_dir") or "data/public"),
        languages=tuple(tasks_spec.get("languages") or ("ko", "en")),
        require_judge=bool(tasks_spec.get("require_judge", True)),
    )

    return Config(
        path=path,
        run=run,
        providers=providers,
        models=models,
        options=options,
        tasks=tasks,
        generation=generation,
    )
