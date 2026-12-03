"""실행 엔진.

    python -m src.harness.runner --config config.yaml --option A --lang ko en

한 실행 = (task × option × lang × repeat) 한 셀 = JSONL 한 줄.
결과는 results/<run_id>.jsonl, 응답 전문은 results/raw/<run_id>/ (gitignore).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path

from ..compressors import get_compressor
from ..compressors import caveman as _caveman  # noqa: F401  레지스트리 등록용
from ..compressors import passthrough as _passthrough  # noqa: F401  레지스트리 등록용
from ..compressors import structural as _structural  # noqa: F401  레지스트리 등록용
from ..compressors.caveman import apply_prompt_protocol
from ..tasks import Task, load_tasks
from ..tasks.references import check as check_references
from .client import ChatClient, ProviderError
from .config import Config, ConfigError, ModelConfig, OptionConfig, load_config
from .pricing import cost_breakdown
from .record import (
    BILLING_MODES,
    MEASUREMENT_LIVE_API,
    MEASUREMENT_MOCK_WIRING,
    JsonlWriter,
    RunRecord,
    utc_now_iso,
)
from .tokenizer import byte_length, count_local
from .usage import NOT_REPORTED, read_usage


def make_run_id(config: Config, options: list[str], now: datetime) -> str:
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    digest = hashlib.sha1(
        f"{config.path}:{','.join(options)}".encode("utf-8")
    ).hexdigest()[:6]
    return f"{stamp}-{''.join(options)}-{digest}"


def task_total_tokens(
    attempt_log: list[dict] | None,
    turn_count: int = 1,
) -> dict | None:
    """태스크 하나가 실제로 청구시킨 토큰 합.

    보고 단위를 호출이 아니라 **태스크**로 올린다 (설계 문서 §5). 성공한 마지막
    호출의 usage 만 보면, 재시도로 나간 청구분과 멀티턴의 앞 턴 청구분이 결과에서
    사라진다. 압축이 행동 궤적을 바꿔 호출 수를 늘리는 경우가 바로 그 자리다
    (arXiv:2608.16370).

    **못 센 호출을 추정하지 않는다.** 실패한 시도는 대부분 usage 가 안 실려 오는데,
    그걸 0으로 적으면 "안 썼다"가 되어 버린다. 합산에서 빼고 ``unmetered_calls`` 로
    몇 건을 못 셌는지만 남긴다 — cache 미보고를 `not_reported` 로 두는 것과 같은 원칙.
    """
    if not attempt_log:
        return None

    input_sum = output_sum = 0
    metered = 0
    for entry in attempt_log:
        view = read_usage(entry.get("usage"))
        if not view.is_complete:
            continue
        input_sum += view.input_tokens or 0
        output_sum += view.output_tokens or 0
        metered += 1

    calls = len(attempt_log)
    return {
        "input": input_sum,
        "output": output_sum,
        "calls": calls,                       # 이 태스크가 프로바이더를 부른 총 횟수
        "metered_calls": metered,             # 그중 usage 를 실제로 본 횟수
        "unmetered_calls": calls - metered,   # 나머지. 청구됐을 수 있지만 관측 못 했다
        "turn_count": turn_count,
    }


def run_one(
    task: Task,
    option: OptionConfig,
    model: ModelConfig,
    config: Config,
    client: ChatClient,
    run_id: str,
    run_ts: str,
    raw_dir: Path | None,
    repeat_index: int,
) -> RunRecord:
    compressor = get_compressor(option.compressor)
    generation = model.generation

    # 전체 소요 시간은 압축과 재시도를 포함한다 (설계 문서 §5). 압축을 빼고 재면
    # "압축해서 토큰은 줄었는데 그만큼 느려졌다"가 결과에서 사라진다.
    started = time.perf_counter()

    originals = task.original_tool_texts()
    results = [
        compressor.compress(text, kind=src.kind)
        for text, src in zip(originals, task.tool_outputs)
    ]
    compressed_texts = [r.text for r in results]

    _, protocol_meta = apply_prompt_protocol(task.system, task.lang, option.prompt_protocol)
    messages = task.build_messages(compressed_texts, prompt_protocol=option.prompt_protocol)
    prompt_text = "\n".join(m["content"] for m in messages)
    bytes_in = byte_length(prompt_text)
    compress_ms = (time.perf_counter() - started) * 1000

    measurement_mode = (
        MEASUREMENT_MOCK_WIRING
        if model.provider.type == "mock"
        else MEASUREMENT_LIVE_API
    )

    original_tool_bytes = sum(byte_length(t) for t in originals)
    compressed_tool_bytes = sum(byte_length(t) for t in compressed_texts)
    compression = {
        "compressor": compressor.name,
        "segments": len(task.tool_outputs),
        "tool_output_bytes_original": original_tool_bytes,
        "tool_output_bytes_compressed": compressed_tool_bytes,
        "tool_output_byte_saving_rate": (
            None if original_tool_bytes == 0
            else round(1.0 - compressed_tool_bytes / original_tool_bytes, 6)
        ),
        # 압축에 든 CPU 시간. 절감이 지연으로 상쇄되는지 보려면 따로 남아 있어야 한다.
        "compress_ms": round(compress_ms, 3),
        "detail": [r.detail for r in results],
    }

    # 참조 쌍 축. **판정과 섞지 않는다** — passed 에 손대지 않고 별도 필드로만 남긴다.
    # 끊긴 참조가 늘 오답이 되지는 않지만, 압축률을 더 올리면 터질 지점을 미리 보여주는
    # 선행 지표다. 통과율에 섞으면 그 신호가 사라진다 (src/tasks/references.py).
    reference_integrity = check_references(task.reference_pairs, compressed_texts)

    base = dict(
        run_id=run_id,
        run_ts=run_ts,
        task_id=task.task_id,
        option=option.key,
        lang=task.lang,
        model=model.name,
        tokenizer=model.tokenizer.label,
        bytes_in=bytes_in,
        task_family=task.family,
        provider=model.provider.key,
        option_label=option.label,
        local_token_estimate=count_local(model.tokenizer.local_estimator, prompt_text),
        compression=compression,
        reference_integrity=reference_integrity,
        measurement_mode=measurement_mode,
        prompt_protocol=option.prompt_protocol,
        protocol_system_delta_bytes=int(protocol_meta["system_delta_bytes"]),
        # 재현에 필요하다. 어떤 배포는 temperature 0을 거부해서 옵션별로 값이 다르다.
        generation=generation.as_payload(),
        # 실행 조건. 하네스와 과금 방식은 config(또는 CLI)에서, 턴 수는 이 실행이
        # 모델을 몇 번 불렀는지에서 온다. 단발 호출 경로라 여기서는 항상 1이다.
        harness=config.run.harness,
        turn_count=1,
        billing_mode=config.run.billing_mode,
    )

    try:
        response = client.complete(model, messages, generation)
    except ProviderError as exc:
        # 실패로 끝난 실행도 청구는 났을 수 있다. 시도 기록을 예외에서 받아 그대로 남긴다.
        failed_log = getattr(exc, "attempt_log", None) or []
        return RunRecord(
            **base,
            billable_input_tokens=None,
            billable_output_tokens=None,
            cached_tokens=None,
            cached_tokens_source=NOT_REPORTED,
            passed=None,
            latency_ms=None,
            total_ms=round((time.perf_counter() - started) * 1000, 3),
            est_cost_usd=None,
            attempts=len(failed_log) or None,
            attempt_log=failed_log or None,
            task_total_tokens=task_total_tokens(failed_log, turn_count=1),
            raw_usage=None,
            error=f"provider_error: {exc}",
        )
    total_ms = (time.perf_counter() - started) * 1000

    usage = read_usage(response.raw_usage)
    verdict = task.judge.judge(response.text, task)
    # 캐시 쓰기 토큰은 할증 단가를 받는다. 넘기지 않으면 냉 호출 비용이 과소 계상된다.
    costs = cost_breakdown(
        model.pricing,
        usage.input_tokens,
        usage.output_tokens,
        usage.cached_tokens,
        usage.cache_write_tokens,
    )

    # 출력 상한에 걸려 본문이 비었으면 그건 품질 측정이 아니다. 추론 토큰만으로
    # max_tokens 를 다 쓰면 judge 는 무조건 fail 을 내는데, 그 fail 을 통과율에
    # 넣으면 "압축했더니 품질이 떨어졌다"와 구분되지 않는다. 집계에서 뺀다.
    invalid: str | None = None
    if not response.text.strip() and response.finish_reason == "length":
        invalid = "empty_output: finish_reason=length (출력 토큰 상한)"
    elif not usage.is_complete:
        invalid = "usage_not_reported"

    raw_ref = None
    if raw_dir is not None:
        raw_dir.mkdir(parents=True, exist_ok=True)
        # 모델 role 이 들어가야 한다. 한 옵션이 모델 2종을 돌면 나머지가 같아서
        # 파일명이 겹치고, 뒤 모델의 응답이 앞 모델 것을 덮어쓴다.
        raw_name = (
            f"{task.task_id}__{option.key}__{model.role}__{task.lang}__{repeat_index}.json"
        )
        (raw_dir / raw_name).write_text(
            json.dumps(
                {"request_messages": messages, "response": response.raw_response},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        raw_ref = f"{raw_dir.name}/{raw_name}"

    return RunRecord(
        **base,
        billable_input_tokens=usage.input_tokens,
        billable_output_tokens=usage.output_tokens,
        cached_tokens=usage.cached_tokens,
        cached_tokens_source=usage.cached_source,
        cache_write_tokens=usage.cache_write_tokens,
        input_tokens_is_raw=usage.input_is_total,
        passed=verdict.passed,
        latency_ms=round(response.latency_ms, 3),
        total_ms=round(total_ms, 3),
        est_cost_usd=None if costs is None else costs.total_usd,
        cost_breakdown=None if costs is None else asdict(costs),
        attempts=response.attempts,
        attempt_log=response.attempt_log or None,
        task_total_tokens=task_total_tokens(response.attempt_log, turn_count=1),
        bytes_out=byte_length(response.text),
        finish_reason=response.finish_reason,
        judge={"name": task.judge.name, **verdict.detail},
        raw_usage=response.raw_usage,
        raw_ref=raw_ref,
        error=invalid,
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m src.harness.runner",
        description="billable token 기준 압축 효과 측정 실행기",
    )
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--option", nargs="+", default=["A"],
                   help="config.yaml 의 options 키 (A=무압축 기준선, B=도구 출력 압축, "
                        "C=저비용 모델 대조, D=B와 C 병행, B_level1~B_level6=구조 압축 강도 축, "
                        "E_caveman_*=전보체 입력·출력 프로토콜). 하나 이상 지정")
    p.add_argument("--lang", nargs="+", default=None, help="기본값은 config.tasks.languages")
    p.add_argument("--model", nargs="+", default=None, dest="model_roles",
                   help="config.models 의 role 이름(primary/target/cheap/...)으로 "
                        "옵션이 쓰는 모델을 좁힌다. 모델 2종을 도는 옵션을 한 종씩 "
                        "나눠 돌릴 때 쓴다 — 액세스 토큰 수명이 한 시간이라 긴 실행은 "
                        "쪼개는 편이 안전하다")
    p.add_argument("--family", nargs="+", default=None)
    p.add_argument("--task", nargs="+", default=None, dest="task_ids")
    p.add_argument("--repeats", type=int, default=None)
    p.add_argument("--harness", default=None,
                   help="실행 하네스 이름. 기본값은 config.run.harness "
                        "('none' = OpenAI 호환 엔드포인트 직접 호출)")
    p.add_argument("--billing-mode", default=None, choices=list(BILLING_MODES),
                   help="과금 방식. 기본값은 config.run.billing_mode")
    p.add_argument("--out", default=None, help="결과 JSONL 경로 (기본: results/<run_id>.jsonl)")
    p.add_argument("--no-raw", action="store_true", help="응답 전문을 저장하지 않는다")
    p.add_argument("--list-tasks", action="store_true", help="로드되는 태스크만 출력하고 종료")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"[config] {exc}", file=sys.stderr)
        return 2

    # 실행 조건 override. 레코드에 그대로 실리는 값이라 CLI 로 바꿀 수 있어야 한다
    # (같은 config 로 하네스만 바꿔 돌리는 비교가 있다).
    if args.harness or args.billing_mode:
        config = replace(
            config,
            run=replace(
                config.run,
                harness=args.harness or config.run.harness,
                billing_mode=args.billing_mode or config.run.billing_mode,
            ),
        )

    languages = args.lang or list(config.tasks.languages)
    report = load_tasks(
        config.tasks.fixtures_dir,
        languages=languages,
        families=args.family,
        task_ids=args.task_ids,
        require_judge=config.tasks.require_judge,
    )
    print(report.summary(), file=sys.stderr)

    if args.list_tasks:
        for task in report.tasks:
            print(f"{task.task_id}\t{task.family}\t{task.lang}\t{task.judge.name}")
        return 0

    if not report.tasks:
        print("[run] 실행할 태스크 없음", file=sys.stderr)
        return 1

    try:
        options = [config.option(key) for key in args.option]
    except ConfigError as exc:
        print(f"[config] {exc}", file=sys.stderr)
        return 2

    if args.model_roles:
        wanted = set(args.model_roles)
        unknown = wanted - set(config.models)
        if unknown:
            print(
                f"[config] 알 수 없는 model role: {', '.join(sorted(unknown))} "
                f"(있는 것: {', '.join(sorted(config.models))})",
                file=sys.stderr,
            )
            return 2
        options = [
            replace(opt, models=tuple(m for m in opt.models if m.role in wanted))
            for opt in options
        ]
        empty = [opt.key for opt in options if not opt.models]
        if empty:
            print(
                f"[config] 옵션 {', '.join(empty)} 에는 지정한 model role 이 없다. "
                "옵션이 실제로 쓰는 모델만 고를 수 있다.",
                file=sys.stderr,
            )
            return 2

    now = datetime.now(timezone.utc)
    run_id = make_run_id(config, args.option, now)
    run_ts = utc_now_iso()
    repeats = args.repeats or config.run.repeats

    out_path = Path(args.out) if args.out else config.run.results_dir / f"{run_id}.jsonl"
    raw_dir = None if args.no_raw else config.run.raw_dir / run_id

    clients = {
        key: ChatClient(provider, config.run.timeout_s, config.run.max_retries)
        for key, provider in config.providers.items()
    }

    written = usable = 0
    with JsonlWriter(out_path) as writer:
        for option in options:
            for model in option.models:
                client = clients[model.provider.key]
                for task in report.tasks:
                    for i in range(repeats):
                        record = run_one(
                            task, option, model, config, client,
                            run_id, run_ts, raw_dir, i,
                        )
                        writer.write(record)
                        written += 1
                        usable += int(record.is_usable)
                        status = "ok" if record.is_usable else (record.error or "unusable")
                        print(
                            f"  {option.key} {model.role} {task.lang} {task.task_id} "
                            f"in={record.billable_input_tokens} out={record.billable_output_tokens} "
                            f"bytes={record.bytes_in} pass={record.passed} [{status}]",
                            file=sys.stderr,
                        )

    print(
        f"\n[run] {run_id}: {written}건 기록, 집계 가능 {usable}건 → {out_path}\n"
        f"[run] 실행 조건 — harness={config.run.harness} "
        f"billing_mode={config.run.billing_mode}",
        file=sys.stderr,
    )
    if usable < written:
        print("[run] 집계 불가 레코드가 있다. error 필드를 확인할 것.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
