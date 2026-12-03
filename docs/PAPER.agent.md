# PAPER.agent.md — machine-readable edition

<!--
  이 파일은 docs/PAPER.md 의 파생물이다. 사람이 읽는 산문판이 정본이고,
  이 파일은 에이전트가 파싱해 쓰기 위한 판이다.

  작성 규칙 (docs/BRIEFING.agent.md · docs/TOOL-GUIDE.agent.md 와 같다):
  - 한국어 윤문 대상이 아니다. 문장을 다듬지 않는다.
  - 모든 사실 항목은 `key: value` 또는 표의 한 칸에 들어간다. 서술로만 존재하는 사실을 두지 않는다.
  - 수치는 조건(model / tokenizer / run_date / n / reporting_tier)과 같은 기록 안에 있다. 떼어 놓지 않는다.
  - 인용 금지 항목은 DO-NOT-CITE 블록에 기계 판독 가능한 형태로 명시한다.
  - 절 식별자 P1..P4 는 PAPER.md 의 본문 절 §1..§4 와 1:1 대응한다.
    PF.1..PF.4 는 사람 판이 부록 F 로 옮긴 배경 절 §F.1..§F.4 와 1:1 대응한다.
    2026-09-03 재번호다 — 옛 P5..P8 이 P1..P4 가 되고 옛 P1..P4 가 PF.1..PF.4 가 됐다.
    값은 하나도 바뀌지 않았고 식별자만 옮겼다.
    이 판의 블록 순서는 그대로 두었다. 기계가 읽는 판이라 순서가 아니라 식별자로 찾는다.
    P0 은 이 판에만 있다 (human_counterpart: none) — 사람 판의 「읽는 법」과 겹치지만
    거기 없는 인용 규칙과 DO-NOT-CITE 를 담는다.
    PA..PE 는 사람 판의 부록 A~E 에 1:1 대응한다.
  - 이 문서는 **1차 자료가 아니다.** 모든 수치의 출처는 BRIEFING(두 판) ·
    TOOL-GUIDE(두 판) · results/ 이고, 각 기록에 `source:` 로 적는다.
    여기서 새로 잰 값은 하나도 없다. 새로 **계산한** 값은 P3 뿐이고 `derived: true` 로 표시한다.
-->

```yaml
document:
  id: korean-token-compression-benchmark/paper/v1
  title: "토큰 압축은 청구서를 얼마나 줄이는가 — 조사·실험·해석 종합"
  status: shared                    # 9/4 공유본. 확정 결과 아님
  human_edition: docs/PAPER.md      # 정본. 이 파일은 파생물
  edition: machine-readable
  prose_polish: not_applicable      # 이 판은 윤문 대상이 아니다
  human_edition_prose_polish: pending  # 산문판은 오케스트레이션 세션이 윤문한다
  written: 2026-08-29
  updated: 2026-09-03                 # 압축 강도 축(P1.10·PA.8) 반영, 용어 정비
  revised: 2026-08-30
  previous_revised: 2026-08-29
  revision_note: |
    판정 기준을 고쳐 같은 응답을 다시 채점하고, 저비용 모델을 새 기준으로 한 번 더
    불렀으며, 정의–사용 쌍 소실 축의 첫 실측을 넣었다. 새로 들어간 곳은
    P1.5 · P2.3 · P4 · PA.5 · PA.6 이다.
    **이미 실은 수치는 고치지 않았다** — 새 판정 기준으로 잰 값은 PA.5 에 따로 적고,
    같은 축의 두 값은 judge 이름으로 구분한다 (R11, R12).

    같은 날 이어서 **세 번째 과제 계열(테스트 생성)과 실행 기반 판정기**를 넣고,
    그 실행에서 **압축이 프롬프트 캐시를 끈 것**을 처음 관측했다. 새로 들어간 곳은
    PF.4.3 · P1.6 · P1.7 · P2.1 · P2.2 · P2.3 · P4 · PA.7 · PE 이다.
    기존 P1.6(도구 검증)은 **P1.8 로 번호가 밀렸다** — 사람 판의 절 번호와 1:1 을
    유지하기 위해서다. 이 판에서 그 절을 가리키던 자리는 P0 의 DO-NOT-CITE 한 곳뿐이고
    함께 고쳤다.

    같은 날 마지막으로 **같은 조건 6회 실행(972건)으로 재실행 흔들림 폭을 쟀다.**
    새 절은 **P1.9** 이고, 함께 고친 곳은 P0.DO-NOT-CITE · P1.5.2 · P2.1 · P2.3 ·
    P4.1 · P4.2 · PE 다. **여기서 번호를 밀지 않았다** — P1.9 는 P1.8 뒤에 붙었고
    P2.1 에 M5, P4.1 에 W7 이 추가됐을 뿐이다.
    이 실행으로 **통과 1건당 비용이 「인용 불가」에서 「같은 모델 안에서는 인용 가능」**
    으로 바뀌었다(P1.9.paired_same_model_comparison). 모델을 가로지르는 통과율은
    그대로 인용하지 않는다.

    2026-08-30 에 **압축 강도 무압축·1~6단계 실행**을 넣었다. 새 절은 **P1.10** 이고,
    함께 고친 곳은 P0.DO-NOT-CITE · P-SUMMARY · P4.1 · P4.2 · PA.8 · PE 다.
    주 실행 252건과 경계 구간 288건을 합쳐 540건이며, 강도별 청구 토큰 압축비·캐시
    손익·통과율·통과 1건당 비용·정의–사용 쌍을 같은 기록에 두었다.
    모델이 다른 배포 사이의 통과율은 계속 인용하지 않는다.
  audience: "비전문가 포함 상위 보고 라인. 합격 기준 = 토큰 압축을 모르는 사람이 처음 읽어도 끝까지 따라온다"
  primary_sources:                  # 이 문서가 새로 잰 값은 없다
    - docs/BRIEFING.md              # 1차 공유 문서 (2026-08-27)
    - docs/BRIEFING.agent.md
    - docs/TOOL-GUIDE.md            # 도구 사용 안내서 (2026-08-28, 여덟 도구)
    - docs/TOOL-GUIDE.agent.md
    - docs/RESEARCH.md              # 조사 지도 + 전문 확인 기록
    - results/20260827-baseline-A-target.jsonl
    - results/20260827-compress-B-target.jsonl
    - results/20260827-cheap-model-control-C.md
    - results/20260828-tool-guide-verification.md
    - results/20260828-discovery-tools-verification.md
    - results/20260829-judge-v2-rescore.md               # 2026-08-29 추가
    - results/20260829-cheap-model-control-C-judge-v2.md # 2026-08-29 추가
    - results/20260829-reference-pair-axis.md            # 2026-08-29 추가
    - results/20260829-test-generation-ABC.md            # 2026-08-29 추가. 세 번째 과제 계열 + 캐시
    - results/20260829-rerun-variance.md                 # 2026-08-29 추가. 같은 조건 6회 972건
    - results/20260830-compression-ratio-sweep.md        # 2026-08-30 추가. 무압축·1~6단계 540건
  generated_table_sources:
    # 사람이 쓴 분석 문서가 아니라 집계기가 찍어 낸 표다. 위 문서들이 이 표를 인용한다.
    - path: results/20260829-rerun-variance-tables.md
      generated_by: "python3 -m src.report.variance results/20260829-variance-run{1..6}.jsonl"
      cited_by: results/20260829-rerun-variance.md
  source_availability:
    # 공개 배포는 이 저장소를 공개로 돌리는 방식이 아니라 별도 저장소로 내보내는
    # 한 방향 릴리스이고, 나갈 파일은 scripts/release-public.sh 의 allowlist 가 정한다.
    # 위 primary_sources 의 경로 중 상당수는 그 목록에 없다 — 공개판에서 그 경로를
    # 따라가면 아무것도 없다. 경로는 출처가 실제로 어디인지를 적은 것이므로 지우지 않고,
    # 대신 어느 쪽인지를 여기 적는다. 사람 판은 같은 것을 P4.3 의 「어디에」 열로 적는다.
    shipped_with_public_release: [docs/RESEARCH.md, docs/MEASUREMENT.md, docs/PAPER.md, docs/PAPER.agent.md]
    work_repository_only: [docs/BRIEFING.md, docs/BRIEFING.agent.md, docs/TOOL-GUIDE.md,
                           docs/TOOL-GUIDE.agent.md, docs/METHODOLOGY.md, results/, tests/, tools/]
    how_to_refer_in_public_text: "작업 저장소 기록"
  newly_derived_in_this_document:
    - id: P3
      what: billing_mode_ceiling_calculation
      derived: true
      measured: false
      inputs_from: [results/20260827-baseline-A-target.jsonl, results/20260827-compress-B-target.jsonl]
  scope:
    included: [what_is_token_compression, tool_characteristics, literature_characteristics,
               experiment_design, experiment_results, constraints,
               billing_mode_expected_effect_definition, work_in_progress,
               judge_criteria_hardening, reference_pair_integrity_axis,
               execution_based_judging, cache_effect_two_task_families,
               rerun_variance_width, same_model_cost_per_passed_task,
               compression_ratio_sweep, cache_breakeven_observation]
    excluded: [tool_ranking_verdict, savings_promise, statistical_significance_claim,
               cross_model_pass_rate, total_cost_saving_rate,
               provisioned_throughput_measurement, judge_hardening_effect_size,
               dangling_rate_alone, compression_damage_to_pass_rate_link,
               cache_effect_generalization, cache_prefix_break_rewrite_cost,
               exact_cache_breakeven_compression_ratio, cross_day_variance]
    excluded_note: |
      `cache_effect_measurement` 가 2026-08-29 에 이 목록에서 빠졌다 — 과제 한 계열에서
      실제로 쟀기 때문이다(P1.7). 대신 두 항목이 들어왔다. `cache_effect_generalization`
      은 그 값을 다른 작업 종류로 옮기는 것이고(호출 방식이 캐시에 유리했고 배포마다 보고
      방식이 다르다), `cache_prefix_break_rewrite_cost` 는 원래 가설이었던 접두사 불일치
      쪽으로 **아직 관측되지 않았다.**

      같은 날 6회 실행으로 `repeat_measurement` 가 included 로 옮겨 왔고(`rerun_variance_width`),
      `cost_per_passed_task` 가 조건부로 열렸다(`same_model_cost_per_passed_task`).
      대신 `cross_day_variance` 가 새로 들어왔다 — 여섯 실행이 56분 안에 몰려 있어
      날짜를 건너뛴 흔들림은 이 표본에 없다(P1.9.what_these_six_runs_cannot_answer).
      **`judge_hardening_effect_size` 는 반복 측정을 하고도 excluded 로 남는다** —
      6회는 전부 judge v2 로 돌린 실행이라 판정 기준의 효과를 격리하지 않는다.

      2026-08-30 에 `compression_ratio_sweep` 가 included 로 옮겨 왔다(P1.10, PA.8).
      여섯 강도에서 캐시 손익이 뒤집히는 구간은 관측했지만 4단계 1.61배와 5단계
      3.46배 사이에 중간 눈금이 없어 `exact_cache_breakeven_compression_ratio` 는
      excluded 로 남는다. `compression_damage_to_pass_rate_link` 도 그대로다 —
      정의–사용 쌍의 끊김이 최대인 강도와 통과율 최저 강도는 겹치지만, 6단계에서는
      끊김이 0 으로 내려가면서 통과율이 올라 선행 지표로 서지 못했다.
    excluded_note_statistical_significance: |
      `statistical_significance_claim` 이 excluded 로 남는 범위를 좁혀 적는다.
      **P1.9 의 맞댐 네 줄에는 95% 구간이 붙어 있다**(같은 `run_id` 안에서 뺀 뒤 자유도
      5 의 t 분포, K=6). 그 구간은 **이 fixture 셋을 이 배포로 이 시간대에 돌렸을 때
      두 옵션의 차이**에 대한 것이고, 그 범위 안에서는 인용한다.
      excluded 인 것은 그 바깥이다 — 절감률의 크기를 작업 종류 일반으로 옮기는 주장,
      과제 계열이나 언어를 가로질러 합친 유의성, 그리고 폭이 0 인 15칸을 「차이가 없다」로
      읽는 것. 폭 0 은 「이 표본에서 안 갈렸다」이지 「갈릴 수 없다」가 아니다.

  claim_level: "direction and reproducibility, not magnitude"
  single_run_disclaimer: |
    본 실측은 단일 실행 기준이며(model / tokenizer / run_date 명시), 반복 측정과 편차는
    차기 공유에 포함한다. 이 문장은 산출물에서 빼지 않는다.
  single_run_disclaimer_now_observed:     # 2026-08-29. 예고가 아니라 관측이다
    what: "같은 모델을 같은 판정기로 하루 뒤 다시 부른 통과율이 17/36 -> 16/36"
    task_level_max_swing: "3/3 -> 1/3"
    input_side_stable: true
    input_tokens_both_runs: 26547
    output_tokens: "6315 -> 6467"
    reading: "이 표본에서 3점 안팎의 통과율 차이는 조건 차이로 읽을 수 없다"
    ref: [P1.5, PA.5]
  single_run_disclaimer_now_measured:     # 2026-08-29. 위가 「흔들린다」이고 여기가 「얼마나」다
    design: "같은 명령 6회 × 실행당 162건 = 972건. 56분 안. 호출 오류 0건"
    cells_flat_across_all_six: "18칸 중 15칸"
    moving_cells_half_width_95: "±3.5 ~ ±6.9퍼센트포인트"
    pooled_by_language_half_width_95: {cheap_en: 2.9, cheap_ko: 1.8}   # 위치 판정 두 계열 합침
    reps_needed:
      to_half_width_5pp: "9 ~ 35"
      to_half_width_10pp: "3 ~ 9"
    variance_is: call_level_randomness   # 관측÷기대 = 0.85 · 0.97 · 1.03
    therefore: "반복을 늘리면 좁아진다. 실행 단위 요인이었다면 조건을 통제해야 했다"
    bias_caveat: "기대 폭의 통과 확률을 같은 데이터에서 뽑았다. 1 을 조금 넘는 것을 실행 단위 요인의 근거로 읽지 않는다"
    determinism: false                    # temperature=0.0 + seed 를 넣고도
    still_unmeasured: cross_day_variance  # 여섯 실행이 한 시간 안에 몰려 있다
    unblocked: same_model_cost_per_passed_task
    did_not_unblock: cross_model_pass_rate
    ref: P1.9
```

```yaml
figures:
  # 사람 판(docs/PAPER.md)에 실린 그림의 목록이다. **이 판은 그림을 싣지 않는다** —
  # 이 판의 인용 대상은 그림이 아니라 아래 `source_record` 가 가리키는 표다.
  # 그림은 그 표를 사람이 보게 그린 것이고, 표에 없는 값을 담지 않는다.
  # 그림의 모든 숫자가 사람 판 본문에 있는지는 tools/check-paper-figures.py 가 검사한다
  # (그림 참조의 대체 텍스트는 근거에서 제외 — 그림이 자기를 정당화하지 못하게).
  policy: "그림은 표를 대체하지 않는다. 인용은 표에서 한다"
  asset_dir: docs/assets/paper
  in_release_allowlist: true         # 2026-08-29 등재. scripts/release-public.sh 의 RELEASE_PATHS
  items:
    - id: figure-1
      file: figure-1-four-rulers.svg
      title: "같은 압축 한 번을, 네 가지 자로 잰 값"
      renders_in_human_edition: "docs/PAPER.md#한-장-요약"
      source_record: one_page_summary.figure     # id FIG1. 막대 네 개의 값이 거기 있다
      values_shown: [12.6, 15.7, 5.3, 2.0]
      derived: false                 # ③ 만 계산값. 그림 안에 그렇게 표시된다
      note: "③ 은 derived(P3.2). 그림에서 빗금으로 구분한다"
    - id: figure-2
      file: figure-2-provisioned-throughput-ceiling.svg
      title: "환산비가 정하는 용량 절감 상한"
      renders_in_human_edition: "docs/PAPER.md#73-예약-처리량에서의-상한--계약이-정하는-함수"
      source_record: P3.3_ptu_ceiling.table
      derived: true                  # 전체가 계산값. R8 적용
      cite_as: derived
      also_shows: P3.2_paygo_ceiling.ceiling_pct   # 가로 파선. 환산비와 무관한 상수
    - id: figure-3
      file: figure-3-korean-word-share-vs-gap.svg
      title: "한글 어절 비중과 괴리"
      renders_in_human_edition: "docs/PAPER.md#51-한국어와-영어를-맞대-본-기준선"
      source_record: P1.1_language_baseline.grouped
      derived: false
      interpolation: forbidden       # 두 점 사이는 재지 않았다. 선으로 잇지 않는다
    - id: figure-4
      file: figure-4-cost-per-passed-task.svg
      title: "통과 1건당 비용 — 세 옵션"
      renders_in_human_edition: "docs/PAPER.md#54-저비용-모델-대조"
      source_record: P1.4_cheap_model_control.table
      derived: false
      pass_rate_shown: true
      pass_rate_citable: false       # DO-NOT-CITE.items[cross_model_pass_rate_any]
```

---

## P0. 이 문서를 인용하는 에이전트를 위한 규칙

```yaml
citation_rules:
  - id: R1
    rule: "모든 비율은 model / tokenizer / run_date / sample_n 과 함께 인용한다"
    on_violation: "인용문이 틀린 말이 된다"
  - id: R2
    rule: "reporting_tier 를 함께 적는다 (1=bytes 또는 bytes/4 추정, 2=tool self-report, 3=API usage)"
    this_document_primary_tier: 3
  - id: R3
    rule: "tier 1 · tier 2 를 tier 3 의 대용으로 쓰지 않는다"
    max_observed_gap: "5.7x (tier2 44.2% vs tier3 7.8%)"
    source: docs/TOOL-GUIDE.agent.md#G0
  - id: R4
    rule: "tier 2 값을 도구끼리 가로로 비교하지 않는다. 단위 이름이 같을 뿐 자가 다르다"
    evidence: PF.2.1
  - id: R5
    rule: "preprint 인용에는 peer_review: none 과 확인 범위(abstract_only / full_text)를 함께 적는다"
  - id: R6
    rule: "도구 간 우열 판정을 인용하지 않는다. 이 문서에 그 판정이 없다"
    why: [cost_per_passed_task_not_computed_per_tool, different_target_workloads, one_or_two_paths_per_tool]
  - id: R7
    rule: "DO-NOT-CITE 목록의 항목은 값이 존재하더라도 인용하지 않는다"
  - id: R8
    rule: "P3 의 표는 derived 다. measured 로 옮겨 적지 않는다"
  - id: R9
    rule: "이 문서는 파생물이다. 1차 자료를 인용할 수 있으면 그쪽을 인용한다"
    primary_sources_listed_in: document.primary_sources
  - id: R10
    rule: "이 문서와 파생물은 비공개 컨텍스트에만 있는 고유명사를 담지 않는다"
    defined_in: [work_repository_policy]   # 작업 저장소 비공개 정책
    status: enforced
    scan: scripts/pre-release-scan.sh
    note: "이 규칙 문장 자체가 금칙어를 포함하면 점검에 걸린다 — 실제로 걸렸고 그래서 이렇게 적혀 있다"
  - id: R11
    rule: "이미 발표한 수치를 소급 수정하지 않는다. 판정 기준이 바뀌면 두 값을 병기한다"
    added: 2026-08-29
    old_values_stay_in: [P1.2, P1.4, PA.2, PA.3]
    new_values_live_in: PA.5
    why: "고쳐 덮으면 무엇을 예상했다가 무엇으로 바뀌었는지가 사라진다"
  - id: R12
    rule: "통과율에는 어느 판정기로 잰 값인지 함께 적는다"
    added: 2026-08-29
    judges:
      - {id: regex_all, what: "답 줄의 `파일:줄번호` 정확 일치", used_until: 2026-08-28}
      - {id: locations_v2, what: "경로 정확 일치 + 줄 허용 오차 ±2 + 어긋나면 근거 코드 인용 요구", used_from: 2026-08-29}
    note: "같은 응답이라도 두 판정기의 값은 다른 수다. 자를 안 적은 통과율은 R2 와 같은 이유로 인용할 수 없다"
  - id: R13
    rule: "정의–사용 쌍 축의 값을 통과율과 섞지 않는다"
    added: 2026-08-29
    why: "끊김이 곧 오답이 아니다. 모델이 사전 지식으로 메우는 경우가 있어 두 축을 합치면 둘 다 망가진다"
    ref: PA.6
  - id: R14
    rule: "캐시 관련 결과는 「압축은 캐시를 끄고, 끄면 손해가 날 수 있다」까지만 인용한다"
    added: 2026-08-29
    sayable: "압축은 캐시를 끄고, 끄면 손해가 날 수 있다"
    not_sayable: "압축은 손해다"
    why: "관측은 태스크 계열 하나·압축률 1지점이고, 캐시 적중이 반복 측정이라는 실험 설계에서 나왔다"
    bounded_by: P1.7.why_bounded_there    # 세 가지 이유
    updated_2026_08_30:
      measured_in: [test_generation_ABC, compression_sweep]
      task_families: 2
      conclusion_boundary_unchanged: true
      why: "두 실행 모두 같은 과제를 3회 연속 부르는 캐시에 유리한 방식이고, 다른 작업 종류로 옮길 근거가 없다"
      bounded_by: [P1.7.why_bounded_there, P1.10.limitations]
    ref: [P1.10, PA.8, P1.7, PA.7]
```

```yaml
DO-NOT-CITE:
  # docs/BRIEFING.agent.md · docs/TOOL-GUIDE.agent.md 의 목록을 상속한다.
  # 이 문서에서 특히 걸리는 것만 다시 적는다. 상속분이 여기 없다고 인용 가능해지지 않는다.
  inherits_from:
    - docs/BRIEFING.agent.md#DO-NOT-CITE
    - docs/TOOL-GUIDE.agent.md#DO-NOT-CITE
  items:
    - metric: total_cost_saving_rate
      observed_value: "-2.1%"
      reason: "출력 토큰 변동폭과 같은 크기이고, 출력 변동은 압축과 무관한 원인에서 온다"
      ref: [P1.3, PE]
      not_to_be_confused_with:
        metric: cost_per_passed_task
        observed_value: "ko -1.7% / en -2.5% (debugging)"
        citable: true

    - metric: code_review_pass_rate
      observed_value: "0/18 (A), 0/18 (B)"
      reason: "판정기가 file:line 정확 일치를 요구한다. 무압축에서도 0이라 구성을 구분하지 못한다"
      ref: [P1.2, P2.3]
      blocked_until: judge_criteria_hardening
      hardening_done: 2026-08-29                 # 그런데 풀리지 않았다
      after_judge_v2:
        rescored: "0/18 (A), 0/18 (B), 0/18 (C)"
        rerun_C: "1/18"
        moved: 0
      reason_was_wrong: |
        원인이 줄 어긋남이라고 적었는데 아니었다. 새 판정기로 재채점해도 0 그대로다.
        실패 54건 중 34건이 「정답 지점 두 곳 중 한 곳만 짚음」이고, 줄 번호는 맞게 적었다.
      revised_blocked_until: code_review_task_design_review   # P4.2 의 2번
      ref_new: [P1.5, PA.5]

    - metric: cross_model_pass_rate_any
      reason: "METHODOLOGY §9.3-12. 모델이 다른 옵션 사이의 통과율은 판정 기준 보강 전까지 인용하지 않는다"
      ref: P1.5
      blocked_until: judge_criteria_hardening
      hardening_done: 2026-08-29
      still_blocked: true
      why_still_blocked:
        - "재실행 흔들림(-1)이 판정 기준 보강의 효과(+3)와 같은 크기다"
        - "§9.3 의 9(관대함) · 11(판정기가 못 잡는 손상)은 손대지 않았다"
        - "코드 리뷰 계열은 원인이 달라 움직이지 않았다"
      revised_blocked_until: repeat_measurement_of_run_variance   # P4.2 의 1번
      repeat_measurement_done: 2026-08-29        # 그런데 이것으로도 풀리지 않았다
      still_blocked_after_repeat_measurement: true
      why_still_blocked_after:
        - "폭은 쟀다 (움직인 칸 ±3.5~6.9퍼센트포인트, 흔들림은 호출 단위). 36건 눈금의 3점은 8.3퍼센트포인트라 작은 차이는 여전히 조건 차이가 아니다"
        - "P2.3 의 J1(관대할 수 있음)과 J4(판정기가 못 잡는 손상)는 그대로다"
        - "코드 리뷰 계열은 원인이 달라 여섯 회차 모두 0/18 이다"
      what_opened_instead: cost_per_passed_task_same_model_only
      ref_new: [P1.5, P1.9, PA.5]

    - metric: judge_hardening_effect_size
      observed_value: "+3 (14/36 -> 17/36)"
      added: 2026-08-29
      reason: "이 표본의 값이다. 같은 조건에서 다시 재면 다른 값이 나온다는 것을 PA.5 의 ②->③ 이 보여준다"
      repeat_measurement_done_but_does_not_help:   # 2026-08-29 6회 실행 반영
        why: "6회는 전부 judge v2 로 돌린 실행이라 정확 일치 판정기와의 차이를 격리하지 않는다"
        what_it_did_give: "그 +3 을 대 볼 눈금 — 움직이는 칸의 95% 반폭이 ±3.5~6.9퍼센트포인트이고 36건 눈금에서 3점은 8.3퍼센트포인트다"
        still_do_not_cite: true
      ref: [P1.5, PA.5, P1.9]

    - metric: cost_per_passed_task_under_judge_v2
      observed_value: "$0.003063"
      added: 2026-08-29
      reason: "분모인 통과 수가 재실행에서 흔들리고, 코드 리뷰 계열이 거의 0이라 분모를 디버깅 계열이 혼자 만든다"
      also: "옛 실행의 통과 1건당 비용을 새 판정 기준으로 다시 계산하지 않는다 (R11)"
      ref: PA.5
      narrowed_2026_08_29:               # 폭을 재고 나서 조건부로 바뀌었다
        applies_to: "모델이 다른 옵션이 낀 값 · 코드 리뷰 계열"
        now_citable: cost_per_passed_task_same_model_only
        citable_rows: P1.9.paired_same_model_comparison.rows
        why_citable: "같은 모델 안의 A<->B 맞댐에서 분모가 여섯 회차 내내 고정인 조합이 있고, 그 칸에서는 지표가 분자만큼만 흔들린다"
        why_still_blocked_for_the_rest:
          cross_model: "분모인 통과율이 cross_model_pass_rate_any 에 걸려 있다"
          code_review: "여섯 회차 모두 통과 수가 0 이라 분모가 서지 않는다"
        this_value_stays_blocked: true   # $0.003063 은 저비용 모델 실행의 값이다
        ref: P1.9

    - metric: dangling_rate_alone
      added: 2026-08-29
      reason: "압축을 세게 하면 사용부까지 사라져 끊김이 0 으로 *내려간다.* 41.7% -> 8.3% -> 0.0% 인데 손상은 그 반대로 커진다"
      cite_instead: "네 상태(intact / dangling / use_lost / both_lost)를 함께 적는다"
      ref: PA.6

    - metric: compression_damage_to_pass_rate_link
      added: 2026-08-29
      reason: "아직 재지 않았다. 쌍 소실 축과 통과율을 같은 실행에서 함께 낸 기록이 없다 — 첫 실측은 모델을 부르지 않은 압축 전용 실행이다"
      updated_2026_08_29:
        same_run_record_now_exists: true
        where: [P1.6, PA.7]
        still_do_not_cite: true
        why: "그 압축률에서 끊김이 0 이었다. 0 이면 통과율과 대 볼 것이 없다"
        needs: compression_ratio_sweep
        reverse_case: "압축 조건에만 재현되는 실패가 하나 생겼지만(P1.9) 기제가 없고 성격도 다르다 — 결함을 못 잡은 것이 아니라 코드가 파싱되지 않은 것이다"
      updated_2026_08_30:
        same_run_with_nonzero_dangling: true
        where: [P1.10, PA.8]
        maximum_dangling_stage: 5
        lowest_pass_rate_stage: 5
        leading_indicator_supported: false
        why: "6단계에서 끊김은 0 이지만 통과율은 올라간다. 두 축이 같은 방향으로 움직이지 않는다"
        still_do_not_cite_as: "압축 손상과 통과율의 인과 관계"
      ref: [P2.3, PA.6, PA.7, P1.9, P1.10, PA.8]

    - metric: reference_pair_axis_as_tool_ranking
      added: 2026-08-29
      reason: "R6 와 같다. PA.6 의 독립 스코어링 체크포인트는 회의록으로 학습된 것이고 JSON·로그는 그 분포 밖이다. 고른 이유는 성능이 아니라 계열이다"
      ref: PA.6

    - metric: any_cache_related_result
      reason: "전 호출이 캐시가 걸리지 않은 호출이다(fixture 최대 1,003 토큰 < 캐시 최소 1,024). 도구별 캐시 상호작용 서술은 설계 판독이지 실측이 아니다"
      ref: [PF.4.3, P2.1]
      superseded_2026_08_29:             # 과제 한 계열에서 실제로 쟀다
        applies_to_runs: [baseline_A, compression_AB, cheap_model_C, tool_verification]
        no_longer_applies_to: [test_generation_ABC, rerun_variance_6x]
        what_is_citable_now: "P1.7 · P1.9 의 캐시 수치. 단 R14 의 경계 안에서만"
        what_remains_blocked:
          - cache_effect_generalization      # 다른 작업 종류로 옮기기
          - cache_prefix_break_rewrite_cost  # 원래 가설. 아직 관측되지 않았다
          - "두 배포의 캐시 수치를 나란히 놓은 비율 비교"
        ref: [P1.7, P1.9, PA.7]
      updated_2026_08_30:
        no_longer_applies_to: [compression_sweep]
        measured_task_families: 2
        what_is_citable_now: "P1.10 의 캐시 수치. R14 의 경계 안에서만"
        ref: [P1.10, PA.8]

    - metric: tool_ranking_verdict
      value: null
      reason: "R6"
      ref: PF.2

    - metric: savings_rate_at_other_compression_rates
      reason: "단일 압축률 1지점(약 1.19배)이던 상태는 끝났고 2026-08-30 에 무압축·1~6단계 값을 측정했다"
      superseded: true
      measured_at: [P1.10, PA.8]
      remaining_uncitable:
        metric: exact_cache_breakeven_compression_ratio
        observed_value: null
        reason: "4단계 1.61배와 5단계 3.46배 사이에 중간 눈금이 없어 정확한 위치를 모른다"
      ref: [P1.3, P1.10, P4.2, PA.8]

    - metric: korean_text_compression_rate_from_ko_fixtures
      reason: "압축 대상 구간의 한글 비중이 4.5~23.7%다. 줄인 것은 한국어 작업 종류이지 한국어 문장이 아니다"
      ref: P2.5
      extra: "한 도구에서는 줄일수록 한글 비중이 떨어졌다 (23.7% -> 4.0% -> 2.2%)"

    - metric: trs_aggressive_saving_rate
      observed_value: "Reduction: 100.0%"
      reason: "여섯 코드 구간이 0바이트가 된 것을 그렇게 보고했다. 원인은 우리 입력(`파일:줄번호:` 접두어)"
      what_is_citable_here: "그 경로에 출력 바닥값도 경고도 없다는 것"
      ref: PF.2.4

    - metric: llmzip_zero_savings_as_no_loss
      observed_value: "$0.000000"
      reason: "절감 계산이 max(0, original - compressed)라 음수를 낼 수 없다. 입력이 늘어난 호출에서도 0이 찍힌다"
      correct_reading: "0%는 「손해 없음」이 아니라 「모름」이다"
      ref: PE

    - metric: chop_word_count_as_token_count
      observed_value: 646
      actual_billing_proxy: 2176
      ratio: 3.37
      reason: "공백으로 끊은 낱말 수다. 단위를 「낱말」로 바꿔 적으면 인용할 수 있다"
      direction_flips: true
      ref: PF.2.1

    - metric: llmzip_threshold_lowered_savings_as_default_behavior
      reason: "우리가 설정을 바꾼 대조군의 값이다. 기본 설정에서는 0%"
      ref: PE

    - metric: trs_install_and_runtime_cost_as_distributed_binary
      reason: "배포본이 이 기기에서 실행되지 않아 소스에서 빌드했다. 파일 크기부터 다르다"
      ref: [P2.5, PE]

    - metric: chop_peak_memory_as_compression_cost
      observed_value: "9 MB"
      reason: "압축이 한 번도 일어나지 않은 프로세스의 값이다 (T35)"
      ref: PE

    - metric: provisioned_throughput_actual_gain
      reason: "P3.3 의 표는 계산이고 실측이 아니다. 우리 기록은 전부 billing_mode: paygo"
      ref: P3.4

    - metric: safety_net_behavior_any
      reason: "발화를 관측한 장치는 표시를 붙일 뿐 호출을 멈추지 않는다. 「경고했다」와 「막았다」를 구분한다 (docs/TOOL-GUIDE.agent.md R17)"
      scope_note: "G7 발화 봄 / G8 부재 확인 / G9 부분 발화"
      ref: P1.8

    - metric: cache_saving_or_loss_pct_transferred_to_other_workloads
      observed_value: "ko 입력 쪽 청구액 +21.0% / en -5.3%"
      reason: |
        이 값이 나온 실행의 호출 방식이 캐시에 유리하다 — 같은 과제를 연달아 세 번 부르므로
        첫 회차가 쓰고 나머지가 읽는다. 적중이 작업 종류의 성질이 아니라 실험 설계에서 나온다.
        배포마다 캐시 토큰을 보고하는 방식도 달라 나란히 놓고 비율로 비교할 수 없다.
      citable_as: "압축은 캐시를 끄고, 끄면 손해가 날 수 있다"
      not_citable_as: "압축은 손해다"
      ref: [P1.7, PA.7]
```

---

## P-SUMMARY. 한 장 요약

```yaml
one_page_summary:
  human_counterpart: "PAPER.md 「한 장 요약」"
  figure:
    id: FIG1
    title: "같은 압축 한 번을, 네 가지 자로 잰 값"
    ordering: "아래로 갈수록 청구서에 가깝다"
    conditions:
      model: gpt-5.4
      tokenizer: unverified
      run_date: 2026-08-27
      sample_n: "판정 대상 12 tasks x 3 repeats = 36 records"
      billing_mode: paygo
      cache: all_cold
    bars:
      - rank: 1
        label: "압축기가 지운 바이트"
        value_pct: 12.6
        reporting_tier: 1
        note: "압축 도구들이 흔히 「절감률」로 보고하는 값"
      - rank: 2
        label: "실제로 줄어든 청구 입력 토큰"
        value_pct: 15.7
        reporting_tier: 3
        note: "①보다 크다. 두 값은 같이 움직이지 않는다"
      - rank: 3
        label: "총 청구액이 줄어들 수 있는 최대치"
        value_pct: 5.3
        derived: true
        note: "입력이 청구액의 33.7%뿐이라서"
      - rank: 4
        label: "실제로 관측된 절감 (통과 1건당 비용)"
        value_pct: 2.0
        exact: "ko -1.7% / en -2.5%"
        note: "여기까지가 말할 수 있는 것"

  conclusions:
    - id: C1
      claim: "압축 도구가 보고하는 절감률과 청구서에 찍히는 절감률은 다른 값이고, 어느 쪽이 큰지도 상황마다 뒤집힌다"
      evidence:
        - {case: language_baseline, tier1: "x1.064", tier3: "x1.092", gap: "+2.6%", direction: "괴리가 손해"}
        - {case: compression_ab, tier1: "-12.6%", tier3: "-15.7%", gap: "+24.6%", direction: "괴리가 이득"}
      universality: "판정 대상 12개 과제 전부에서 tier3 절감률 > tier1 절감률"
      also_in: {case: test_generation, fixtures: 6, all_same_direction: true, gap_pp: "1.03~4.76"}
      ref: [P1.1, P1.2, PA.7]

    - id: C2
      claim: "「한국어는 몇 퍼센트 더 비싸다」 같은 하나의 수는 없다"
      evidence:
        - {doc_type: "실무형 혼합", korean_word_ratio: "37~40%", gap_pct: 2.6}
        - {doc_type: "한국어 산문", korean_word_ratio: "94.9%", gap_pct: 13.1}
      spread: "5x, 같은 모델 같은 실행 안에서"
      ref: P1.1

    - id: C3
      claim: "입력 토큰을 15.7% 줄여도 총 청구액은 최대 5.3%만 줄어든다"
      cause: "출력이 입력보다 6배 비싸 입력이 청구액의 33.7%뿐이다"
      not_caused_by: compressor_performance
      moved_by: "모델의 입출력 단가 비율"
      derived: true
      ref: [P1.3, P3.2]

    - id: C4
      claim: "같은 압축이 과금 방식에 따라 다른 값이 된다"
      paygo_ceiling_pct: 5.29
      ptu_ceiling_pct_range: "5.29 ~ 11.82 (환산비 w의 함수)"
      derived: true
      measured: false
      ref: P3

    - id: C5
      claim: "검증한 여덟 도구 중 청구서를 재는 도구가 하나도 없었다"
      ruler_shapes_observed: 5
      shapes_that_change_behavior: 2
      ref: [PF.2.1, PF.2.2]

    - id: C6
      claim: "압축이 프롬프트 캐시를 꺼서 토큰을 줄이고도 청구액이 오른 경우를 관측했다"
      added: 2026-08-29
      evidence:
        - {lang: ko, billable_input_token_change_pct: -21.5, input_side_cost_change_pct: 21.0, cache_read_tokens: "4096 -> 0"}
        - {lang: en, billable_input_token_change_pct: -23.4, input_side_cost_change_pct: -5.3, cache_read_tokens: "2048 -> 0"}
      cause: "캐시에서 읽던 토큰은 기본 입력가의 10분의 1로 청구되는데, 압축이 입력을 캐시 최소 조건(1,024 토큰) 아래로 내려 그 할인이 통째로 사라졌다"
      mechanism: below_cache_minimum       # H4 의 접두사 불일치가 아니다
      sayable: "압축은 캐시를 끄고, 끄면 손해가 날 수 있다"
      not_sayable: "압축은 손해다"
      scope: "과제 한 계열. 그 실행의 호출 방식이 캐시에 유리했다"
      conditions: {model: gpt-5.4, tokenizer: unverified, run_date: 2026-08-29,
                   sample_n: "6 tasks x 3 repeats x 2 options", billing_mode: paygo}
      ref: [P1.7, PA.7]

    - id: C7
      claim: "압축 강도를 더 올렸는데 캐시가 꺼져 입력 쪽 절감이 나빠지는 구간을 관측했다"
      evidence: {lang: ko, stages: "5 -> 6", compression_ratio: "3.29x -> 6.08x",
                 ratio_multiplier: 1.85, input_side_saving_pct: "-69.6 -> -66.0",
                 change_pp: 3.6, required_ratio: 6.81, actual_ratio: 6.08}
      conditions: {models: [gpt-5-6-sol, gpt-5.4], tokenizer: unverified,
                   run_date: 2026-08-30, sample_n: 540, repeats_per_run: 3,
                   reporting_tier: 3, billing_mode: paygo}
      ref: [P1.10, PA.8]
```

---

## PF.1. 토큰 압축이란 무엇인가

```yaml
PF.1.1_definitions:
  human_counterpart: "PAPER.md §F.1.1"
  terms:
    - term: token
      def: "언어 모델이 글을 읽고 쓸 때 쓰는 최소 단위. 요금이 이 개수로 매겨진다"
    - term: tokenizer
      def: "글을 토큰으로 쪼개는 규칙표. 모델마다 다르다"
    - term: billable_token
      def: "API 응답의 usage 항목이 보고하는 수. 실제로 돈이 매겨진 값"

  reporting_tier_ladder:
    - tier: 1
      unit: "UTF-8 bytes (또는 bytes/4 · chars/N 추정)"
      measured_by: anyone
      usable_for: "대조용. 청구서와 무관"
    - tier: 2
      unit: "도구 내부 토크나이저 또는 추정기"
      measured_by: tool_itself
      usable_for: "어느 자로 잰 것인지 함께 적은 경우에만"
    - tier: 3
      unit: "API usage 필드"
      measured_by: provider
      usable_for: "이 벤치마크의 1차 지표"
  primary_metric_of_this_benchmark: tier_3

PF.1.2_why_now:
  human_counterpart: "PAPER.md §F.1.2"
  driver: agent_workloads
  agent_def: "사람이 시킨 일을 스스로 여러 단계로 나눠 처리하는 프로그램"
  tool_output_def: "에이전트가 파일 읽기·명령 실행·검색으로 받아 모델에게 다시 읽히는 결과물"
  why_tool_output_is_the_target: "사람에게 보여 주려고 만들어진 형식이라 들여쓰기·반복 필드 이름·줄마다 붙는 타임스탬프가 있다"

PF.1.3_questions:
  human_counterpart: "PAPER.md §F.1.3"
  q:
    - id: Q1
      question: "줄인 만큼 청구서가 줄어드는가"
      restated: "byte 절감률 != billable token 절감률"
      answered_in: [P1.1, P1.2]
    - id: Q2
      question: "한국어에서도 같은 값이 나오는가"
      note: "공개된 한국어 실측이 없다"
      answered_in: [PF.3.4, P1.1]
    - id: Q3
      question: "줄이면서 답이 망가지지 않는가"
      answered_in: [PF.2.4, P1.2, P1.5]
  final_metric:
    name: cost_per_passed_task
    formula: "그 조건에서 쓴 비용 전부 / 품질 기준을 통과한 건수"
    numerator_includes_failed_attempts: true
    why: "실패해도 돈은 나갔다. 절감률만 보는 표에서는 토큰 30% 감소 + 통과율 40% 하락이 승리로 찍힌다"
```

---

## PF.2. 도구들의 특징

```yaml
PF.2.0_not_a_ranking:
  human_counterpart: "PAPER.md §F.2 머리말"
  is_ranking: false
  reasons:
    - "1차 지표(cost_per_passed_task)를 도구별로 내지 않았다"
    - "도구마다 겨냥하는 입력이 다른데 같은 입력 하나로 전부 돌렸다"
    - "도구당 한두 경로만 불렀다 (하위 명령 28개 중 2개 / 전용 필터 71개 중 0개)"
  correct_reading: "그 도구의 성능이 아니라 우리 입력에서 그 경로가 낸 값"
  tools_installed_and_run: 8
  tools_source_read_only: 1
  run_dates: [2026-08-27, 2026-08-28]
```

```yaml
PF.2.1_ruler_shapes:
  human_counterpart: "PAPER.md §F.2.1"
  rule_id_in_tool_guide: R11
  rule_name: self_reported_ruler_is_not_fixed
  shapes_observed: 5
  shapes:
    - id: S1
      shape: "bytes/4"
      what_happens: "토크나이저를 넣지 않고 파일 크기 / 4 를 토큰 수라고 부른다"
      documented_by_tool_itself: true
      changes_behavior: false
    - id: S2
      shape: "model_name_shape_selects_path"
      what_happens: "모델 이름의 생김새로 계산 경로를 고른다"
      max_divergence: "27.7% (같은 글, 배포 이름만 다름)"
      changes_behavior: false
    - id: S3
      shape: "ruler_changes_within_one_header_line"
      what_happens: "화면 한 줄의 앞 숫자와 뒤 숫자가 서로 다른 자로 재어져 있다"
      cause: "내용 분류기가 압축 전후에 다른 등급을 매긴다"
      example: "chars/2.000 -> chars/2.896 (ko), chars/3.763 -> chars/4.111 (en)"
      changes_behavior: false
    - id: S4
      shape: "tier1_bytes_differ_per_subcommand"
      what_happens: "같은 파일을 어떤 경로는 518바이트로, 어떤 경로는 512바이트로 센다"
      cause: "줄 단위로 쪼갠 뒤 길이를 더하다가 줄바꿈을 잃는다"
      significance: "다툼의 여지가 없다고 생각했던 tier 1 의 첫 반례"
      changes_behavior: false
    - id: S5
      shape: "whitespace_word_count_labeled_tokens"
      what_happens: "공백으로 끊은 낱말 수를 Input tokens 라고 표시한다"
      position_in_ladder: "세 단 어디도 아니고 tier 1 보다 거칠다"
      measured:
        words_self_reported: 646
        billing_proxy_tokens: 2176
        ratio: 3.37
      direction_flip:
        ko: {words: 160, tokens: 552}
        en: {words: 163, tokens: 537}
        reading: "낱말 자로 재면 한국어가 싸 보이고 청구서로 재면 비싸다. 한국어에서 틀린 방향으로 틀린다"
      changes_behavior: true
```

```yaml
PF.2.2_ruler_changes_behavior:
  human_counterpart: "PAPER.md §F.2.2"
  count_display_only: 3
  count_changes_behavior: 2

  case_A:
    mechanism: "입력이 문턱보다 작으면 압축을 건너뛴다. 그 크기를 부정확한 추정치로 잰다"
    exact_path_condition: "tiktoken 이 모델 이름을 알면 정확"
    estimated_path_condition: "모르면 글자 수 / 상수 하나"
    response_string_regardless: "estimated±10%"
    actual_error:
      en_prose: "+47.0%"
      ko_prose: "-54.9%"
    cause: "글자/토큰 비가 같은 fixture 안에서 2.9배 벌어지는데 상수는 하나"
    outcome:
      grid: "19 fixtures x 5 models = 95 cells"
      flipped: 13
      exact_compress_but_estimated_skip: 10
      those_10_language: "전부 한국어"
      opposite_direction: 3
      those_3_language: "전부 영어"
      exceptions: 0
    source: docs/TOOL-GUIDE.agent.md#G9

  case_B:
    mechanism: "낱말 수를 순이득 판정 관문에 넣는다. 줄일지 말지를 그 자로 정한다"
    source: docs/TOOL-GUIDE.agent.md#G10

  reader_takeaway: |
    압축 도구 화면의 절감률은 참고용 표시로 보는 것이 안전하다. 그런데 일부 도구에서는
    그 숫자가 표시로 끝나지 않고 「압축할까 말까」를 결정하는 입력이 된다.
    자가 틀리면 결과도 틀리고, 그 틀림이 한국어에서 한쪽으로 몰릴 수 있다.
```

```yaml
PF.2.3_counterexample:
  human_counterpart: "PAPER.md §F.2.3"
  claim_being_qualified: "도구들의 자체 보고는 믿을 게 못 된다"
  verdict: "그 서술은 정확하지 않다. 반례가 있다"
  counterexample:
    path: exact_path
    cells_checked: 12
    error: 0
    uniqueness: "이 기록의 여덟 도구 중 tier 2 가 우리 계산과 완전히 일치한 유일한 도구"
  interpretation: "차이는 도구의 성실성이 아니라 조건이다. 같은 도구가 조건에 따라 정확하기도 하고 50% 넘게 틀리기도 하며, 둘 다 같은 필드 이름으로 나온다"
  resulting_rule: "「자체 보고를 쓰지 마라」가 아니라 「어느 자로 잰 값인지 함께 적힌 경우에만 쓴다」"
  fairness_note: "이 항목은 PF.2.2 case_A 와 같은 도구다. 나쁜 쪽만 적으면 틀린 서술이 된다"
```

```yaml
PF.2.4_data_destruction:
  human_counterpart: "PAPER.md §F.2.4"
  case_count: 3
  cases:
    - id: D1
      what: "여섯 코드 구간이 통째로 0바이트"
      exit_code: 0
      stderr_bytes: 0
      warning: none
      tool_self_report: "Reduction: 100.0%"
      root_cause: our_input                 # 도구 아님
      root_cause_detail: "필터가 줄 머리에서 무언가를 찾는데 우리 발췌에 `파일:줄번호:` 접두어가 붙어 있었다"
      behaves_as_documented_when: "접두어를 떼면 문서대로 동작한다"
      action_taken: "요약 표에 올리지 않고 뺐고, 뺐다는 사실을 표에 적었다"
      citable_finding: "그 경로에 출력 바닥값도 경고도 없다는 것"
      do_not_cite: trs_aggressive_saving_rate

    - id: D2
      what: "원인을 가리키는 값만 골라 사라짐"
      probe: "같은 로그에 힌트만 바꿔 16회"
      branches:
        - {branch: 1, bytes: 358, lines: 7}
        - {branch: 2, bytes: 317, lines: 5, note: "가장 작다. 상태 코드를 자리표시자로 바꾸며 원인 값을 지웠다"}
        - {branch: 3, bytes: 519, lines: 7, note: "압축 0%, 아무 일도 안 함"}
      byte_ordering_inverts_quality_ordering: true
      reading: "가장 좋아 보이는 수가 답을 지웠고, 가장 나빠 보이는 수는 아무 일도 하지 않았다"

    - id: D3
      what: "파일 경로가 깎여 답이 어긋남"
      anchors_before: 10
      anchors_after: 0
      languages_affected: both
      downstream_split:
        ko: {symptom: "줄 번호는 맞고 경로 접두어가 지워져 판정 실패", attribution: our_judge_problem}
        en: {symptom: "이름표가 지워져 한 줄 앞을 가리킴", attribution: tool_problem}
      significance: "통과율 0/6 만 옮겨 적으면 「압축이 답을 망가뜨렸다」가 되는데 절반이 판정 기준 문제다"

  reader_takeaway: |
    압축은 글자 수를 줄이는 일이지 뜻을 지키는 일이 아니다. 무엇이 중요한 정보인지 도구는 모른다.
    압축률만 보고 고르면 가장 많이 줄인 설정이 가장 답을 잘 지우는 설정일 수 있다.
```

```yaml
PF.2.5_what_to_look_at:
  human_counterpart: "PAPER.md §F.2.5"
  axes:
    - axis: what_it_reduces
      warning: "프롬프트 글자를 줄이는 도구와 모델 내부 메모리를 줄이는 도구는 다르다. 후자는 청구 입력 토큰을 줄이지 않는다"
    - axis: what_it_counts
      warning: "자를 안 적은 절감률은 인용할 수 없다 (R2, R4)"
    - axis: what_it_fits
      observed: "우리 입력에서 0%를 기록한 도구가 셋"
      cause: "셋 다 도구가 스스로 「줄일 만한 크기가 아니다」라고 판정하고 손대지 않았다"
      our_fixture_size: "7~10줄 / 477~700 바이트"
      not_a_finding_about: tool_compression_power
```

---

## PF.3. 문헌의 특징

```yaml
PF.3.1_landscape:
  human_counterpart: "PAPER.md §F.3.1"
  scan_dates: {papers: "2026-08-24~26", implementations: "2026-08-27"}
  categories:
    - {id: K1, name: "질의 인지 압축", one_line: "질문에 따라 압축 결과가 달라진다", position: out_of_scope, why: "프롬프트 캐시와 충돌"}
    - {id: K2, name: "질의 불문 압축", one_line: "같은 입력이면 늘 같은 압축 결과", position: control_candidate}
    - {id: K3, name: "규칙 기반 구조 압축", one_line: "정해진 규칙으로 구조화 출력·로그를 정리", position: direct_verification_target, option: B}
    - {id: K4, name: "훈련 필요 압축", one_line: "모델을 따로 학습시켜야 한다", position: out_of_scope, why: "훈련 전제"}
    - {id: K5, name: "키·값 캐시 압축", one_line: "모델 내부 메모리를 줄인다", position: out_of_scope, why: "청구 토큰을 줄이지 않는 층위"}
    - {id: K6, name: "선별 압축 미들웨어", one_line: "압축할 것과 지킬 것을 분류해 나눠 보낸다", position: control_candidate}
    - {id: K7, name: "상용 프록시 압축 계열", one_line: "에이전트와 모델 사이에 끼어 도구 출력을 줄인다", position: external_control_candidate, phase: 2}
  prompt_cache_def: "요청의 앞부분이 이전 요청과 같을 때 다시 계산하지 않고 싸게 처리해 주는 장치"

PF.3.2_full_text_check:
  human_counterpart: "PAPER.md §F.3.2"
  claims_checked: 4
  claims_revised: 3
  prior_evidence_level: abstract_and_repo_docs
  results:
    - claim: "손익분기 압축률은 6배 이상"
      verdict: conditionally_true
      correction: "손익분기는 상수가 아니라 공식이다. 저자 조건을 넣어도 약 4.4"
      if_quoted_as_6: "구간을 1.5배 넓게 잡는 셈"
    - claim: "75% 보존까지 무손상"
      verdict: half_true
      correction: "네 방법 중 둘만 해당. 급락 지점이 35%가 아니라 50%. 보존율의 분모도 전체 입력이 아니었다"
    - claim: "이 압축 모델에 한국어 수치가 없다"
      verdict: true
      addendum: "다국어가 전혀 없지는 않다. 부록에 중국어 실험 (5x 압축에서 무압축 대비 -10.4%)"
    - claim: "언어 규칙 기반 압축기를 한국어로 옮길 수 있다"
      verdict: false
      quote_1: "This work targets English only"
      quote_2: "not directly applicable to mixed-language contexts"
      unverified_inputs_listed_by_paper: ["source code", "nested JSON", "mathematical notation", "tables", "fragmented raw data"]
      overlap_with_our_target: "정확히 그 목록이 우리 압축 대상이다"
      action: "옵션 B(K3)의 문헌 근거에서 내렸다"
      consequence: "이 갈래를 지금 떠받치는 것은 논문이 아니라 우리 실측이다"
  peer_review_status:
    - {ref: "arXiv:2607.15516", status: preprint, pages: 28, authors: 1, use: "공식만 가져오고 수치는 옮기지 않는다"}
    - {ref: "arXiv:2608.01056", status: preprint, pages: 12, authors: 2}
    - {ref: "arXiv:2403.12968", status: "Findings of ACL 2024", authors: 13}
    - {ref: "arXiv:2607.25335", status: preprint, pages: 37, authors: 4}

PF.3.3_cache_breakeven:
  human_counterpart: "PAPER.md §F.3.3"
  mechanism: "압축이 요청 앞부분을 바꾸면 캐시가 무효화되고 새 앞부분이 캐시에 다시 쓰인다"
  cache_write_premium_range: "1.25~2배 (조사한 프로바이더 공시 단가)"
  literature_case:
    method: query_aware_compression_r3
    cost_change: "+40.1% vs 무압축"
    cause: "캐시 쓰기 토큰 0.87M -> 1.64M"
    quality_change: "36 -> 38 pass (오히려 개선)"
    significance: "절감률만 보는 표에서 이 사례는 성공으로 찍힌다"
  formula:
    source: "arXiv:2607.15516 식 (6)"
    peer_review: none
    expr: "rho_cross(r) = (alpha - 1/r) / (alpha - beta)"
    alpha: cache_write_premium
    beta: cache_read_discount
  breakeven_table:
    - {condition: "논문 조건", alpha: 1.25, beta: 0.10, breakeven_r: 4.42}
    - {condition: "우리 1차 대상 모델", alpha: 1.00, breakeven_r: 5.03}
    - {condition: "우리 상위 모델", alpha: 1.25, breakeven_r: 4.42}
  counterintuitive_finding: "캐시 쓰기 할증이 없는 모델이 오히려 손익분기가 높다. 「할증이 없으니 압축에 유리하다」가 아니다"
  our_observed_r: 1.19
  gap: "손익분기의 1/4에 못 미친다"

PF.3.4_korean_gap:
  human_counterpart: "PAPER.md §F.3.4"
  first_run: 2026-08-24
  reconfirmed: 2026-08-27
  queries:
    - {q: '"prompt compression" AND "multilingual"', hits: 0}
    - {q: '"prompt compression" AND "Korean"', hits: 0}
    - {q: '"context compression" AND "Korean"', hits: 0}
    - {q: '"prompt compression" AND "non-English"', hits: 0}
    - {q: '"token reduction" AND "Korean"', hits: 0}
  reference_hits: {q: '"prompt compression"', hits: 119}
  reading: "분야가 비어 있는 것이 아니라 그 분야의 다국어 칸이 비어 있다"
  implementations: "한 도구는 한국어 문서 번역본을 두고 있지만 재 본 적은 없다. 다른 도구의 공개 벤치마크 표는 전부 영어 데이터셋"
  both_directions_unfounded: "「한국어에 잘 안 될 것이다」라는 통념에도 공개된 수치 근거가 없다. 방향을 미리 정해 두고 재지 않는다"
  expiry_risk:
    what: "한 상용 도구가 2026-07-14 한국어 포함 평가 데이터 로더 등재"
    status_at_recheck: "결과 수치는 공개되지 않음"
    reading: "능력은 붙었고 숫자는 안 나왔다. 신규성 근거는 유지되지만 영구적이지 않다"
  do_not_link:
    what: "토크나이저를 새로 설계해 단어당 토큰을 줄인 preprint (arXiv:2506.15138)"
    why: "층위가 다르다. 프롬프트 압축과 이어 붙이지 않는다"
```

---

## PF.4. 우리가 진행한 실험

```yaml
PF.4.1_options:
  human_counterpart: "PAPER.md §F.4.1"
  options:
    - id: A
      name: "무압축 기준선"
      what: "압축 없이 그대로 보낸다"
      role: "다른 모든 옵션의 분모"
      executed: true
    - id: B
      name: "도구 출력 압축"
      what: "도구 출력만 줄이고 같은 모델에 보낸다"
      untouched: [system_prompt, instructions]
      why_untouched: "프롬프트 캐시 앞부분을 지키기 위해"
      executed: true
    - id: C
      name: "저비용 모델 대조"
      what: "압축하지 않고 더 싼 모델로 같은 과제를 돌린다"
      is_not: escalation
      executed: true
      phase: "1차 스트레치, 부록으로 실림"
    - id: D
      name: "두 방식 병행"
      executed: false
      phase: 2
  clarifications:
    - "C는 품질 미달 시 상위 모델로 올려 보내는 방식이 아니다. 같은 일을 싼 모델에 끝까지 시키고 통과율을 잰다"
    - "B는 압축할 때 모델을 쓰지 않는다. CPU 규칙만 쓴다. 같은 입력이면 같은 출력이라야 재현된다"
  prior_assumption_rejected: "압축이 항상 이긴다고 보지 않는다"

PF.4.2_measurement_rules:
  human_counterpart: "PAPER.md §F.4.2"
  primary_metric: billable_token
  raw_usage_preserved: true
  bytes_recorded_alongside: true
  why: "두 값의 차이 자체가 관측 대상이다"
  judge_in_code: true
  fixture_without_judge: excluded_at_load_time
  why_judge_matters: "압축했더니 응답이 짧아진 것을 절감으로 세지 않기 위해"
  no_estimation_rules:
    - {field: cache_metrics, missing_provider_behavior: "not_reported 로 기록, 추정치를 만들지 않는다"}
    - {field: undisclosed_pricing, behavior: "비워 둔다. 0으로 채우면 「무료」와 「모름」이 구분되지 않는다"}
    - {field: tokenizer, behavior: "확인한 것만 적는다. 이 문서의 모든 실측은 unverified"}
  no_endpoint_hardcoding: true

PF.4.3_run_conditions:
  human_counterpart: "PAPER.md §F.4.3"
  runs:
    - id: baseline_A
      run_date: 2026-08-27
      models: [gpt-5-6-sol, gpt-5.4]
      tokenizer: unverified
      billing_mode: paygo
      repeats: 3
      records: 96
      cache: all_cold
    - id: compression_AB
      run_date: 2026-08-27
      models: [gpt-5.4]
      note: "A·B 양쪽 동일 모델"
      tokenizer: unverified
      billing_mode: paygo
      repeats: 3
      records: 96
      cache: all_cold
    - id: cheap_model_C
      run_date: 2026-08-27
      models: [gpt-5.4-mini]
      tokenizer: unverified
      billing_mode: paygo
      repeats: 3
      records: 48
      cache: all_cold
    - id: tool_verification
      run_date: 2026-08-28
      models: [gpt-5.4]
      tokenizer: unverified
      billing_mode: paygo
      repeats: "1~3 (도구별 상이)"
      cache: all_cold
    - id: test_generation_ABC             # 2026-08-29 추가. 세 번째 과제 계열
      run_id: 20260829T050941Z-ABC-4e64c4
      run_date: 2026-08-29
      models: [gpt-5-6-sol, gpt-5.4, gpt-5.4-mini]
      tokenizer: unverified
      billing_mode: paygo
      repeats: 3
      records: 72
      judge: run_generated_tests          # 실행 기반. 앞의 네 실행과 다른 자다
      cache: measured                     # all_cold 가 아니다. P1.7
      cache_detail: {uncompressed_hits: true, compressed_hits: none}
  all_cold_reason:
    applies_to: [baseline_A, compression_AB, cheap_model_C, tool_verification]
    fixture_max_tokens: 1003
    cache_min_tokens: 1024
    intended: false
    consequence: "이 네 실행으로 캐시 관련 결론을 내지 않는다"
    still_correct: true                   # 2026-08-29 에도 그대로 맞다
  cache_measured_run:                     # 2026-08-29 추가
    applies_to: [test_generation_ABC]
    uncompressed_input_tokens: "1002~1246"
    over_cache_min: "6개 중 5개"
    compressed_input_tokens: "806~919"
    over_cache_min_after_compression: "6개 중 0개"
    consequence: "압축이 캐시를 껐다. 상세는 P1.7"
  harness: none    # 직접 호출. 에이전트 클라이언트 경유 아님
```

---

## P1. 실험의 결과

```yaml
P1.1_language_baseline:
  human_counterpart: "PAPER.md §1.1"
  source: results/20260827-baseline-A-target.jsonl
  conditions: {model: gpt-5.4, tokenizer: unverified, run_date: 2026-08-27, repeats: 3, billing_mode: paygo, cache: all_cold}
  measured_axes: [bytes, billable_tokens, billed_cost]
  pairs: 8
  grouped:
    - group: "실무형 혼합 (코드 리뷰·디버깅)"
      korean_word_ratio: "37~40%"
      byte_ratio: 1.064
      token_ratio: 1.092
      gap_pct: 2.6
      n_pairs: 6
    - group: "한국어 산문"
      korean_word_ratio: "94.9%"
      byte_ratio: 1.113
      token_ratio: 1.259
      gap_pct: 13.1
      n_pairs: 2
  how_to_read: "한국어판이 바이트로 6.4% 큰데 청구서에서 9.2% 크다. 그 차이 +2.6% 가 바이트로 예상한 비용과 실제 청구액의 차이다"
  spread_within_same_model: "5x"
  generalization_blocked: "한 모델의 한국어 결과를 「한국어 일반」으로 옮길 수 없다"
  tokens_per_word:
    ko: {value: 3.002, words: 1866}
    en: {value: 2.341, words: 2140}
    ratio: 1.282
    do_not_read_as: billing_multiplier
    why: "같은 내용을 한국어로 쓰면 어절 수 자체가 준다 (한 쌍에서 ko 261 : en 385). 실제 청구 토큰 비는 1.24~1.28"
  hypothesis_status:
    H1_direction: supported
    H1_tokenizer_part: not_confirmed     # P2.1 참조

P1.2_compression_ab:
  human_counterpart: "PAPER.md §1.2"
  source: results/20260827-compress-B-target.jsonl
  conditions: {model: gpt-5.4, tokenizer: unverified, run_date: 2026-08-27, repeats: 3, billing_mode: paygo, cache: all_cold, judged_tasks: 12}
  input_side:
    tier3_input_token_saving_pct: 15.7
    tier1_byte_saving_pct: 12.6
    gap_pct: 24.6
    direction: "청구서가 바이트보다 더 많이 줄었다"
    universality: "판정 대상 12개 과제 전부 같은 방향"
  by_family:
    - {family: code_review, token_saving_pct: 22.1, byte_saving_pct: 19.2, gap_pct: 15.3}
    - {family: debugging, token_saving_pct: 6.6, byte_saving_pct: 3.2, gap_pct: 102.9}
    - {family: prose_only, token_saving_pct: 0.0, byte_saving_pct: 0.0, role: negative_control}
  negative_control:
    intended: true
    result: "입력 토큰이 1토큰도 다르지 않았다"
    what_it_confirms: "압축기가 건드리면 안 되는 입력을 건드리지 않았다"
  gap_direction_vs_P5_1:
    P1.1: "바이트로 큰 것이 청구서에서 더 컸다 — 괴리가 손해"
    P1.2: "바이트로 지운 것이 청구서에서 더 빠졌다 — 괴리가 이득"
    common: "두 경우 모두 byte 절감률을 그대로 인용하면 틀린다. 어느 쪽으로 틀리는지가 다를 뿐"
  quality:
    judge: regex_all                  # 이 실행 당시의 판정기 (R12)
    debugging: {before: "18/18", after: "18/18", citable: true, why_citable: "같은 모델의 압축 전후 비교"}
    code_review: {before: "0/18", after: "0/18", citable: false, why_not: "판정기가 file:line 정확 일치를 요구. 무압축에서도 0"}
    rescored_with_locations_v2:       # 2026-08-29. 위 값은 고치지 않는다 (R11)
      debugging: {before: "18/18", after: "18/18", moved: 0}
      code_review: {before: "0/18", after: "0/18", moved: 0}
      reading: "이 두 실행에서는 판정 기준을 고쳐도 한 건도 움직이지 않았다. 움직인 3건은 전부 저비용 모델 쪽이다"
      ref: PA.5
  compression_compute:
    mean_ms: 0.089
    share_of_total_latency_pct: 0.002

P1.3_decomposition:
  human_counterpart: "PAPER.md §1.3"
  question: "왜 입력 -15.7%가 통과 1건당 -2%가 되는가"
  factor_1_input_share:
    cost_breakdown:
      - {axis: input, A_usd: 0.066367, B_usd: 0.055958, delta_usd: -0.010409}
      - {axis: output, A_usd: 0.130425, B_usd: 0.136620, delta_usd: 0.006195}
      - {axis: total, A_usd: 0.196792, B_usd: 0.192578, delta_usd: -0.004214}
    unit_price_per_1m: {input_usd: 2.50, output_usd: 15.00, ratio: 6.0}
    input_share_of_cost_pct: 33.7
    ceiling_pct: 5.3
    not_caused_by: compressor_performance
  factor_2_output_variance:
    offset_share_pct: 60
    direction_split: {increased: 7, decreased: 9, total: 16}
    attributable_to_compression: false
    why: "증가분 대부분이 과제 하나에서 나오는데, 같은 과제를 무압축 3회 돌렸을 때의 폭이 이미 그만큼이었다"
    output_length_control: unavailable
  conclusion: "총 비용 절감률을 쓰지 않는다"
  what_is_sayable: ["입력 토큰 절감", "검증 범위 안에서 확인된 품질 유지", "통과 1건당 비용 약 -2% (ko -1.7% / en -2.5%)"]
  breakeven_gap:
    our_compression_ratio: 1.19
    breakeven_ratio: 5.03
    reading: "이 실행은 전부 캐시가 걸리지 않은 호출이라 캐시 손실이 측정되지 않았을 뿐 없는 것이 아니다"

P1.4_cheap_model_control:
  human_counterpart: "PAPER.md §1.4"
  source: results/20260827-cheap-model-control-C.md
  scope: "디버깅 계열 (3 tasks x 3 repeats = 9 per cell)"
  table:
    - {option: A, lang: ko, pass: "9/9", cost_per_passed_task_usd: 0.006131, vs_baseline_pct: null}
    - {option: B, lang: ko, pass: "9/9", cost_per_passed_task_usd: 0.006027, vs_baseline_pct: -1.7}
    - {option: C, lang: ko, pass: "8/9", cost_per_passed_task_usd: 0.001760, vs_baseline_pct: -71.3}
    - {option: A, lang: en, pass: "9/9", cost_per_passed_task_usd: 0.005483, vs_baseline_pct: null}
    - {option: B, lang: en, pass: "9/9", cost_per_passed_task_usd: 0.005347, vs_baseline_pct: -2.5}
    - {option: C, lang: en, pass: "6/9", cost_per_passed_task_usd: 0.001804, vs_baseline_pct: -67.1}
  unit_price_ratio: 3.33
  why_more_than_unit_price: "싼 모델이 더 짧게 답했다. 출력이 이 셀 비용의 약 3/4"
  judge: regex_all                    # 이 표의 통과율을 잰 자 (R12)
  pass_rate_reading: blocked
  pass_rate_forensics:
    total_diff: 4
    line_number_off_by_small: 3
    actual_wrong_answer: 1
    reading: "이 실행에서 실제 품질 차이는 18건 중 1건"
    confirmed_by:                     # 2026-08-29
      how: "줄 번호에 여유를 두고 같은 응답을 다시 채점"
      result: "정확히 그 3건이 통과로 바뀌었다"
      table_values_unchanged: true    # R11
      ref: PA.5
  hypothesis_status: {H3: supported_in_this_workload, caveat: "품질 축이 P1.5 에 걸려 있다"}

P1.5_judge_robustness_reversal:
  human_counterpart: "PAPER.md §1.5"
  significance: most_important_finding_of_this_run
  prior_statement: "디버깅 판정기에는 줄 번호 문제가 없다"
  prior_evidence: "A·B 가 18/18"
  verdict: refuted
  why_prior_evidence_was_wrong: "두 옵션이 같은 모델이라 양쪽 다 같은 줄 번호를 답했다. 판정기가 튼튼해서가 아니다"
  trigger: "판정기를 그대로 두고 모델만 바꿨다 (gpt-5.4 -> gpt-5.4-mini)"
  principle: |
    판정 기준의 결함은 모델을 고정한 대조에서는 양쪽에 똑같이 걸려 상쇄되고,
    모델을 바꾸는 순간 통과율 차이로 나타난다.
  consequences:
    - "모델이 다른 옵션 사이의 통과율을 인용하지 않는다"
    - "판정 기준 보강이 옵션 C·D 와 다른 계열 토크나이저 확인의 선행 조건이 됐다"
  same_shape_when_changing_compressor:
    observed_in: PF.2.4.D3
    split: "통과율 0/6 중 절반이 판정 기준 문제"
  upstream_ref: "docs/METHODOLOGY.md §9.3-12"

P1.5.1_judge_hardening:
  human_counterpart: "PAPER.md §1.5 (2026-08-29 추가분)"
  date: 2026-08-29
  what_changed: locations_v2
  implementation: src/tasks/locations.py
  rules:
    - {rule: path_exact_match, kept: true, why: "다른 파일을 짚은 것은 틀린 답이다"}
    - {rule: line_tolerance, value: 2}
    - {rule: require_anchor_for_inexact, value: true, why: "여유만 주면 근처를 찍어 맞은 것과 그 지점을 읽고 답한 것이 구분되지 않는다"}
    - {rule: notation_normalization, covers: [NFKC, curly_quotes, backticks, path_separators]}
  method: rescore_stored_responses     # 모델을 다시 부르지 않았다
  why_that_method: "그래야 통과율 변화가 전부 판정 기준의 몫이 된다"
  verdicts_changed: 3
  changed_records_family: debugging    # 전부. 코드 리뷰는 한 건도 안 움직였다
  by_run:
    - {run: baseline_A, model: gpt-5.4, before: "18/36", after: "18/36", delta: 0}
    - {run: compression_B, model: gpt-5.4, before: "18/36", after: "18/36", delta: 0}
    - {run: cheap_model_C, model: gpt-5.4-mini, before: "14/36", after: "17/36", delta: 3}
  published_values_unchanged: true     # R11
  detail: PA.5

P1.5.2_rerun_variance:
  human_counterpart: "PAPER.md §1.5 (2026-08-29 추가분)"
  significance: "판정 기준 보강보다 이쪽이 더 큰 문제다"
  source: results/20260829-cheap-model-control-C-judge-v2.md
  run_id: 20260828T191700Z-C-b23448
  conditions: {model: gpt-5.4-mini, tokenizer: unverified, run_date: 2026-08-28, judge: locations_v2,
               repeats: 3, billing_mode: paygo, cache: all_cold}
  three_numbers:
    - {id: 1, responses: "2026-08-27 실행", judge: regex_all,    pass: "14/36", pct: 38.9}
    - {id: 2, responses: "2026-08-27 실행", judge: locations_v2, pass: "17/36", pct: 47.2}
    - {id: 3, responses: "2026-08-28 재실행", judge: locations_v2, pass: "16/36", pct: 44.4}
  attribution: {"1_to_2": "판정 기준의 몫 (+3)", "2_to_3": "아무것도 바꾸지 않고 다시 부른 것만으로 생긴 차이 (-1)"}
  task_level_max_swing: {task: debugging_002_en, before: "3/3", after: "1/3", delta: -2}
  determinism_settings_present: [temperature_0, seed]
  determinism_guaranteed: false
  input_side_stable: {input_tokens_both_runs: 26547, output_tokens: "6315 -> 6467"}
  reading: |
    판정 기준을 고쳐서 얻은 변화가 +3 인데, 아무것도 바꾸지 않고 다시 부른 것만으로
    한 과제가 -2 움직인다. 이 표본에서 3점 안팎의 통과율 차이는 조건 차이로 읽을 수 없다.
  changes_next_step:
    from: judge_criteria_hardening
    to: repeat_measurement
    why: "판정 기준을 더 손보는 것이 아니라 반복 횟수를 올려 흔들림 폭 자체를 재는 것이 먼저다"
    current_knowledge: "폭을 쟀다. P1.9 참조"     # 2026-08-29 갱신
    superseded_knowledge: "흔들린다는 사실만 안다. 폭은 모른다"
    executed_at: P1.9
    still_open: cross_model_pass_rate            # 폭을 알아도 이 항목은 열리지 않는다

P1.5.3_code_review_real_cause:
  human_counterpart: "PAPER.md §1.5 (2026-08-29 추가분)"
  prior_diagnosis: "이 통과율은 결함 발견 능력이 아니라 줄 세기 능력을 재고 있다"
  verdict_by_family: {debugging: correct, code_review: mostly_wrong}
  after_judge_v2: "세 실행 전부 0/18 그대로"
  failure_breakdown:                   # 새 판정기에서 떨어진 기록을 사유별로
    - {family: code_review, reason: "정답 지점 2곳 중 1곳만 짚음", records: 34}
    - {family: code_review, reason: "함정 지점을 짚음", records: 14}
    - {family: code_review, reason: "정답 지점을 하나도 못 짚음", records: 6}
    - {family: debugging,   reason: "함정 지점을 짚음", records: 1}
  is_judge_too_strict: false
  why_not: "세 코드 리뷰 fixture 의 지시문은 고쳐야 할 위치를 *전부* 한 줄에 나열하라고 명시한다"
  instruction_text: "list every location that needs fixing as file:line, comma-separated, on that one line"
  which_side_is_dropped: definition_site     # 스키마·설정. 짚는 쪽은 사용부
  confirming_case:
    run: 20260828T191700Z-C-b23448
    scope: "코드 리뷰 18건 중 유일한 통과 1건"
    task: code_review_002_en
    line_numbers_correct_in_all_repeats: true
    passing_repeat_pointed_at: "src/queue/schema.py:19 (정의부)"
    failing_repeats_pointed_at: "사용부 두 곳, 정의부 누락"
    reading: "유연화로 살릴 수 있는 실패가 아니다"
  fixture_defect: "스키마가 `retry_after_msec` 로 선언한 키를 소비자 쪽에서 `cfg[\"retry_after_ms\"]` 로 읽는다"
  why_both_sites_required: "정의와 사용을 함께 봐야만 결함이 되고, 한쪽만 적은 답은 결함을 설명하지 못한다"
  connects_to: reference_pair_axis     # 같은 지점을 압축 쪽에서 재는 축
  detail: [PA.5, PA.6]

P1.6_execution_based_judging:
  human_counterpart: "PAPER.md §1.6"
  date: 2026-08-29
  source: results/20260829-test-generation-ABC.md
  run_id: 20260829T050941Z-ABC-4e64c4
  what: "답이 실행 가능한 코드인 과제를 새로 열고, 판정을 그 코드를 실제로 돌려서 한다"
  implementation: [src/tasks/generated_tests.py, src/tasks/sandbox.py]
  judge: run_generated_tests
  judge_version: v1
  task_family: test_generation
  fixtures: {ko: 3, en: 3, total: 6}
  conditions: {tokenizer: unverified, run_date: 2026-08-29, repeats: 3, billing_mode: paygo,
               max_completion_tokens: 4096, seed: 20260824}
  pass_conditions:                     # 둘 다 만족해야 통과
    - {id: 1, rule: "올바른 구현에서 작성한 테스트가 전부 통과", min_tests: 5}
    - {id: 2, rule: "심어 둔 결함 구현을 하나도 빠짐없이 잡는다", defects_per_fixture: 4}
  why_both:
    without_2: "`assert True` 만 쓴 답이 만점을 받는다"
    without_1: "아무 데서나 실패하는 테스트가 결함을 「잡은」 것으로 셈해진다"
  graded_against: uncompressed_original      # 압축본이 아니다
  why_graded_against_original: |
    옵션 B 는 모델에게 압축된 도구 출력을 보여주지만 판정에 쓰는 구현은 원본이다.
    압축본으로 채점하면 압축기의 손상이 정답 쪽에도 똑같이 들어가 서로 상쇄되고,
    그러면 H2 가 재려는 것이 측정에서 사라진다.
  table:
    - {option: A, lang: ko, model: gpt-5.4,      pass: "9/9", cost_per_passed_task_usd: 0.007306}
    - {option: B, lang: ko, model: gpt-5.4,      pass: "8/9", cost_per_passed_task_usd: 0.008504}
    - {option: C, lang: ko, model: gpt-5.4-mini, pass: "9/9", cost_per_passed_task_usd: 0.002353}
    - {option: A, lang: en, model: gpt-5.4,      pass: "9/9", cost_per_passed_task_usd: 0.008004}
    - {option: B, lang: en, model: gpt-5.4,      pass: "9/9", cost_per_passed_task_usd: 0.008116}
    - {option: C, lang: en, model: gpt-5.4-mini, pass: "9/9", cost_per_passed_task_usd: 0.002370}
  do_not_merge_with:
    which: [P1.2.quality, P1.4.table, PA.5]
    why: "위치를 묻는 판정기와 코드를 돌리는 판정기는 같은 눈금이 아니다. 한 표에 합치지 않는다"
  cross_model_rows_citable: false      # A/C 사이. DO-NOT-CITE.items[cross_model_pass_rate_any]
  cross_model_note: |
    이 계열의 판정기는 위치를 묻지 않으므로 P1.5 가 지목한 줄 번호 문제는 없다
    (실패 8건 중 위치 표기가 원인인 것 0건). 그래도 인용하지 않는 이유는 셋이다 —
    재실행 흔들림을 이 계열에서 재지 않았고, 이 실행 안에도 과제 단위로 1/3~3/3 의
    흔적이 있으며, 조건당 9건이라 한 건이 11.1퍼센트포인트다.
  single_failure_forensics:
    condition: {option: B, lang: ko, task: test_generation_001_ko, repeat: 2}
    reason: syntax_error
    detail: "닫는 괄호를 하나 더 씀 — `page_range(10, 3, 0))`"
    finish_reason: stop                # 길이 제한에 잘린 것이 아니다
    reference_pairs_in_that_repeat: intact
    attributable_to_compression: false
    why_it_matters: "두 축을 섞었다면 압축 손상으로 잘못 셀 자리다"
  secondary_metric:
    field: killed_count
    citable_like_pass_rate: false
    zero_is_ambiguous: "결함을 놓친 0 과 코드가 아예 돌지 않은 0. `failure` 사유와 함께 봐야 구분된다"
  what_the_judge_actually_caught:
    defect_survived: {records: 7, all_in: {option: A, model: gpt-5-6-sol}}
    survived_defects:
      - {defect: accepts_zero_per_page,   records: 4, untested: "한 쪽 크기가 정확히 0"}
      - {defect: accepts_attempt_zero,    records: 3, untested: "시도 횟수가 정확히 0"}
      - {defect: negative_max_accepted,   records: 1, untested: "상한이 음수"}
    reading: "정상 경로와 명백히 잘못된 입력은 시험하는데 경계값 정확히 그 지점을 건너뛴다"
    why_regex_judge_misses_this: "답에 「경계 조건을 검사한다」고 적혀 있어도 그 테스트가 실제로 결함을 잡는지는 돌려 봐야 안다"
  isolation:
    layers: [wall_clock, rlimit_cpu, rlimit_core, rlimit_as, rlimit_fsize, rlimit_nproc,
             python_network_guard, python_process_guard, env_allowlist, temp_workdir, no_site_packages]
    interpreter_flags: "-E -s -S -B"
    limits: {wall_clock_s: 15, cpu_s: 5, memory_mb: 512, file_write_mb: 4, processes: 1, output_chars: 2000}
    network_boundary: in_process_python_guard    # not a kernel namespace
    why_not_kernel: "이 기기는 네트워크 이름공간을 만들지 못한다 (`unshare -rn` 이 EINVAL, 커널 3.10)"
    weaker_than: kernel_enforced
    carried_in_each_record: true
    why_carried: "문서에만 적으면 나중에 이 기록을 읽는 사람이 커널 격리를 가정한다"
    test_framework: unittest           # -S 로 설치된 패키지가 안 보여 pytest 를 쓸 수 없다
    sandbox_denied_on_reference: 0
  judging_time_not_in_total_ms: true   # 판정은 기록을 남긴 뒤에 일어난다
  applicable_to: "답이 실행 가능한 코드인 과제에만. 요약·서술형 코드 리뷰에는 쓸 수 없다"
  fixture_self_check:
    command: "python3 -m src.tasks.generated_tests --check data/public"
    what: "각 fixture 의 self_test 로 판정기를 돌려 심어 둔 결함을 전부 잡는지 본다"
    why: "못 잡는 결함이 있으면 그 과제는 아무도 통과할 수 없고, 그건 모델이 아니라 fixture 를 재는 것이다"
    result_at_this_run: "6개 중 6개 통과"
  upstream_ref: "docs/METHODOLOGY.md §4.3"
  detail: PA.7

P1.7_compression_disabled_the_cache:
  human_counterpart: "PAPER.md §1.7"
  date: 2026-08-29
  source: results/20260829-test-generation-ABC.md
  run_id: 20260829T050941Z-ABC-4e64c4
  significance: "캐시가 실제로 켜진 첫 과제 계열이고, 압축이 그것을 껐다"
  conditions: {models: [gpt-5.4], tokenizer: unverified, run_date: 2026-08-29, repeats: 3,
               billing_mode: paygo, n_per_cell: 9}
  hypothesis_vs_observation:
    H4_as_written: "압축이 prompt cache 접두사 일치를 깨면 재쓰기 비용이 발생해 순효과가 음수가 될 수 있다"
    observed_mechanism: below_cache_minimum      # 접두사 불일치가 아니다
    cache_min_tokens: 1024
    compressed_input_tokens: "806~919"
    what_happened: "캐시가 아예 시작되지 않았다"
    not_what_happened: "재쓰기 요금이 붙었다"
    precise_statement: "재쓰기 비용이 붙은 것이 아니라 읽기 할인이 사라진 것"
    H4_text_unchanged: true             # 무엇을 예상했다가 무엇이 나왔는지가 기록의 내용이다
    prefix_mechanism_status: not_yet_observed
  table:
    - {metric: billable_input_tokens, lang: ko, A: 10500, B: 8247, change_pct: -21.5}
    - {metric: cache_read_tokens,     lang: ko, A: 4096,  B: 0,    change: "전부 사라짐"}
    - {metric: input_side_cost_usd,   lang: ko, A: 0.017034, B: 0.020618, change_pct: 21.0}
    - {metric: billable_input_tokens, lang: en, A: 9657,  B: 7401, change_pct: -23.4}
    - {metric: cache_read_tokens,     lang: en, A: 2048,  B: 0,    change: "전부 사라짐"}
    - {metric: input_side_cost_usd,   lang: en, A: 0.019534, B: 0.018503, change_pct: -5.3}
  headline: "토큰을 21.5% 줄였는데 그 토큰에 대한 청구액이 21.0% 올랐다 (한국어)"
  why: "캐시에서 읽던 토큰이 기본 입력가의 10분의 1로 청구되고 있었다"
  direction_splits_by_language: true    # ko +21.0% / en -5.3%
  total_cost_change: {en_pct: 1.4, ko_pct: 3.5, note: "출력 길이 흔들림이 섞여 있어 입력측 수치가 더 깨끗하다"}
  counterfactual_column_is_recalculation_not_estimate: true
  why_that_matters: "측정된 토큰 수를 공시 단가로 다시 계산한 것이다. 보고되지 않은 캐시 값을 채워 넣은 자리가 없다"
  conclusion_boundary:
    sayable: "압축은 캐시를 끄고, 끄면 손해가 날 수 있다"
    not_sayable: "압축은 손해다"
    rule: R14
  why_bounded_there:
    - id: 1
      what: call_pattern_favours_cache
      detail: "하네스가 같은 과제를 3회 연속 부른다. 1회차가 쓰고 2·3회차가 읽는다"
      consequence: "적중이 작업 종류의 성질이 아니라 실험 설계에서 나온다"
    - id: 2
      what: minimum_is_necessary_not_sufficient
      detail: "1,024 를 넘긴 test_generation_001_en(1,079)·test_generation_003_ko(1,086)가 세 회차 모두 적중 0"
      evidence_scope: "gpt-5.4 옵션 A 18건 중 캐시를 읽은 것은 6건"
    - id: 3
      what: deployments_report_cache_differently
      detail: "gpt-5-6-sol 은 프롬프트에서 3 토큰을 뺀 값을 그대로 보고(1,079 -> 1,076). gpt-5.4 는 1,024 단위로 끊어서 보고"
      consequence: "두 배포의 캐시 수치를 나란히 놓고 비율로 비교하지 않는다"
  remedy_differs_from_prefix_case:
    prefix_case: "압축 대상에서 접두사를 빼면 된다"
    size_case: "압축을 잘할수록 심해진다"
  procedure_added:
    what: "압축 전 크기와 압축 후 크기를 둘 다 캐시 최소 조건과 대 본다"
    why: "압축 전만 보고 「캐시가 켜지는 크기」라고 판단하면 압축한 조건에서는 조건이 달라져 있다"
  open_question: "어느 압축률에서 손익이 뒤집히는지"
  answered_by: compression_ratio_sweep    # P4.2
  does_not_apply_to: [baseline_A, compression_AB, cheap_model_C, tool_verification]
  why_not: "그 네 실행은 무압축에서도 캐시가 켜진 적이 없어 「전부 캐시가 걸리지 않은 호출」이 그대로 맞다"
  cache_write_tokens:
    gpt-5.4: not_reported
    gpt-5.4-mini: not_reported
    gpt-5-6-sol: reported
    pricing_closes_anyway: "두 배포는 공시 단가에 캐시 쓰기 메터가 없다 (할증 없음, 기본 입력가)"
    no_estimate_made: true
  upstream_ref: ["docs/METHODOLOGY.md §3 H4", "docs/METHODOLOGY.md §9.1-3"]
  detail: PA.7

P1.8_tool_verification_findings:
  human_counterpart: "PAPER.md §1.8"
  renumbered_from: P1.6                # 2026-08-29. 사람 판의 절 번호와 1:1 을 지킨다
  rule_ids_below_belong_to: docs/TOOL-GUIDE.agent.md    # R16·R17 은 그 문서의 규칙이다
  rule_id_note: "이 문서 자체의 규칙은 P0.citation_rules 의 R1~R14 다. 번호 공간이 다르다"
  findings:
    - id: F1
      finding: "어느 도구도 청구서를 재지 않는다"
      detail: "자체 보고 단위가 도구마다 다르고(5가지 모양), 넷 중 어느 것도 청구 토큰으로 바로 옮길 수 없다"
    - id: F2
      finding: "로컬 계산과 청구서 사이에 일정한 차이가 있다"
      value: "+10"
      constancy: "누적 88줄 · 압축기 13종 전부"
      usable_for: "로컬 계산을 청구 대리값으로 쓸 수 있다"
      not_evidence_of: same_tokenizer
    - id: F3
      finding: "우리 fixture 에 연속 중복 줄이 없다는 것이 제3자 도구로 독립 확인됐다"
      how: "한 도구의 반복 탐지 관문이 k=1 에서 안 열리고, 같은 로그를 두 번 이어 붙이자 열렸다"
      bias_direction: "우리 절감률이 낮게 나오는 방향"
      upstream_ref: "docs/METHODOLOGY.md §9.2-5"
    - id: F4
      finding: "되돌릴 수 있는지를 실제로 되돌려 확인한 도구는 하나뿐이다"
      roundtrip_bytes: 10379
      byte_identical: true
      added_or_missing_bytes: 0
      rule: R16                          # docs/TOOL-GUIDE.agent.md 의 규칙
      others: "되돌림 경로가 없거나(not_applicable) 시험 대상이 되지 못했다"
    - id: F5
      finding: "안전장치는 「경고했다」이지 「막았다」가 아니다"
      fired_and_observed: 3
      blocks_call: false
      decision_owner: model
      accuracy_of_that_decision: not_measured
      rule: R17                          # docs/TOOL-GUIDE.agent.md 의 규칙

P1.9_rerun_variance_measured:
  human_counterpart: "PAPER.md §1.9"
  date: 2026-08-29
  source: results/20260829-rerun-variance.md
  answers: P1.5.2.changes_next_step      # 「폭 자체를 재는 것이 먼저다」의 실행
  run_ids: [20260829T072945Z-ABC-4e64c4, 20260829T074130Z-ABC-4e64c4,
            20260829T075248Z-ABC-4e64c4, 20260829T080343Z-ABC-4e64c4,
            20260829T081423Z-ABC-4e64c4, 20260829T082504Z-ABC-4e64c4]
  conditions: {models: [gpt-5.4, gpt-5.4-mini], tokenizer: unverified, run_date: 2026-08-29,
               temperature: 0.0, seed: 20260824, max_completion_tokens: 4096,
               billing_mode: paygo, repeats_per_run: 3, runs: 6,
               records_per_run: 162, records_total: 972, call_errors: 0,
               judges: {code_review: locations_v2, debugging: locations_v2,
                        test_generation: run_generated_tests_v1}}
  design_choice:
    what: "실행마다 반복 3회로 두고 실행 수를 6 으로 늘렸다"
    rejected: "한 실행에서 --repeats 18"
    why_rejected: |
      하네스가 같은 과제를 연달아 부르므로 반복 3회는 캐시 쓰기 1 + 읽기 2 이고,
      18회로 늘리면 쓰기 1 + 읽기 17 이 되어 흔들림과 무관한 이유로 비용이 내려간다.
      회차별 통과 수를 기존 실측의 36건 눈금과 그대로 견주기 위한 이유도 있다.
  failures:
    total: 21
    by_cell:
      - {reason: missing_required, records: 15, option: C, lang: en, task: debugging_002_en}
      - {reason: syntax_error,     records: 5,  option: B, lang: ko, task: test_generation_001_ko}
      - {reason: missing_required, records: 1,  option: C, lang: ko, task: debugging_002_ko}
  cells_flat_across_all_six: 15          # 18 칸 중
  cells_that_moved: 3
  variance_model:
    expected_sd_definition: "호출이 서로 독립일 때(포아송-이항) 실행 하나의 통과 수가 가질 표준편차"
    ratio_definition: observed_sd / expected_sd
    ratio_near_1_means: call_level_randomness
    ratio_well_above_1_would_mean: run_level_factor
    why_it_matters: "실행 단위 요인이면 반복을 늘려도 안 좁혀지고 조건을 통제해야 한다. 호출 단위면 반복으로 좁혀진다"
    verdict: call_level_randomness
    bias_caveat: |
      기대 폭의 통과 확률을 이 데이터에서 뽑았으므로 기대 폭이 낮게 잡히는 쪽으로
      치우쳐 있다. 1 을 조금 넘는 것(1.03)을 실행 단위 요인의 근거로 읽지 않는다.
  moving_cells:
    - {option: B, lang: ko, family: test_generation, per_run: [7,9,8,9,8,8],
       observed_sd: 0.75, expected_sd: 0.78, ratio: 0.97,
       half_width_95_pp: 6.9, reps_for_5pp: 35, reps_for_10pp: 9}
    - {option: C, lang: en, family: debugging, per_run: [7,6,7,7,6,6],
       observed_sd: 0.55, expected_sd: 0.65, ratio: 0.85,
       half_width_95_pp: 5.7, reps_for_5pp: 24, reps_for_10pp: 6}
    - {option: C, lang: ko, family: debugging, per_run: [8,9,9,9,9,9],
       observed_sd: 0.41, expected_sd: 0.40, ratio: 1.03,
       half_width_95_pp: 3.5, reps_for_5pp: 9, reps_for_10pp: 3}
  pooled_by_language:                    # 위치 판정 계열(코드 리뷰 + 디버깅) 합산
    - {option: C, lang: en, half_width_95_pp: 2.9}
    - {option: C, lang: ko, half_width_95_pp: 1.8}
  flat_cells_get_no_reps_calculation:
    value: true
    why: "그 0 은 「이 표본에서 안 갈렸다」이지 「갈릴 수 없다」가 아니고, 폭을 추정할 재료가 없다"
  cost_per_passed_task_decomposition:
    numerator: "그 실행이 쓴 비용 전부"
    denominator: pass_count
    numerator_spread_all_18_cells_pct: "2.2~13.4"
    numerator_moves_only_with: output_length
    rows:
      - {option: B, lang: ko, family: test_generation, cost_per_passed_spread_pct: 25.7, numerator_spread_pct: 3.8, pass_rate_delta_pp: 22.2}
      - {option: C, lang: en, family: debugging,       cost_per_passed_spread_pct: 20.1, numerator_spread_pct: 5.0, pass_rate_delta_pp: 11.1}
      - {option: C, lang: ko, family: debugging,       cost_per_passed_spread_pct: 18.8, numerator_spread_pct: 6.1, pass_rate_delta_pp: 11.1}
      - {cells: "분모가 고정인 나머지 15칸", cost_per_passed_spread_pct: "2.2~12.9", numerator_spread_pct: "2.2~12.9", pass_rate_delta_pp: 0.0}
    conclusion: "이 지표를 못 쓰게 만들던 것은 비용 쪽 잡음이 아니라 통과 수 쪽 잡음이다"
  paired_same_model_comparison:
    method: "같은 run_id 안에서 옵션 A 를 뺀 뒤 차이 자체의 95% 구간. 자유도 5 의 t 분포(t=2.571)"
    why_paired: "같은 회차 안에서 빼면 그날 두 옵션에 공통으로 걸린 흔들림이 상쇄된다"
    model: gpt-5.4                       # 양쪽 같은 모델
    citable: true                        # DO-NOT-CITE 는 모델이 다른 비교에 걸린다
    rows:
      - {family: debugging,       lang: en, pass_rate_delta_pp: 0.0,  pass_rate_ci: [0.0, 0.0],
         cost_per_passed_delta_pct: -5.8, ci: [-9.2, -2.4], crosses_zero: false}
      - {family: debugging,       lang: ko, pass_rate_delta_pp: 0.0,  pass_rate_ci: [0.0, 0.0],
         cost_per_passed_delta_pct: -4.4, ci: [-7.6, -1.2], crosses_zero: false}
      - {family: test_generation, lang: en, pass_rate_delta_pp: 0.0,  pass_rate_ci: [0.0, 0.0],
         cost_per_passed_delta_pct: 4.2,  ci: [0.4, 8.0],   crosses_zero: false}
      - {family: test_generation, lang: ko, pass_rate_delta_pp: -9.3, pass_rate_ci: [-18.0, -0.5],
         cost_per_passed_delta_pct: 16.8, ci: [5.8, 27.8],  crosses_zero: false}
    headline: "압축의 효과가 과제 계열에 따라 부호가 갈린다"
    cleanest_row:
      which: {family: test_generation, lang: en}
      why: "여섯 회차 모두 양쪽 9/9 라 분모가 완전히 같은데 압축한 쪽이 4.2% 비쌌다"
      reading: "순수하게 비용 쪽이고 품질을 대가로 치른 것이 아니다"
    overlaps_with: P1.7                  # 부호가 갈리는 자리가 캐시와 겹친다
    overlap_detail: "디버깅은 압축 전에도 캐시 최소 조건 아래라 끌 캐시가 없었고, 테스트 생성은 압축 전에 캐시가 켜져 있었다"
    option_C_rows_excluded:
      why: "통과 1건당 비용의 분모가 통과 수인데 모델이 다른 옵션 사이의 통과율은 인용하지 않는다"
      values_exist_in: results/20260829-rerun-variance-tables.md
  cache_hit_is_itself_a_variance_source:
    billable_input_tokens_moved: false   # 972건 내내 1 토큰도
    input_side_cost_moved: true
    cause: "회차마다 캐시에서 읽은 토큰이 다르다"
    cache_read_tokens_per_run:
      - {option: A, lang: en, family: test_generation, per_run: [1024, 1024, 2048, 2048, 2048, 2048]}
      - {option: A, lang: ko, family: test_generation, per_run: [4096, 4096, 5120, 5120, 4096, 4096]}
    input_side_cost_spread_pct: {A_en: 11.1, A_ko: 14.5, B_en: 0.0, B_ko: 0.0}
    compressed_spread_is_zero_because: "캐시가 한 번도 안 걸려서다. 108건의 압축 호출 전부 적중 0"
    not_because: stability
    warning: "「입력 토큰이 같으니 입력 비용도 같다」로 계산하면 틀린다"
  cache_result_reconfirmed_at_6x:
    source_single_run: P1.7
    rows:
      - {lang: en, billable_input_token_change_pct: -23.4, cache_read: "10240 -> 0",
         input_side_cost_change_pct: -8.9, single_run_was_pct: -5.3}
      - {lang: ko, billable_input_token_change_pct: -21.5, cache_read: "26624 -> 0",
         input_side_cost_change_pct: 26.8, single_run_was_pct: 21.0}
    conclusion_boundary:                 # 표본이 6배가 되어도 경계는 그대로다
      sayable: "압축은 캐시를 끄고, 끄면 손해가 날 수 있다"
      not_sayable: "압축은 손해다"
      rule: R14
    call_pattern_still_favours_cache: true
  compressed_only_failure:
    task: test_generation_001_ko
    option_A_uncompressed: {per_run: ["3/3","3/3","3/3","3/3","3/3","3/3"], total: "18/18"}
    option_B_compressed:   {per_run: ["1/3","3/3","2/3","3/3","2/3","2/3"], total: "13/18"}
    reason: syntax_error
    all_five_identical: true
    detail: "닫는 괄호를 하나 더 씀 — `page_range(10, 3, 0))`"
    finish_reason: stop
    only_syntax_errors_in_all_972: true
    supersedes:
      record: results/20260829-test-generation-ABC.md
      section: "§4.3"
      prior_reading: "압축과 무관한 형태이며, 한 건 차이를 조건 차이로 읽지 않는다"
      why_superseded: "그 판단은 표본 하나에서 나왔다. 여섯 번 돌리자 5/18 대 0/18 이고 다섯 번이 글자까지 같다"
      published_values_unchanged: true   # R11
    sayable: "이 fixture 에서 압축 조건에만 나타나는 재현되는 실패가 있다"
    not_sayable: "왜 그런지. 압축된 도구 출력의 무엇이 이 괄호를 만드는지 이 기록은 설명하지 못한다"
    not_via: "「압축이 근거를 지웠다」 경로. 그 회차의 정의–사용 쌍은 온전했다"
    different_in_kind: "결함을 못 잡은 것이 아니라 코드가 파싱되지 않은 것이다"
    do_not_read_as: "압축이 이해를 망쳤다"
    without_this_fixture: "압축 조건의 테스트 생성 통과율은 여섯 회차 모두 만점"
  what_these_six_runs_cannot_answer:
    - {id: 1, what: cross_day_variance,
       detail: "여섯 실행이 56분 안에 몰려 있다. 08-27 과 08-28 사이의 17/36 -> 16/36 은 여기서 재지 못한다"}
    - {id: 2, what: cache_exposure_comparability,
       detail: "여섯 회차의 반복 구조가 같아서, 반복 횟수가 다른 실행과 캐시 수치를 비교할 수 없다"}
    - {id: 3, what: flat_cells,
       detail: "폭이 0 인 칸이 대부분이고 그 0 은 관측이지 결정론의 증거가 아니다"}
    - {id: 4, what: expected_sd_bias,
       detail: "통과 확률을 같은 데이터에서 뽑았다. ratio 가 1 을 조금 넘는 것은 실행 단위 요인의 근거가 아니다"}
    - {id: 5, what: mechanism_of_the_extra_paren,
       detail: "재현된다는 사실만 있고 기제가 없다"}
    - {id: 6, what: determinism,
       detail: "temperature=0.0 과 seed 를 넣고도 결정론이 아니다. 이 배포는 두 설정을 받기만 한다"}
  does_not_open:
    which: cross_model_pass_rate
    why: "P2.3 의 나머지 두 갈래(판정기가 관대할 수 있음 · 판정기가 못 잡는 손상)가 그대로다"
  upstream_ref: ["docs/METHODOLOGY.md §9 머리말", "docs/METHODOLOGY.md §9.1-3",
                 "docs/METHODOLOGY.md §9.1-4", "docs/METHODOLOGY.md §9.3-11",
                 "docs/METHODOLOGY.md §9.3-12"]

P1.10_compression_ratio_intervals:
  human_counterpart: "PAPER.md §1.10"
  source: results/20260830-compression-ratio-sweep.md
  added: 2026-08-30
  conditions:
    models: [gpt-5-6-sol, gpt-5.4]
    tokenizer: unverified
    run_date: 2026-08-30
    task_family: compression_sweep
    fixtures: {ko: 3, en: 3, total: 6}
    intensity_axis: [uncompressed, structural_l1, structural_l2, structural_l3,
                    structural_l4, structural_l5, structural_l6]
    repeats_per_run: 3
    billing_mode: paygo
    reporting_tier: 3
    primary_records: 252
    boundary_records: 288
    sample_n: 540
    errors: 0
    spend_usd: 11.7060
  billable_token_compression_ratio:
    stage_5: {en: 3.46, ko: 3.29}
    stage_6: {en: 5.89, ko: 6.08}
    stage_6_gap_vs_byte_pct: {en: 15.0, ko: 21.4}
  breakeven:
    prefix_share:
      values: {gpt-5-6-sol: 4.42, gpt-5.4: 5.03}
      question_answered: "캐시 가능한 앞부분을 압축이 깨뜨릴 때 필요한 압축비"
      mechanism_observed_in_this_run: false
    reuse_count:
      reuse_count_in_this_run: 3
      values: {gpt-5-6-sol: 2.07, gpt-5.4: 2.50}
      question_answered: "입력이 최소 길이 아래로 내려 캐시가 시작되지 않을 때 필요한 압축비"
      mechanism_observed_in_this_run: true
    must_not_merge: true
  cache_loss_cost_reversal:
    ko:
      stages: "5 -> 6"
      compression_ratio: "3.29 -> 6.08"
      ratio_multiplier: 1.85
      input_side_saving_pct: "-69.6 -> -66.0"
      change_pp: 3.6
      required_ratio: 6.81
      actual_ratio: 6.08
      crossed_breakeven: false
    en:
      stages: "4 -> 5"
      required_ratio: 3.33
      actual_ratio: 3.46
      crossed_breakeven: true
      input_side_saving_pct: "-37.7 -> -40.3"
      improvement_pp: 2.6
  cache_minimum_crossing:
    stages: "4 -> 5"
    en_fixtures_cache_disabled: "3/3"
    ko_fixtures_cache_remained_enabled: "3/3"
    over_minimum_but_never_hit:
      deployment: gpt-5.4
      cells: [compression_sweep_002_ko, compression_sweep_003_ko]
      input_tokens: [1089, 1029]
      runs_reproduced: 3
      calls_each: 9
  boundary_quality:
    n_per_cell: 27
    judge: run_generated_tests
    rows:
      - {model: gpt-5-6-sol, lang: en, stage_4: "9/27", stage_5: "1/27", stage_6: "22/27"}
      - {model: gpt-5-6-sol, lang: ko, stage_4: "9/27", stage_5: "4/27", stage_6: "24/27"}
      - {model: gpt-5.4, lang: en, stage_4: "27/27", stage_5: "9/27", stage_6: "23/27"}
      - {model: gpt-5.4, lang: ko, stage_4: "26/27", stage_5: "22/27", stage_6: "27/27"}
    valley_at_stage_5: "3/4 deployment-language cells"
    cross_deployment_comparison_citable: false
    do_not_cite_ref: DO-NOT-CITE.items[cross_model_pass_rate_any]
  cost_per_passed_task:
    stage_6_lowest_in_all_cells: true
    cells: "2 deployments x 2 languages"
    compare_within_same_deployment_only: true
  reference_pair_axis:
    maximum_dangling_stage: 5
    lowest_pass_rate_stage: 5
    stages_overlap: true
    stage_6: {dangling: 0, both_lost: 27, pass_rate_recovered: true}
    leading_indicator_supported: false
    reading: "끊김이 최대인 강도와 통과율 최저 강도는 겹치지만 6단계에서 끊김 0 과 통과율 회복이 함께 나온다"
  limitations:
    - {id: cache_contamination, deployment: gpt-5.4, primary_cells: 42,
       contaminated_cells: 28, read_stage_effect_from: ["캐시 없다면 열", gpt-5-6-sol]}
    - {id: reuse_count_is_design_value, reuse_count: 3}
    - {id: tokenizer_unverified, confirmation_number: 5,
       billable_input_token_differences_across_deployments: 0, records: 540}
    - {id: coarse_intensity_axis, gap: "stage 4 1.61x -> stage 5 3.46x"}
    - {id: single_date, run_date: 2026-08-30}
```

---

## P2. 제약 조건

```yaml
P2.0_meta:
  human_counterpart: "PAPER.md §2"
  carry_with_results: true
  removable: false
  single_run_disclaimer: "본 실측은 단일 실행 기준이며(model / tokenizer / run_date 명시), 반복 측정과 편차는 다음 공유에 포함한다"
  single_run_disclaimer_verbatim: true    # 문장을 고치지 않는다. 아래는 범위를 적은 것이지 대체가 아니다
  repeat_measurement_scope:               # 2026-08-29
    done_for: "조건 한 조합 — 같은 명령 6회 × 162건 = 972건 (P1.9)"
    everything_else: single_run
  upstream: "docs/METHODOLOGY.md §9"

P2.1_measurement_conditions:
  human_counterpart: "PAPER.md §2.1"
  threats:
    - id: M1
      threat: tokenizer_unverified
      detail: "대상 모델은 정해졌지만 어떤 토크나이저를 쓰는지 확인할 방법이 없다"
      recorded_as: unverified
      reading: "이름을 모르는 채로 낸 비율이다"
      extra_finding: "배포 3개가 16개 과제 전부에서 입력 토큰이 1도 다르지 않았다 (같은 계열)"
      consequence: "H1 의 「토크나이저에 따라 달라진다」 부분은 이 실행들로 확인되지 않았다"
      other_family_signal: {en: "558 -> 564", ko: "605 -> 594", n: 2, direction: "언어별로 반대", is_measurement: false}
      fourth_confirmation:              # 2026-08-29. 세 번째 과제 계열
        run: test_generation_ABC
        fixtures: 6
        input_tokens: [1079, 1138, 1002, 1168, 1246, 1086]
        differed_between_deployments: 0
        reading: "과제 계열을 바꿔도 같은 계열 배포끼리는 같은 값이 나온다. H1 의 토크나이저 항은 그대로 미확인"
        moves_only_when: "다른 계열 배포를 옵션에 연결한 뒤"
    - id: M2
      threat: output_length_not_controllable
      detail: "이 배포들은 출력 길이 관련 설정을 받지 않는다"
      observed_variance: "같은 과제 3회에서 출력 토큰 최대 2배"
      consequence: "총 청구액 비교는 그날 모델이 얼마나 길게 썼는지를 상당 부분 반영한다"
      mitigation: "언어 대조를 입력 쪽 금액으로 낸다"
    - id: M3
      threat: cache_effect_measured_in_two_families_only  # 2026-08-29. 이전: cache_effect_unverified
      previous_detail: all_cold
      previous_consequence: "H4 는 아직 건드리지도 못했다"
      status_2026_08_29: partially_measured
      measured_in_2026_08_29: test_generation_ABC
      status_2026_08_30: partially_measured
      measured_in_2026_08_30: [test_generation_ABC, compression_sweep]
      not_measured_in: [baseline_A, compression_AB, cheap_model_C, tool_verification]
      why_not_transferable:
        - "두 실행의 호출 방식이 캐시에 유리하다 (같은 과제 3회 연속)"
        - "배포마다 캐시 토큰을 보고하는 방식이 달라 비율로 비교할 수 없다"
        - "각 도구의 「캐시와의 상호작용」 서술은 설계에서 읽은 것이지 실측이 아니다"
      H4_half_still_open: cache_prefix_break_rewrite_cost
      reconfirmed_at_6x:                 # 2026-08-29. 표본을 6배로 키워도 같은 방향
        ref: P1.9
        input_side_cost_change_pct: {en: -8.9, ko: 26.8}
        single_run_was_pct: {en: -5.3, ko: 21.0}
        conclusion_boundary_unchanged: true
      ref: [P1.10, P1.7]
    - id: M4
      threat: small_sample
      repeats_per_task: 3
      not_claimed: statistical_significance
      first_goal: "방향과 재현 절차"
      addendum_2026_08_29:               # 반복은 3 그대로 두고 실행 수를 늘렸다
        design: {repeats_per_run: 3, runs: 6, records_total: 972}
        why_not_repeats_18: "한 실행 안에서 반복을 올리면 캐시 읽기가 늘어 흔들림과 무관한 이유로 비용이 내려간다"
        measured_half_width_95_pp: "3.5~6.9"     # 움직인 3칸에서만
        reps_needed_for_5pp: "9~35"
        variance_is: call_level_randomness
        run_level_factor_visible: false
        consequence: "반복을 늘리는 것으로 좁혀진다. 조건 통제가 아니라 표본 크기 문제다"
        still_not_claimed: statistical_significance
        ref: P1.9
    - id: M5                             # 2026-08-29 추가
      threat: cache_hit_varies_between_runs
      detail: "청구 입력 토큰이 972건 내내 1 토큰도 안 움직이는데 캐시 적중은 회차마다 갈린다"
      cache_read_tokens_observed: {en: "1024 또는 2048", ko: "4096 또는 5120"}
      input_side_cost_spread_pct: {A_en: 11.1, A_ko: 14.5}
      warning: "「입력 토큰이 같으니 입력 비용도 같다」로 계산하면 틀린다"
      affects: [input_side_cost, cost_per_passed_task_numerator]
      not_observed_in: compressed_condition
      why_not_there: "압축 조건은 캐시가 한 번도 안 걸려 폭이 0 이다. 안정적이어서가 아니다"
      ref: P1.9

P2.2_data:
  human_counterpart: "PAPER.md §2.2"
  threats:
    - id: D1
      threat: synthetic_data_bias
      likely_direction: "압축 이득이 과소 추정될 가능성이 크다"
      why: "도구 출력의 장황함·반복성은 실환경이 더 심한 경향"
      concrete_evidence: "우리 로그에 연속 중복 줄이 한 건도 없어 반복 라인 축약 규칙이 한 번도 발화하지 않았다"
    - id: D2
      threat: translation_pair_bias
      detail: "한쪽이 다른 쪽의 문형을 따라간다"
    - id: D3
      threat: no_single_korean_premium
      evidence: "+2.6% vs +13.1%"
      ref: P1.1
    - id: D4
      threat: rules_written_against_this_fixture
      consequence: "여기서 나온 절감률은 낙관 방향으로 치우쳐 있다고 보아야 한다"
      reverse_direction_case:            # 2026-08-29
        threat: fixture_written_against_this_compressor
        applies_to: test_generation
        what: "압축기가 먼저 있는 상태에서 과제를 만들고, 압축이 줄일 것이 있도록 같은 키를 가진 객체 배열을 일부러 넣었다"
        saving_range_under_that_premise: "16.97~29.17%"
        same_kind_of_optimism: false     # 규칙이 먼저인 것과 데이터가 먼저인 것은 다르다
        rule: "어느 쪽이 먼저였는지를 실행 기록에 적는다. 적어 두지 않으면 구분되지 않는다"
        ref: [P1.7, PA.7]

P2.3_judging:
  human_counterpart: "PAPER.md §2.3"
  threats:
    - id: J1
      threat: judge_too_lenient
      detail: "형식만 맞고 내용이 부실한 응답을 통과시킬 수 있다"
      observed: not_yet
      addressed: partially_2026_08_29     # 이전 값 false
      closed_for: [test_generation]
      how: "실행 기반 판정 — 답을 실제로 돌린다 (P1.6)"
      evidence: "「경계 조건을 검사한다」고 적어 놓기만 한 답 7건이 defect_survived 로 떨어졌다"
      still_open_for: [code_review, debugging]
      why_still_open: "그 두 계열의 판정기는 규칙 매칭이고, 답이 실행 가능한 코드가 아닌 과제에는 이 방법을 쓸 수 없다"
    - id: J2
      threat: judge_too_strict
      detail: "답이 가리키는 위치까지 정확히 요구한다"
      observed: first
      consequence: "그런 통과율은 과제 수행 능력이 아니라 다른 것을 재고 있다"
      addressed: 2026-08-29
      how: "줄 번호 ±2 + 근거 인용 요구 (P1.5.1)"
      outcome: "고치고 보니 코드 리뷰 0% 의 원인은 여기가 아니었다 (P1.5.3)"
    - id: J3
      threat: judge_robustness_unknown_until_one_option_changes
      ref: P1.5
      addendum_2026_08_29:
        what: "옵션을 바꾸지 않아도 값이 움직인다"
        evidence: "같은 모델을 같은 판정기로 다시 부르니 통과율이 1점 달라졌다"
        size: "판정 기준을 고쳐서 얻은 변화와 같은 크기"
        ref: P1.5.2
      addendum_2:                        # 2026-08-29 뒤. 폭을 재고 나서
        what: "폭은 쟀고, 이 항목은 그것으로 풀리지 않는다"
        measured_half_width_95_pp: "3.5~6.9"
        variance_is: call_level_randomness
        still_blocked: cross_model_pass_rate
        why_still_blocked: "이 절의 J1(관대할 수 있음)과 J4(판정기가 못 잡는 손상)가 그대로다"
        what_opened_instead: same_model_cost_per_passed_task
        ref: P1.9
    - id: J4
      threat: quality_damage_only_visible_through_judge
      invisible_damage: [뉘앙스_소실, 근거_약화]
      reference_pair_placement: implemented_2026_08_29    # 이전 값 not_yet_implemented
      what_it_counts: [intact, dangling, use_lost, both_lost]
      mixed_with_pass_fail: false
      still_missing: null                # 채워졌다. 아래 same_run_record 참조
      same_run_record:                   # 2026-08-29 이후. 이전 값: "함께 낸 기록이 없다"
        exists: true
        run: test_generation_ABC
        both_axes_in_same_record: true
        relationship_visible: false
        why_not: "그 압축률에서 선언한 6쌍이 전부 온전해 끊김이 0 이었다. 0 이면 통과율과 대 볼 것이 없다"
        needs: compression_ratio_sweep
        ref: [P1.6, PA.7]
      design_confirmed_early:            # 앞당겨 확인된 것
        what: "판정기가 참조 쌍 필드를 읽지 않는다는 설계가 실제로 지켜진다"
        evidence: "압축 조건의 실패 1건(문법 오류)이 난 회차의 참조 쌍은 온전했다"
        why_it_matters: "두 축을 섞었다면 압축 손상으로 잘못 세었을 자리다"
      leading_indicator_claim_verified: false
      reverse_case_2026_08_29:           # 판정기가 잡기는 했는데 잡은 것이 무엇인지 모른다
        what: "압축 조건에만 재현되는 실패가 있는데 기제를 모른다"
        counts: {compressed: "5/18", uncompressed: "0/18"}
        judge_caught_it: true
        mechanism_known: false
        not_via_reference_pair: "그 회차의 정의–사용 쌍은 온전했다"
        direction: "이 갈래는 판정기가 못 잡는 손상이 아니라 잡았는데 해석이 안 되는 손상이다"
        ref: P1.9
      ref: [PA.6, PA.7]

P2.4_citation:
  human_counterpart: "PAPER.md §2.4"
  threats:
    - id: C1
      threat: preprint_status_unmarked
      rule: "동료 평가를 거치지 않은 원고는 그 상태를 함께 적고, 초록만 확인한 것과 전문을 확인한 것을 구분한다"
    - id: C2
      threat: numbers_quoted_without_conditions
      rule: "model / tokenizer / run_date / sample_n 을 떼고 옮기면 틀린 말이 된다"

P2.5_tool_verification:
  human_counterpart: "PAPER.md §2.5"
  threats:
    - id: TV1
      threat: one_or_two_paths_per_tool
      examples: ["하위 명령 28개 중 2개", "전용 필터 71개 중 0개"]
      consequence: "「이 도구는 …」으로 시작하는 서술은 그 경로 하나를 말한 것이다"
      upstream: [T27, T36]
    - id: TV2
      threat: built_from_source_not_distributed_binary
      cause: "배포판이 이 기기에서 실행되지 않았다"
      consequence: "그 절의 수치는 우리 빌드의 값이다"
      upstream: T25
    - id: TV3
      threat: low_korean_ratio_in_compressed_span
      range: "4.5~23.7%"
      rest_is: [스택_추적, 로그, 소스_발췌]
      consequence: "줄인 것은 한국어 작업 종류이지 한국어 문장이 아니다"
      monotone_case: "한 도구에서 줄일수록 한글 비중이 떨어졌다 (23.7% -> 4.0% -> 2.2%)"
      cause: "남기는 규칙이 오류 표시와 타임스탬프를 고르는데 그 부분이 라틴 문자다"
```

---

## P3. 과금 방식별 기대 효과의 정의와 해석

```yaml
P3.0_status:
  human_counterpart: "PAPER.md §3"
  derived: true
  measured: false
  our_records_billing_mode: paygo    # 전부
  provisioned_throughput_measured: false

P3.1_two_billing_modes:
  human_counterpart: "PAPER.md §3.1"
  modes:
    - id: paygo
      name_ko: 종량제
      what: "쓴 토큰만큼 청구된다"
      expected_effect: 청구액_감소
      comparison_axis: cost_per_passed_task
    - id: ptu
      name_ko: 예약_처리량
      what: "처리 용량을 미리 사 두고 용량 요금을 낸다. 토큰을 덜 써도 용량 요금은 그대로다"
      expected_effect: 같은_용량_안의_처리량_여유
      comparison_axis: passed_tasks_per_capacity_unit

P3.2_paygo_ceiling:
  human_counterpart: "PAPER.md §3.2"
  formula: "총 청구액 절감 상한 = (입력이 청구액에서 차지하는 몫) x (입력 토큰 절감률)"
  inputs:
    source_records: [results/20260827-baseline-A-target.jsonl, results/20260827-compress-B-target.jsonl]
    filter: "task_family != tokens_per_word"
    n_records: 36
    input_cost_usd_A: 0.066367
    output_cost_usd_A: 0.130425
    input_share_of_cost_pct: 33.7
    input_token_saving_pct: 15.69
  ceiling_pct: 5.29
  ceiling_assumes: "출력이 전혀 늘지 않았을 때"
  observed_below_ceiling: "ko -1.7% / en -2.5%"
  gap_cause: output_length_variance     # 압축과 무관. P2.1 M2
  what_moves_this_ceiling: "압축 기법이 아니라 모델의 입출력 단가 비율"

P3.3_ptu_ceiling:
  human_counterpart: "PAPER.md §3.3"
  formula: "용량 절감 상한 = 입력토큰 / (입력토큰 + w x 출력토큰) x (입력 토큰 절감률)"
  w_def: "출력 토큰 1개가 소모하는 입력 토큰 환산량. 프로바이더 계약이 정한다"
  w_known_to_us: false
  inputs:
    input_tokens_A: 26547
    output_tokens_A: 8695
    input_token_saving_pct: 15.69
  table:
    - {w: 1, input_share_of_capacity_pct: 75.3, ceiling_pct: 11.8}
    - {w: 2, input_share_of_capacity_pct: 60.4, ceiling_pct: 9.5}
    - {w: 3, input_share_of_capacity_pct: 50.4, ceiling_pct: 7.9}
    - {w: 4, input_share_of_capacity_pct: 43.3, ceiling_pct: 6.8}
    - {w: 6, input_share_of_capacity_pct: 33.7, ceiling_pct: 5.3, note: "이 모델의 가격비와 같은 지점"}
  findings:
    - id: PT1
      finding: "같은 압축이 예약 처리량에서 최대 2.2배 값이 된다 (w=1 에서 11.8% vs 종량제 5.3%)"
      cause: "종량제는 입력을 가격으로 할인해 세는데(출력이 6배 비싸 입력 몫이 작아진다) 용량 계산은 그만큼 할인하지 않는다"
    - id: PT2
      finding: "환산비가 가격비와 같아지는 지점에서 두 상한이 정확히 만난다"
      price_ratio: 6.0
      convergence_at_w: 6
      coincidence: false
      structural_parallel: "PF.3.3 의 손익분기가 상수가 아니라 alpha 의 함수였던 것과 같은 구조"
  conclusion: "「예약 처리량에서 압축이 몇 퍼센트 이득이냐」에 하나의 답이 없다. 상한은 계약의 환산비가 정하는 함수다"

P3.4_do_not_say:
  human_counterpart: "PAPER.md §3.4"
  items:
    - "위 표는 계산이고 실측이 아니다. 우리 측정 기록은 전부 종량제다"
    - "환산비 w 를 우리가 아는 값으로 적지 않았다. 하나의 숫자가 아니라 함수로 적었다"
    - "종량제 단가로 계산한 비용 열을 예약 처리량 기록과 나란히 읽지 않는다"
    - "위 상한은 전부 「출력이 그대로일 때」의 값이다. 우리 압축은 입력 쪽만 건드린다"
  enforcement: "billing_mode 를 기록 필드로 남기고 리포트에서 경고를 낸다"
```

---

## P4. 지금 진행 중인 작업

```yaml
P4.1_completed_this_week:
  human_counterpart: "PAPER.md §4.1"
  items:
    - id: W1
      what: "신규 발굴 압축 도구 4종 설치·실행 검증"
      date: 2026-08-28
      tools_total_after: 8
      feeds: [PF.2, PA.4]
    - id: W2
      what: "아홉 번째 도구 갈래 조사 편입 — 선별 노출·복구형 캡슐 계층"
      date: 2026-08-29
      mechanism: "텍스트를 줄여 쓰는 대신 노출을 미루고 원문으로 돌아갈 길을 남긴다"
      why_first_response_ratio_fails: "내보내는 글 자체를 다시 쓰지 않으므로 첫 응답 압축률로는 판정이 서지 않는다"
      correct_metric: "되찾으러 가는 호출까지 포함한 세션 전체 토큰"
      evidence_level: doc_only
      executed: false
    - id: W3
      what: "판정 기준 보강 + 세 실행 재채점 + 저비용 모델 재실행"
      date: 2026-08-29
      judge: locations_v2
      published_values_unchanged: true      # R11
      side_by_side_in: PA.5
      feeds: [P1.5, P2.3, PA.5]
    - id: W4
      what: "정의–사용 쌍 소실 축 도입 + 첫 실측"
      date: 2026-08-29
      mixed_with_pass_fail: false
      states: [intact, dangling, use_lost, both_lost]
      headline:
        rule_based_compressor: "12쌍 중 끊김 0"
        independent_scoring_same_scope: "더 적게 줄이고도 12쌍 중 8쌍 손상"
      model_calls: 0
      feeds: [P2.3, PA.6]
    - id: W5
      what: "실행 기반 판정기 + 세 번째 과제 계열(테스트 생성) A·B·C 실측"
      date: 2026-08-29
      judge: run_generated_tests
      why: "앞의 두 계열은 답에 적힌 위치 표기를 보는 판정기라 답이 맞는지는 보지 못한다"
      pass_conditions: 2                 # 올바른 구현 전부 통과 + 심어 둔 결함 전부 잡음
      do_not_merge_with_earlier_pass_rates: true
      feeds: [P1.6, P2.3, PA.7]
    - id: W6
      what: "캐시를 처음 실제로 쟀다"
      date: 2026-08-29
      why_possible_now: "이 계열은 무압축 입력이 1,002~1,246 토큰이라 여섯 중 다섯이 캐시 최소 조건을 넘는다"
      headline: "압축이 여섯 전부를 최소 조건 아래로 내려 캐시를 껐다"
      H4_observed_with_different_mechanism: true
      feeds: [P1.7, P2.1, PA.7]
    - id: W7
      what: "같은 조건 6회 실행으로 재실행 흔들림 폭을 쟀다"
      date: 2026-08-29
      records: 972
      executes: P4.2.items[N1]
      headline_1: "흔들림이 호출 단위로 설명된다 (관측÷기대 0.85~1.03). 반복으로 좁힐 수 있다"
      headline_2: "같은 모델 안의 통과 1건당 비용 비교가 열렸다 — 분모가 여섯 회차 내내 고정인 조합이 있다"
      headline_3: "캐시 적중 자체가 회차마다 갈려 입력 쪽 청구액을 11~15% 움직인다"
      does_not_open: cross_model_pass_rate
      feeds: [P1.9, P2.1, P2.3, P4.2, PE]
    - id: W8
      what: "압축 강도 무압축·1~6단계 실행 + 경계 구간 추가 반복"
      date: 2026-08-30
      records: 540
      errors: 0
      headline_1: "청구 토큰 압축비가 최대 영어 5.89배·한국어 6.08배까지 올라갔다"
      headline_2: "한국어 5->6단계에서 압축비를 1.85배 올렸지만 입력 쪽 절감은 3.6퍼센트포인트 나빠졌다"
      headline_3: "통과율은 5단계에서 골을 만들고 6단계에서 회복했으며 네 칸 중 셋에서 재현됐다"
      reference_pair_leading_indicator: false
      cross_deployment_pass_rate_citable: false
      feeds: [P1.10, P4.2, PA.8, PE]

P4.2_next:
  human_counterpart: "PAPER.md §4.2"
  ordered: true
  reordered: 2026-08-30
  previous_reordered: 2026-08-29
  what_changed: "1번 반복 측정(W7)은 끝났고 3번 압축률 구간 실행(W8)도 끝났다. 머리는 계속 2번이고 번호는 유지한다"
  head_of_list_now: N2                   # N1 은 완료. 번호는 밀지 않는다
  numbering_not_shifted: true
  why_not_shifted: "다른 기록들이 이 번호로 이 목록을 가리킨다"
  items:
    - order: 1
      id: N1
      what: repeat_measurement
      status: done                       # 2026-08-29
      executed_at: P1.9
      why_first: "모델을 바꾸는 모든 비교가 여기에 걸려 있다"
      measures: "같은 조건 재실행에서 통과율이 흔들리는 폭"
      current_knowledge: "폭을 쟀다. 움직인 칸의 95% 반폭이 ±3.5~6.9퍼센트포인트이고 흔들림은 호출 단위다"
      superseded_knowledge: "흔들린다는 사실만 안다. 폭은 모른다"
      observed_swing: "17/36 -> 16/36 (과제 단위 3/3 -> 1/3)"
      same_size_as: judge_hardening_effect
      remaining: cross_day_variance
      why_remaining: "여섯 실행이 56분 안에 몰려 있어 날짜를 건너뛴 흔들림은 이 표본에 없다"
      did_not_unblock: [option_C_expansion, option_D, other_family_tokenizer_check]
      why_not_unblocked: "그 셋은 모델을 가로지르는 통과율에 걸려 있고, 그쪽은 P2.3 의 J1·J4 가 그대로다"
      unblocked_instead: same_model_cost_per_passed_task
      ref: [P1.5.2, P1.9]
    - order: 2
      id: N2
      what: code_review_failure_remainder
      question: "정답 지점 두 곳 중 한 곳을 빠뜨리는 것이 모델의 한계인지 과제 설계의 문제인지"
      dropped_side: definition_site
      blocks: code_review_pass_rate_citation
      ref: P1.5.3
    - order: 3
      id: N3
      what: compression_rate_sweep
      status: done                       # 2026-08-30
      executed_at: P1.10
      previous_state: "단일 지점 (약 1.19배)"
      current_state: "무압축·1~6단계, 총 540건"
      question: "손익분기(약 5.03배)를 넘는 지점이 실제로 존재하는지, 그 지점에서 품질이 버티는지"
      also_puts_in_same_table: reference_pair_integrity
      why: "그 축이 통과율보다 먼저 움직이는지가 「선행 지표」 주장의 검증이다"
      question_added_2026_08_29: "캐시 손익이 어느 압축률에서 뒤집히는지"
      why_added: "압축을 잘할수록 입력이 캐시 최소 조건에서 멀어진다 (P1.7)"
      result:
        nominal_prefix_breakeven_exceeded: true
        observed_mechanism_was_prefix_break: false
        observed_mechanism: below_cache_minimum
        quality_curve_monotonic: false
        reference_pair_leading_indicator: false
      remaining:
        - exact_cache_breakeven_compression_ratio
        - continuous_controls_for_intermediate_intensity
      why_remaining: "4단계 1.61배와 5단계 3.46배 사이에 중간 눈금이 없다"
      ref: [P1.10, PA.8]
    - order: 4
      id: N4
      what: cache_axis_measurement_remaining_half     # 2026-08-29 갱신
      previously: "아직 한 번도 건드리지 못한 축"
      measured_half: "압축이 입력을 최소 조건 아래로 내려 캐시를 끄는 쪽 (P1.7)"
      unmeasured_half: "입력이 최소 조건 위에 남은 채로 압축이 앞부분을 바꿀 때"
      unmeasured_half_is: original_hypothesis        # H4. 재쓰기 비용이 붙는 자리
      prerequisite_now:
        - "같은 실행에서 냉/온 호출을 분리한다"
        - "호출 순서가 캐시에 유리하지 않도록 설계를 바꾼다"
      previous_prerequisite_met: true                # fixture 를 1,024 위로 키우는 것
    - order: 5
      id: N5
      what: option_D
      hypothesis: "항상 좋아지지는 않는다 (H4)"
    - order: 6
      id: N6
      what: harness_axis
      current_state: "전부 직접 호출 (harness: none)"
    - order: 7
      id: N7
      what: other_family_tokenizer_check
      ref: P2.1.M1
    - order: 8
      id: N8
      what: external_control_execution
      detail: "상용 프록시 계열 도구를 우리 하네스에 붙여 같은 축으로 잰다"
      why_not_in_phase_1: "조건 정렬(계층·규칙·보고 단위)이 그 자체로 실험 설계 항목이다"
    - order: 9
      id: N9
      what: selective_disclosure_capsule_layer_execution
      blockers: [test_server_setup, session_level_aggregation_missing_in_harness]
      current_harness_granularity: per_call
      phase: 2
      scheduled: true
  completed_and_removed:
    - {was_order: 1, id: judge_criteria_hardening, done: 2026-08-29, outcome: "고쳤으나 선행 조건은 풀리지 않았다", ref: [P1.5.1, PA.5]}
    - {was_part_of: judge_criteria_hardening, id: reference_pair_placement, done: 2026-08-29, ref: PA.6}

P4.3_research_materials:
  human_counterpart: "PAPER.md §4.3"
  # 공개판에서 작업 저장소 경로를 그대로 가리키지 않는다. document.source_availability 참조
  docs:
    - {name: "조사 지도", path: docs/RESEARCH.md, contains: "압축 기법 지형도, 갈래별 근거와 출처, 전문 확인 기록, 조사 공백", distribution: shipped_with_public_release}
    - {name: "측정 방법", path: docs/MEASUREMENT.md, contains: "무엇을 어떻게 재는지의 규칙", distribution: shipped_with_public_release}
    - {name: "도구 설치·실행 안내서", contains: "도구 여덟 개를 실제로 깔고 돌려 본 기록", distribution: work_repository_only}
    - {name: "실행 기록 원본", contains: "모든 표의 출처. 호출 하나마다 한 줄", distribution: work_repository_only}
    - {name: "판정기·압축기 시험", contains: "판정 기준과 압축 규칙이 무엇을 지키는지 고정해 둔 것", distribution: work_repository_only}
  reproduction_procedure_shipped: true
  reproducibility: "자체 데이터와 모델 설정으로 같은 측정을 다시 돌릴 수 있는 형태로 정리하는 것이 산출물"
```

---

## PA. 부록 — 상세 표

```yaml
PA.1_baseline_pairs:
  human_counterpart: "PAPER.md 부록 A.1"
  conditions: {model: gpt-5.4, tokenizer: unverified, run_date: 2026-08-27, repeats: 3, billing_mode: paygo, cache: all_cold}
  cost_ratio_equals_token_ratio: true
  why: "캐시가 걸리지 않은 호출이라 입력이 한 갈래뿐"
  rows:
    - {task: code_review_001, byte_ratio: 1.052, token_ratio: 1.073, gap_pct: 2.0}
    - {task: code_review_002, byte_ratio: 1.071, token_ratio: 1.123, gap_pct: 4.8}
    - {task: code_review_003, byte_ratio: 1.059, token_ratio: 1.090, gap_pct: 3.0}
    - {task: debugging_001,   byte_ratio: 1.065, token_ratio: 1.078, gap_pct: 1.2}
    - {task: debugging_002,   byte_ratio: 1.072, token_ratio: 1.091, gap_pct: 1.8}
    - {task: debugging_003,   byte_ratio: 1.073, token_ratio: 1.100, gap_pct: 2.5}
    - {task: tokens_per_word_a, byte_ratio: 1.091, token_ratio: 1.276, gap_pct: 16.9, korean_word_ratio: 94.9}
    - {task: tokens_per_word_b, byte_ratio: 1.148, token_ratio: 1.236, gap_pct: 7.7,  korean_word_ratio: 94.9}
  note: "마지막 두 줄이 한국어 산문 fixture. 한글 어절 비중이 위 여섯(37~40%)과 다르고 그 차이가 괴리의 차이로 나온다"

PA.2_compression_detail:
  human_counterpart: "PAPER.md 부록 A.2"
  per_task_saving_range_pct: "0.8 ~ 33.5"
  determinant: "도구 출력에 구조화된 데이터가 얼마나 들어 있는가"
  extremes:
    - {task: debugging_003, saving_pct: 0.8, content: "로그와 코드뿐"}
    - {task: code_review_002, saving_pct: 33.5, content: "1,701바이트 객체 배열"}
  by_language:
    ko_saving_pct: 15.0
    en_saving_pct: 16.4
    same_direction_pairs: "6/6"
    cause: "구조 압축이 지우는 것은 언어와 무관한 바이트(들여쓰기·구두점)라, 같은 양을 지워도 원래 더 작은 영어 쪽에서 비율이 커진다"
  quality:
    - {family: debugging, A: "18/18", B: "18/18", citable: true}
    - {family: code_review, A: "0/18", B: "0/18", citable: false, reason: "판정기가 줄 번호 정확 일치를 요구. 무압축에서도 0"}

PA.3_cheap_model_decomposition:
  human_counterpart: "PAPER.md 부록 A.3"
  rows:
    - {factor: unit_price, ko: 3.33, en: 3.33}
    - {factor: shorter_output, ko: 1.18, en: 1.37}
    - {factor: cost_per_call, ko: 3.92, en: 4.56}
    - {factor: pass_rate_giveback, ko: 0.885, en: 0.667, as_divisor: "1.13 / 1.50"}
    - {factor: cost_per_passed_task, ko: 3.48, en: 3.04}
  output_length_not_explained_by_run_variance: true
  evidence: "디버깅 6개 과제 전부에서 싼 모델의 3회 최대값 < 비싼 모델의 3회 최소값"
  citation_limit: "출력 길이를 고정할 수단이 없으므로 배수를 그대로 인용하지 않고 방향만 말한다"

PA.4_eight_tools:
  human_counterpart: "PAPER.md 부록 A.4"
  is_ranking: false
  full_detail:
    what: "도구 여덟 개 설치·실행 안내서 (버전·설치 절차·실행 인자·실패 사례)"
    distribution: work_repository_only   # document.source_availability
    refer_in_public_text_as: "작업 저장소 기록"
  rows:
    - tool: LLMLingua-2
      version: 0.2.2
      reduces: "작은 언어 모델이 토큰마다 남길지 버릴지 판정"
      self_report_tier: 2
      meaning_broken_on_our_input: true
    - tool: leanctx
      version: 0.3.1
      reduces: "내용 유형별로 압축기를 배분"
      self_report_tier: 2
      meaning_broken_on_our_input: true
    - tool: rtk
      version: 0.46.0
      reduces: "규칙 기반 도구 출력 요약"
      self_report_tier: 1
      self_report_detail: "bytes/4"
      meaning_broken_on_our_input: true
    - tool: Headroom
      version: 0.36.5
      reduces: "규칙 기반 대화 이력 정리"
      self_report_tier: 2
      self_report_detail: "자가 하나가 아니다 (모델 이름 생김새로 경로 선택)"
      meaning_broken_on_our_input: false
      why_not: "건드리지 않았다"
    - tool: squeez
      version: 1.48.0
      reduces: "규칙 기반 셸 출력 정리 + 안 줄이기로 결정하는 장치"
      self_report_tier: 2
      self_report_detail: "한 줄 안에서 자가 바뀐다"
      meaning_broken_on_our_input: false
      caveat: "다른 힌트 갈래에서는 깨진다 (PF.2.4.D2)"
    - tool: trs
      version: 0.7.5
      build: from_source
      reduces: "하위 명령별 규칙 기반 필터"
      self_report_tier: 1
      self_report_detail: "bytes/4 — 그 바이트마저 하위 명령마다 다르다"
      meaning_broken_on_our_input: true
    - tool: llm-zip
      version: 0.3.1
      reduces: "LLMLingua-2 와 같은 체크포인트를 서비스로 감싼 것"
      self_report_tier: 2
      self_report_detail: "자가 둘인데 같은 필드로 나온다"
      meaning_broken_on_our_input: false
      caveat: "기본 설정 기준. 문턱을 내리면 참조가 지워진다"
    - tool: chop
      version: v1.38.11
      reduces: "명령별 규칙 기반 셸 출력 필터 + 자동 탐지"
      self_report_tier: below_1
      self_report_detail: "공백으로 끊은 낱말 수"
      meaning_broken_on_our_input: false
      why_not: "입력 전부가 관문에서 거절돼 손대지 않았다"
  ninth_tool:
    installed: false
    evidence_level: source_read
    why_not_a_blank_row: "안 깐 이유가 소스를 읽고 나온 결론이다. 표에 빈 줄로 끼우면 「아직 안 쟀다」로 읽힌다"
  cost_spread:
    install_size: "2.0 MB ~ 5.3 GB"
    peak_memory: "9 MB ~ 2,895 MB"
    two_values_measure_different_things: true
    example: "본체는 2 MB 로 깔리지만 압축할 때 백엔드 모델을 올려 1,879 MB 를 쓴다"
    deployment_decision_uses: peak_memory

PA.5_judge_before_after:
  human_counterpart: "PAPER.md 부록 A.5"
  source: results/20260829-judge-v2-rescore.md
  added: 2026-08-29
  retroactive_edit_of_published_tables: false   # R11. 위쪽 표는 한 글자도 고치지 않았다
  scope:
    judged_records_per_run: 36        # 위치를 묻는 12과제 x 3회
    excluded_tasks: 4                 # 위치를 묻지 않음. 통과율에 들어가지 않는다
    model_calls: 0
    method: rescore_stored_responses
    therefore: "아래 차이는 전부 판정 기준의 몫이다"
  rescore_by_run:
    - {run: baseline_A,     model: gpt-5.4,      before_regex_all: "18/36", after_locations_v2: "18/36", delta: 0}
    - {run: compressed_B,   model: gpt-5.4,      before_regex_all: "18/36", after_locations_v2: "18/36", delta: 0}
    - {run: cheap_model_C,  model: gpt-5.4-mini, before_regex_all: "14/36", after_locations_v2: "17/36", delta: 3}
  changed_verdicts:
    count: 3
    all_same_task: true
    task: debugging_002_en
    repeats: [1, 2, 3]
    answer_line: "src/router/config.py:43"
    correct_line: 44
    quoted_surrounding_code: true    # 세 응답 모두. 근거 요구를 통과한 이유
  rescore_by_family:
    denominator_is_per_language: true   # "0/9" 는 그 언어 하나의 값. ko 와 en 을 더해야 실행 합계 36 이 된다
    rows:
      - {run: "A,B", family: code_review, lang: "ko,en", before: "0/9", after: "0/9"}
      - {run: "A,B", family: debugging,   lang: "ko,en", before: "9/9", after: "9/9"}
      - {run: C,     family: code_review, lang: "ko,en", before: "0/9", after: "0/9"}
      - {run: C,     family: debugging,   lang: en,      before: "6/9", after: "9/9"}
      - {run: C,     family: debugging,   lang: ko,      before: "8/9", after: "8/9"}
  rule_ablation:
    why: "규칙을 하나씩 끄고 같은 응답을 다시 채점했다. 나누지 않으면 기준을 느슨하게 만들어 좋아 보이게 한 것과 구분되지 않는다"
    denominator: 108                  # 세 실행 합계
    rows:
      - {criteria: exact_match_regex_all,            passed: 50}
      - {criteria: notation_flexibility_only,        passed: 50}
      - {criteria: line_tolerance_without_anchor,    passed: 53}
      - {criteria: applied_line_tolerance_plus_anchor, passed: 53, applied: true}
  anchor_rule_effect:
    verdicts_reversed_in_rescore: 0
    inexact_locations_rejected_in_rescore: 3
    idle_rule: false
    note: "기각된 응답들은 같은 답 안에서 다른 이유로 이미 떨어져 있었다"
  three_numbers:
    - {id: 1, responses: "2026-08-27 실행", judge: regex_all,      passed: "14/36", pct: 38.9}
    - {id: 2, responses: "2026-08-27 실행", judge: locations_v2,   passed: "17/36", pct: 47.2}
    - {id: 3, responses: "2026-08-28 재실행", judge: locations_v2, passed: "16/36", pct: 44.4}
  attribution: {"1_to_2": "판정 기준의 몫 (+3)", "2_to_3": "아무것도 바꾸지 않고 다시 부른 것만으로 생긴 차이 (-1)"}
  input_did_not_move: {billable_input_tokens_both_runs: 26547, output_tokens: "6315 -> 6467"}
  rerun_rule_ablation:
    source: results/20260829-cheap-model-control-C-judge-v2.md
    denominator: 36
    rows:
      - {criteria: exact_match_regex_all,             passed: 14}
      - {criteria: line_tolerance_without_anchor,     passed: 19}
      - {criteria: applied_line_tolerance_plus_anchor, passed: 16, applied: true}
    anchor_rule_rejected: 3
    contrast_with_rescore: "재채점에서 0건이던 규칙이 재실행에서는 3건을 막았다"
    lesson: "그 규칙이 통과율을 얼마나 움직이는지 자체가 표본에 따라 흔들린다"
  cost_per_passed_task_omitted: true
  why_omitted: "분모인 통과 수가 흔들리고, 코드 리뷰 계열이 거의 0 이라 분모를 사실상 디버깅 계열이 혼자 만든다"

PA.6_reference_pair_first_measurement:
  human_counterpart: "PAPER.md 부록 A.6"
  source: results/20260829-reference-pair-axis.md
  added: 2026-08-29
  measures: "압축된 도구 출력 안에 정의부와 사용부가 남았는가"
  mixed_with_pass_fail: false
  model_calls: 0
  fixtures: 12
  declared_pairs: 12
  example_pair:
    use_site: 'cfg["retry_after_ms"] 를 읽는 줄'
    definition_site: '스키마가 그 키를 retry_after_msec 로 선언한 줄'
    why_pair: "앞은 뒤와 함께 있을 때만 결함이 된다"
  scope_matched_comparison:
    scope: "규칙 기반 압축기가 건드리는 구간 (json, log) 으로 범위를 맞춤"
    rows:
      - {compressor: rule_based_structural,     byte_saving_pct: 18.4, intact: 12, dangling: 0, use_lost: 0, both_lost: 0}
      - {compressor: independent_scoring, rate: 0.80, byte_saving_pct: 13.4, intact: 4, dangling: 3, use_lost: 1, both_lost: 4}
      - {compressor: independent_scoring, rate: 0.60, byte_saving_pct: 23.4, intact: 2, dangling: 3, use_lost: 2, both_lost: 5}
      - {compressor: independent_scoring, rate: 0.40, byte_saving_pct: 34.0, intact: 2, dangling: 2, use_lost: 0, both_lost: 8}
    headline: "더 적게 줄인 지점(13.4%)에서 이미 12쌍 중 8쌍이 손상됐고, 규칙 기반은 18.4% 를 줄이고도 0 이다"
    equal_saving_comparison: false
  full_range:
    scope: "도구 출력 전체"
    rows:
      - {rate: 0.80, byte_saving_pct: 23.2, intact: 2, dangling: 5, use_lost: 1, both_lost: 4,  dangling_rate_pct: 41.7}
      - {rate: 0.60, byte_saving_pct: 42.2, intact: 0, dangling: 1, use_lost: 2, both_lost: 9,  dangling_rate_pct: 8.3}
      - {rate: 0.40, byte_saving_pct: 61.1, intact: 0, dangling: 0, use_lost: 0, both_lost: 12, dangling_rate_pct: 0.0}
      - {rate: 0.30, byte_saving_pct: 70.8, intact: 0, dangling: 0, use_lost: 0, both_lost: 12, dangling_rate_pct: 0.0}
  non_monotonic: true
  why: "끊김이 0 으로 내려가는 이유는 안전해져서가 아니라 사용부까지 같이 사라져서다. 가리킬 지시가 남아 있어야 「가리키는 대상이 없다」고 셀 수 있다"
  cite_dangling_rate_alone: false
  is_tool_ranking: false
  why_this_checkpoint: "성능이 아니라 갈래. 이 축이 겨냥한 방식(문장을 따로 채점해 낮은 것부터 지움)의 돌려 볼 수 있는 공개 구현이라서다"
  checkpoint_domain_mismatch: "회의록으로 학습됐고 JSON·로그는 그 분포 밖이다"
  our_compressor_caveat: "12/12 는 P2.2 의 마지막 항목 위에 있다 — 그 압축 규칙은 이 시험 입력을 보고 만들었다"

PA.7_test_generation_and_cache:
  human_counterpart: "PAPER.md 부록 A.7"
  source: results/20260829-test-generation-ABC.md
  added: 2026-08-29
  run_id: 20260829T050941Z-ABC-4e64c4
  body_sections: [P1.6, P1.7]
  conditions: {models: [gpt-5-6-sol, gpt-5.4, gpt-5.4-mini], tokenizer: unverified,
               run_date: 2026-08-29, repeats: 3, billing_mode: paygo, judge: run_generated_tests,
               compressor: structural_l2, compression_points: 1, records: 72}
  per_fixture_saving:                  # option A(gpt-5.4) -> option B(gpt-5.4). 같은 모델
    columns: [fixture, in_tok_A, in_tok_B, token_saving_pct, bytes_A, bytes_B, byte_saving_pct, gap_pp]
    rows:
      - [test_generation_002_en, 1138, 806, 29.17, 3741, 2798, 25.21, 3.97]
      - [test_generation_002_ko, 1246, 914, 26.65, 4037, 3094, 23.36, 3.29]
      - [test_generation_001_en, 1079, 829, 23.17, 3553, 2899, 18.41, 4.76]
      - [test_generation_001_ko, 1168, 919, 21.32, 3843, 3189, 17.02, 4.30]
      - [test_generation_003_en, 1002, 832, 16.97, 3523, 2969, 15.73, 1.24]
      - [test_generation_003_ko, 1086, 916, 15.65, 3788, 3234, 14.63, 1.03]
    direction: "여섯 전부 토큰 절감률이 바이트 절감률보다 크다"
    same_direction_as: P1.2            # 08-27 A/B 에서도 12개 과제 전부 같은 방향이었다
    gap_wider_here: true
    largest_gap_fixture: {id: test_generation_002, why: "같은 키가 행마다 되풀이되는 객체 배열 두 개를 표로 접었다"}
    smallest_gap_fixture: {id: test_generation_003, why: "로그에서 0.3% 밖에 줄이지 못했다"}
    explanation: "되풀이되는 키 이름과 들여쓰기는 바이트로는 싸고 토큰으로는 비싸다"
    explanation_is_measured: false     # 수치와 압축 규칙 기록에서 읽은 것이다
    blocked_by: tokenizer_unverified
  compression_targets:
    rows:
      - {output: spec,           kind: json, rules: [whitespace_normalization, object_array_to_table], byte_saving_pct: "35.2~52.3"}
      - {output: implementation, kind: code, rules: [], byte_saving_pct: 0, note: "채점 기준이라 압축기가 건드리지 않는다"}
      - {output: log,            kind: log,  rules: [line_end_and_alignment_whitespace, common_date_to_header], byte_saving_pct: "0.3~12.8"}
    what_was_compressed: "규칙과 예시. 정답의 근거는 그대로 남는다"
  korean_premium:                      # 영어 대비 한국어
    rows:
      - {condition: uncompressed, input_token_pct: 8.73,  payload_byte_pct: 7.87, gap_pp: 0.86}
      - {condition: compressed,   input_token_pct: 11.43, payload_byte_pct: 9.82, gap_pp: 1.61}
    reading: "압축은 한국어 할증을 줄이지 않고 오히려 드러낸다"
    why: "압축이 지운 것이 대부분 영어(구조화 데이터의 키, 들여쓰기)라 남은 입력에서 한국어 산문 비중이 올라간다"
    do_not_generalize_as: korean_premium
    why_not: "이 계열의 도구 출력은 코드·구조화 데이터·로그라 식별자가 영어다. 한국어 fixture 의 한글 문자 비중 7.1~13.7%"
    isolated_value_measured_by: tokens_per_word     # P1.1
  cache_minimum_boundary:
    cache_min_tokens: 1024
    columns: [fixture, uncompressed_in_tok, over_min, compressed_in_tok]
    rows:
      - [test_generation_003_en, 1002, false, 832]
      - [test_generation_001_en, 1079, true,  829]
      - [test_generation_003_ko, 1086, true,  916]
      - [test_generation_002_en, 1138, true,  806]
      - [test_generation_001_ko, 1168, true,  919]
      - [test_generation_002_ko, 1246, true,  914]
    over_min_uncompressed: "6개 중 5개"
    over_min_compressed: "6개 중 0개"
    only_sub_minimum_fixture: {id: test_generation_003_en, cache_write: 0, cache_read: 0, all_repeats: true}
    what_that_one_line_shows: "최소 조건이 문서상의 숫자가 아니라 실제 동작이다"
    necessary_not_sufficient:
      evidence: "무압축 18건 중 캐시를 읽은 것은 6건"
      over_min_but_never_hit: [test_generation_001_en, test_generation_003_ko]
  quality:
    A_gpt_5_4: {ko: "9/9", en: "9/9"}
    B_gpt_5_4: {ko: "8/9", en: "9/9"}
    single_failure: {reason: syntax_error, truncated: false, reference_pairs: intact,
                     attributable_to_compression: false}
    reading: "한 건 차이를 조건 차이로 읽지 않는다"
  reference_integrity:                 # 통과율과 섞지 않는다 (P2.3.J4)
    declared_pairs: 6
    rows:
      - {option: A, declared: 6, intact: 6, dangling: 0, use_lost: 0, both_lost: 0}
      - {option: B, declared: 6, intact: 6, dangling: 0, use_lost: 0, both_lost: 0}
      - {option: C, declared: 6, intact: 6, dangling: 0, use_lost: 0, both_lost: 0}
    pairs: [clip_rule_and_observed_gap, cap_rule_and_capped_wait, inner_colon_rule_and_sample]
    relationship_to_pass_rate_visible: false
    why: "끊김이 0 이면 통과율과 대 볼 것이 없다"
  cross_deployment_input_tokens:       # P2.1.M1 의 네 번째 확인
    differed: 0
    deployments: [gpt-5-6-sol, gpt-5.4, gpt-5.4-mini]
    fixtures: 6
  fixture_written_against_compressor: true    # P2.2.D4 의 반대 방향
  saving_range_under_that_premise: "16.97~29.17%"

PA.8_compression_ratio_interval_detail:
  human_counterpart: "PAPER.md 부록 A.8"
  source: results/20260830-compression-ratio-sweep.md
  added: 2026-08-30
  body_section: P1.10
  conditions: {models: [gpt-5-6-sol, gpt-5.4], tokenizer: unverified,
               run_date: 2026-08-30, fixtures: 6, repeats_per_run: 3,
               billing_mode: paygo, reporting_tier: 3, primary_records: 252,
               boundary_records: 288, records: 540, errors: 0, spend_usd: 11.7060}
  billable_token_compression:
    columns: [stage, en_input_tokens, en_token_ratio, en_byte_ratio, en_gap_pct,
              ko_input_tokens, ko_token_ratio, ko_byte_ratio, ko_gap_pct]
    rows:
      - [uncompressed, 3140, null, null, null, 3557, null, null, null]
      - [1, 2651, 1.18, 1.14, 4.2, 3067, 1.16, 1.13, 2.7]
      - [2, 2175, 1.44, 1.33, 8.3, 2583, 1.38, 1.31, 4.9]
      - [3, 2101, 1.49, 1.36, 10.2, 2509, 1.42, 1.34, 6.2]
      - [4, 1954, 1.61, 1.66, -3.4, 2474, 1.44, 1.37, 4.8]
      - [5, 907, 3.46, 3.30, 5.0, 1081, 3.29, 2.93, 12.5]
      - [6, 533, 5.89, 5.12, 15.0, 585, 6.08, 5.01, 21.4]
  gpt_5_6_sol_input_side_cost:
    records: 126
    first_call_cache_hits: "0/42 cells"
    columns: [stage, en_saving_pct, en_cache, ko_saving_pct, ko_cache]
    rows:
      - [1, -15.6, enabled, -13.8, enabled]
      - [2, -30.7, enabled, -27.3, enabled]
      - [3, -33.1, enabled, -29.4, enabled]
      - [4, -37.7, enabled, -30.4, enabled]
      - [5, -40.3, disabled, -69.6, enabled]
      - [6, -64.9, disabled, -66.0, disabled]
    arithmetic_fit_max_error_pp: 0.1
  cache_breakeven:
    prefix_share_values:
      - {model: gpt-5-6-sol, ratio: 4.42, observed_mechanism: false}
      - {model: gpt-5.4, ratio: 5.03, observed_mechanism: false}
    reuse_count_values:
      reuse_count: 3
      rows:
        - {model: gpt-5-6-sol, ratio: 2.07}
        - {model: gpt-5.4, ratio: 2.50}
    transitions:
      - {lang: en, stages: "4 -> 5", previous_ratio: 1.61, required_ratio: 3.33,
         actual_ratio: 3.46, crossed: true, saving_change_pp: -2.6}
      - {lang: ko, stages: "5 -> 6", previous_ratio: 3.29, required_ratio: 6.81,
         actual_ratio: 6.08, crossed: false, saving_change_pp: 3.6}
  cache_minimum:
    threshold_tokens: 1024
    crossing_stages: "4 -> 5"
    en_at_stage_5: {input_tokens: 907, cache_enabled_fixtures: "0/3"}
    ko_at_stage_5: {input_tokens: 1081, cache_enabled_fixtures: "3/3"}
    over_threshold_without_hits:
      deployment: gpt-5.4
      reproduced_runs: 3
      rows:
        - {fixture: compression_sweep_002_ko, input_tokens: 1089, cache_hits: "0/9"}
        - {fixture: compression_sweep_003_ko, input_tokens: 1029, cache_hits: "0/9"}
  boundary_pass_rate:
    n_per_cell: 27
    judge: run_generated_tests
    columns: [model, lang, stage_4, stage_5, stage_6]
    rows:
      - [gpt-5-6-sol, en, "9/27", "1/27", "22/27"]
      - [gpt-5-6-sol, ko, "9/27", "4/27", "24/27"]
      - [gpt-5.4, en, "27/27", "9/27", "23/27"]
      - [gpt-5.4, ko, "26/27", "22/27", "27/27"]
    valley_cells: "3/4"
    stage_6_cost_per_passed_task_lowest: "4/4"
    compare_across_deployments: false
    do_not_cite_ref: DO-NOT-CITE.items[cross_model_pass_rate_any]
  reference_integrity:
    declared_pairs_per_stage: 27
    rows:
      - {stage: 4, intact: 18, dangling: 9, use_lost: 0, both_lost: 0}
      - {stage: 5, intact: 9, dangling: 18, use_lost: 0, both_lost: 0}
      - {stage: 6, intact: 0, dangling: 0, use_lost: 0, both_lost: 27}
    maximum_dangling_and_lowest_pass_rate_overlap: true
    leading_indicator_supported: false
    why_not: "6단계에서 끊김은 0 이고 통과율은 회복한다"
  limitations:
    - {id: gpt_5_4_cache_contamination, contaminated_primary_cells: "28/42",
       read_stage_effect_from: ["캐시 없다면 열", gpt-5-6-sol]}
    - {id: reuse_count_is_design_value, value: 3}
    - {id: tokenizer_unverified, confirmation_number: 5}
    - {id: coarse_axis, stage_4_ratio: 1.61, stage_5_ratio: 3.46}
    - {id: single_date, value: 2026-08-30}
```

---

## PB. 부록 — 보고 단위 3단 사다리 인용 규칙

```yaml
PB_ladder:
  human_counterpart: "PAPER.md 부록 B"
  tiers:
    - {tier: 1, unit: "UTF-8 bytes (또는 bytes/4 추정)", measured_by: anyone, usable_for: "대조용. 청구서와 무관"}
    - {tier: 2, unit: "도구 내부 토크나이저·추정기", measured_by: tool_itself, usable_for: "어느 자로 잰 것인지 함께 적은 경우에만"}
    - {tier: 3, unit: "API usage 청구 토큰", measured_by: provider, usable_for: "이 벤치마크의 1차 지표"}
  rules:
    - "모든 비율은 model / tokenizer / run_date / sample_n 과 함께 인용한다"
    - "어느 단으로 잰 값인지 반드시 함께 적는다"
    - "tier 1 · tier 2 를 tier 3 의 대용으로 쓰지 않는다 (최대 관측 괴리 5.7배)"
    - "tier 2 는 도구끼리 가로로 비교하지 않는다"
  fourth_axis_beyond_the_ladder:
    what: "무엇과 비교했는지"
    finding: "같은 자료라도 들여쓰기를 넣어 저장했느냐에 따라 토큰이 달라진다"
    control: "압축을 전혀 하지 않고 공백만 지운 대조군"
    case: "한 도구의 「10.2% 절감」이 그 대조군보다 4.0% 나쁜 값이었다"
    rule: "압축 도구를 재려면 압축하지 않은 같은 형식과 맞댄다"
```

---

## PC. 부록 — 재현 절차

```yaml
PC_reproduction:
  human_counterpart: "PAPER.md 부록 C"
  steps:
    - id: install
      cmd: "pip install -r requirements.txt"
    - id: wiring_check_offline
      cmd: |
        BENCH_PRIMARY_PROVIDER=mock BENCH_TARGET_PROVIDER=mock \
          python -m src.harness.runner --option A --family smoke --repeats 1
        python -m src.report.aggregate results/<생성된 파일>.jsonl
      what_it_verifies: harness_path_only
      numbers_produced: "가짜 응답에 대한 값. 인용 불가"
    - id: real_endpoint
      cmd: |
        cp .env.sample .env
        scripts/run-benchmark.sh --option A --lang ko en
      endpoint_committed_to_repo: false
      token_handling: "실행 직전 발급, 환경변수로만 전달, 파일에 쓰지 않는다"
      openai_compatible: true
      hardcoded_provider: none
    - id: language_mix
      cmd: "python -m src.tasks.language_mix data/public --lang ko"
      what_it_produces: "P1.1 의 한글 어절 비중"
      why: "한국어 fixture 가 실제 한국어 개발 작업 종류처럼 「한국어 산문 + 영어 기술 용어」 분포인지 숫자로 확인"
```

---

## PD. 부록 — 용어 한 줄 풀이

```yaml
PD_glossary:
  human_counterpart: "PAPER.md 부록 D"
  terms:
    token: "언어 모델이 글을 읽고 쓸 때 쓰는 최소 단위. 요금이 이 개수로 매겨진다"
    tokenizer: "글을 토큰으로 쪼개는 규칙표. 모델마다 다르다"
    billable_token: "API 응답 usage 항목이 보고하는 수. 실제로 돈이 매겨진 값"
    prompt: "모델에게 보내는 입력 전체 (지시문 + 자료 + 대화 이력)"
    tool_output: "에이전트가 파일 읽기·명령 실행·검색으로 받아 모델에게 다시 읽히는 결과물"
    prompt_cache: "요청의 앞부분이 같으면 다시 계산하지 않고 싸게 처리해 주는 장치"
    cache_write: "새 앞부분을 캐시에 올리는 일. 보통 기본 입력보다 비싸다 (1.25~2배)"
    cold_call: "캐시가 맞지 않은 호출. 이 문서의 실측은 전부 캐시가 걸리지 않은 호출"
    compression_ratio: "원문 크기 / 압축 후 크기. 1.19배는 15.7% 줄었다는 뜻"
    breakeven_compression_ratio: "압축의 이득과 캐시를 깬 손실이 같아지는 압축률"
    judge: "모델의 답이 맞았는지 자동으로 채점하는 코드"
    cost_per_passed_task: "쓴 비용 전부 / 통과한 건수. 실패한 시도의 비용도 분자에 들어간다"
    fixture: "매번 같은 결과가 나오도록 고정해 둔 시험용 입력 묶음"
    definition_site_and_use_site: "어떤 값을 선언한 자리가 정의부, 그 값을 읽어 쓰는 자리가 사용부. 사용부는 정의부와 함께 있을 때만 뜻이 선다"
    reference_pair_loss: "압축이 정의부를 지워 사용부만 남은 상태. 가리키는 대상이 없는 지시가 된다"
    negative_control: "아무 일도 일어나면 안 되는 조건. 실제로 안 일어났는지 확인하는 용도"
    paygo: "쓴 만큼 내는 과금 방식"
    provisioned_throughput: "처리 용량을 미리 사 두고 용량 요금을 내는 방식"
    harness: "모델을 호출하는 클라이언트 계층. 같은 압축이라도 이게 다르면 효과가 다르다"
    preprint: "심사를 거치지 않고 공개된 논문 원고"
    agent: "사람이 시킨 일을 스스로 여러 단계로 나눠 처리하는 프로그램"
```

---

## PE. 부록 — 이 문서가 쓰지 않은 수치와 그 이유

```yaml
PE_omitted:
  human_counterpart: "PAPER.md 부록 E"
  note: "빠뜨린 것이 아니라 일부러 뺀 것. 기계 판독용 정본은 P0 의 DO-NOT-CITE 블록이다"
  index:
    - {omitted: total_cost_saving_rate, reason_short: "출력 변동과 같은 크기", ref: P1.3}
    - {omitted: code_review_pass_rate, reason_short: "판정 기준을 고쳐도 세 실행 전부 0. 이유가 「판정기가 줄 번호를 요구해서」에서 「모델이 결함의 절반만 답해서」로 바뀌었고 0 이라 옵션을 구분하지 못한다는 사실은 그대로", ref: [P1.2, P1.5.3]}
    - {omitted: cross_model_pass_rate, reason_short: "판정 기준은 보강했고 흔들림 폭도 쟀지만(±3.5~6.9퍼센트포인트) 여전히 인용 불가 — P2.3 의 J1·J4 가 그대로다", ref: [P1.5.2, P1.9]}
    - {omitted: judge_hardening_effect_size, reason_short: "+3 은 재실행 흔들림 -1 과 구분되지 않는다. 반복 측정은 했지만 6회가 전부 judge v2 라 판정 기준의 효과를 격리하지 않는다 — 대 볼 눈금(반폭 ±3.5~6.9퍼센트포인트)만 생겼다", ref: [PA.5, P1.9]}
    - {omitted: cost_per_passed_task_without_conditions, reason_short: "같은 모델 안에서는 인용한다(P1.9 의 네 줄, 분모가 여섯 회차 고정). 안 쓰는 것은 모델이 다른 옵션이 낀 값과 코드 리뷰 계열이다 — 앞은 분모가 cross_model_pass_rate 에 걸리고 뒤는 통과 수가 여섯 회차 모두 0 이다", ref: [PA.5, P1.9]}
    - {omitted: compressed_only_failure_as_quality_degradation, reason_short: "5/18 대 0/18 로 재현되지만 기제가 없다. 결함을 못 잡은 것이 아니라 코드가 파싱되지 않은 것이라 성격도 다르다", ref: P1.9}
    - {omitted: input_side_cost_derived_from_input_tokens, reason_short: "청구 입력 토큰이 972건 내내 같아도 캐시 적중이 갈려 입력 쪽 청구액이 11~15% 움직인다", ref: [P1.9, P2.1.M5]}
    - {omitted: dangling_rate_alone, reason_short: "압축을 세게 하면 사용부까지 사라져 끊김률이 내려간다. 네 상태를 함께 적는다", ref: PA.6}
    - {omitted: compression_damage_to_pass_rate_link, reason_short: "강도 축에서 끊김이 늘어난 자리도 냈지만 선행 지표로 서지 않는다. 5단계에서 끊김 최대와 통과율 최저가 겹친 뒤 6단계에서는 끊김 0 과 통과율 회복이 함께 나온다", ref: [P2.3.J4, P1.10, PA.8]}
    - {omitted: reference_pair_axis_as_tool_ranking, reason_short: "체크포인트를 고른 이유가 성능이 아니라 갈래다", ref: PA.6}
    - {omitted: cache_result_transferred_to_other_workloads, reason_short: "캐시가 실제로 켜진 것은 과제 두 계열뿐이고 둘 다 같은 과제를 연달아 부르는 호출 방식이라 캐시에 유리했다. 앞의 네 실행은 전부 캐시가 걸리지 않은 호출이다. 각 도구의 「캐시와의 상호작용」도 설계에서 읽은 것이지 실측이 아니다", ref: [PF.4.3, P1.7, P1.10]}
    - {omitted: cache_rewrite_cost_when_prefix_broken, reason_short: "관측된 것은 앞부분 불일치가 아니라 크기 미달이다. 원래 가설 쪽은 아직 재지 못했다", ref: P1.7}
    - {omitted: test_generation_pass_rate_merged_with_earlier_families, reason_short: "위치를 묻는 판정기와 코드를 돌리는 판정기는 같은 눈금이 아니다", ref: P1.6}
    - {omitted: killed_count_as_pass_rate, reason_short: "부차 지표다. 이 값의 0 은 결함을 놓친 0 과 코드가 아예 돌지 않은 0 두 가지다", ref: P1.6}
    - {omitted: tool_ranking_verdict, reason_short: "R6", ref: PF.2.0}
    - {omitted: exact_cache_breakeven_compression_ratio, reason_short: "여섯 지점은 측정했지만 4단계 1.61배와 5단계 3.46배 사이에 중간 눈금이 없어 정확한 위치는 null", ref: [P1.10, P4.2, PA.8]}
    - {omitted: korean_text_compression_rate, reason_short: "압축 대상 구간 한글 비중 4.5~23.7%", ref: P2.5}
    - {omitted: trs_100pct_reduction, reason_short: "여섯 구간이 0바이트가 된 것을 그렇게 보고", ref: PF.2.4}
    - {omitted: llmzip_zero_savings_as_no_loss, reason_short: "max(0,...) 구조라 음수를 낼 수 없다. 0은 「모름」", ref: PE}
    - {omitted: llmzip_lowered_threshold_as_default, reason_short: "우리가 바꾼 대조군 값", ref: PA.4}
    - {omitted: chop_word_count_as_tokens, reason_short: "단위를 「낱말」로 바꿔 적으면 인용 가능", ref: PF.2.1}
    - {omitted: trs_cost_as_distributed_binary, reason_short: "소스 빌드본이다. 파일 크기부터 다르다", ref: P2.5}
    - {omitted: chop_9mb_as_compression_cost, reason_short: "압축이 한 번도 일어나지 않은 프로세스의 값", ref: PA.4}
    - {omitted: ptu_actual_gain, reason_short: "P3.3 은 계산이고 실측이 아니다", ref: P3.4}
```

---

```yaml
document_footer:
  status: shared                 # 9/4 공유본
  prose_polish: done             # 2026-09-03 — 새 절(§1.10·A.8) light 경로, 나머지는 2026-08-29 윤문분
  human_edition: docs/PAPER.md
  release_allowlist_member: true      # 2026-08-29 등재. scripts/release-public.sh 의 RELEASE_PATHS
  release_decision_owner: user
  public_repo_push: blocked_until_explicit_instruction
```
