"""fixture 로더.

fixture는 `data/public/**/*.json`. 형식은 data/public/README.md 참조.
판정기를 만들 수 없는 fixture는 **조용히 건너뛰지 않고** 사유와 함께 보고한다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .base import Task, ToolOutput
from .judges import JudgeSpecError, build_judge
from .references import parse_pairs, validate_pairs

_REQUIRED = ("task_id", "family", "lang", "system", "instruction")


@dataclass
class LoadReport:
    tasks: list[Task]
    skipped: list[tuple[str, str]]      # (경로, 사유)

    def summary(self) -> str:
        lines = [f"로드 {len(self.tasks)}건, 건너뜀 {len(self.skipped)}건"]
        lines += [f"  - skip {path}: {reason}" for path, reason in self.skipped]
        return "\n".join(lines)


def _parse(data: dict[str, Any], require_judge: bool) -> tuple[Task | None, str | None]:
    missing = [k for k in _REQUIRED if not data.get(k)]
    if missing:
        return None, f"필수 필드 누락: {', '.join(missing)}"

    judge = build_judge(data.get("judge"))
    if judge is None:
        if require_judge:
            # CLAUDE.md 절대 규칙: 판정기 없는 태스크는 결과에 넣지 않는다.
            return None, "판정기 없음/스펙 불명 (require_judge=true)"
        return None, "판정기 없음"

    tool_outputs = tuple(
        ToolOutput(
            label=item.get("label") or f"tool_{i}",
            kind=item.get("kind") or "text",
            content=item.get("content") or "",
        )
        for i, item in enumerate(data.get("tool_outputs") or [])
    )

    try:
        pairs = parse_pairs(data.get("reference_pairs"))
    except ValueError as exc:
        return None, f"참조 쌍 선언이 잘못됐다: {exc}"

    task = Task(
        task_id=data["task_id"],
        family=data["family"],
        lang=data["lang"],
        system=data["system"],
        instruction=data["instruction"],
        tool_outputs=tool_outputs,
        judge=judge,
        source=data.get("source") or {},
        meta=data.get("meta") or {},
        reference_pairs=pairs,
    )

    # 선언한 참조 쌍이 **압축 전 원문에** 실제로 있어야 한다. 없으면 그 쌍은 압축과
    # 무관하게 늘 「사라졌다」로 찍히고, 그건 압축기가 아니라 fixture 를 재는 것이다.
    if pairs:
        problems = validate_pairs(pairs, task.original_tool_texts())
        if problems:
            return None, "; ".join(problems)

    # 판정기가 이 fixture 에서 성립하는지 스스로 말할 수 있으면 지금 묻는다.
    # 위치 판정기는 허용 오차 창이 겹치는 fixture 에서 「가장 가까운 지점이
    # 가져간다」 규칙이 무너지므로 여기서 걸러야 한다 — 실행 뒤에 알면 늦다.
    check = getattr(judge, "validate", None)
    if callable(check):
        problems = check(task)
        if problems:
            return None, f"판정기가 이 fixture 에서 성립하지 않음: {'; '.join(problems)}"

    return task, None


def load_tasks(
    fixtures_dir: str | Path,
    languages: Iterable[str] | None = None,
    families: Iterable[str] | None = None,
    task_ids: Iterable[str] | None = None,
    require_judge: bool = True,
) -> LoadReport:
    root = Path(fixtures_dir)
    lang_filter = set(languages) if languages else None
    family_filter = set(families) if families else None
    id_filter = set(task_ids) if task_ids else None

    tasks: list[Task] = []
    skipped: list[tuple[str, str]] = []

    if not root.exists():
        return LoadReport(tasks, [(str(root), "fixtures 디렉터리 없음")])

    for path in sorted(root.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            skipped.append((str(path), f"JSON 파싱 실패: {exc}"))
            continue
        if not isinstance(data, dict):
            skipped.append((str(path), "최상위가 객체가 아님"))
            continue

        try:
            task, reason = _parse(data, require_judge)
        except JudgeSpecError as exc:
            skipped.append((str(path), str(exc)))
            continue
        if task is None:
            skipped.append((str(path), reason or "알 수 없음"))
            continue

        if lang_filter and task.lang not in lang_filter:
            continue
        if family_filter and task.family not in family_filter:
            continue
        if id_filter and task.task_id not in id_filter:
            continue
        tasks.append(task)

    return LoadReport(tasks, skipped)
