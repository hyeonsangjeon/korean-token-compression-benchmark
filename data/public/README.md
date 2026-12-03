# data/public

> **초안.** 태스크 셋 첫 판(2026-08-27)이며 확정된 벤치마크 데이터가 아니다.

**퍼블릭 또는 합성 데이터만** 둔다. 외부에서 받은 실데이터는 들어오지 않는다.
각 fixture에 출처·라이선스·생성 방식을 `source`로 남긴다.

## fixture 형식

`data/public/**/*.json`, 파일 하나 = 태스크 하나 = (언어 하나).
같은 태스크의 ko/en은 **의미적으로 동등**해야 하고, 번역으로 만들었으면
`meta.derived_from`에 남긴다.

```json
{
  "task_id": "code_review_001_ko",
  "family": "code_review",
  "lang": "ko",
  "system": "시스템 프롬프트. 압축 대상이 아니다 (prompt cache 접두사).",
  "instruction": "모델에게 시키는 일. 압축 대상이 아니다.",
  "tool_outputs": [
    {
      "label": "static_analysis",
      "kind": "json",
      "content": "여기가 옵션 B(도구 출력 압축)의 유일한 압축 대상."
    }
  ],
  "judge": {
    "type": "locations",
    "answer_line": "수정 대상:",
    "required": ["src/orders/pagination.py:117", "src/orders/views.py:41"],
    "excluded": ["src/orders/views.py:64"],
    "line_tolerance": 2,
    "require_anchor_for_inexact": true
  },
  "source": {
    "origin": "synthetic",
    "license": "CC0-1.0",
    "generated_by": "hand-written",
    "real_identifiers": "none"
  },
  "meta": {}
}
```

### 필드

| 필드 | 필수 | 비고 |
|---|:---:|---|
| `task_id` | ✅ | ko/en 쌍은 같은 접두사 + 언어 접미사 |
| `family` | ✅ | `code_review` \| `test_generation` \| `debugging` \| `tokens_per_word` |
| `lang` | ✅ | `ko` \| `en` |
| `system` | ✅ | 압축하지 않는다 |
| `instruction` | ✅ | 압축하지 않는다 |
| `tool_outputs[].kind` | | `json` \| `log` \| `html` \| `code` \| `text` — 압축기 선별 힌트 |
| `judge` | ✅ | **없으면 로드되지 않는다** (판정기 없는 태스크는 결과에 넣지 않는다) |
| `source` | | 출처·라이선스·생성 방식 |

### judge 타입

지금 fixture 가 쓰는 것.

- `locations` — 답이 지목한 `파일:줄번호` 를 본다. 파일 경로는 정확 일치, 줄 번호에만
  허용 오차를 두고, 어긋난 지목은 그 줄 주변 코드를 인용해야 인정한다.
  `code_review` 와 `debugging` 이 쓴다
- `run_generated_tests` — **생성된 테스트를 격리해서 실제로 돌린다.** 아래 절 참조.
  `test_generation` 이 쓴다
- `always_pass` — **토큰 계측 전용 / 배선 검증 전용.** 리포트의 통과율 분모에서
  자동으로 빠지며, 품질 수치로 인용하면 안 된다

코드에는 있으나 지금 fixture 가 쓰지 않는 것 — `includes_all`(`keys` 전부 포함),
`includes_any`(`keys` 중 하나 이상), `regex_all`(`patterns` 전부 매치). 위치 판정은
`locations` 로 옮겼고, 옮기기 전 스펙은 각 fixture 의 `meta.superseded_judge` 에
원문 그대로 남아 있다 (과거 레코드 재채점용).

### run_generated_tests — 돌려 보고 판정한다

`test_generation` fixture 는 모델에게 **주어진 구현을 검증하는 테스트를 쓰게** 한다.
그 답을 실제로 실행해서 판정하며, 통과하려면 **둘 다** 만족해야 한다.

1. 올바른 구현에서 작성한 테스트가 **전부 통과한다** (`min_tests` 개 이상)
2. fixture 가 심어 둔 **결함 구현을 하나도 빠짐없이 잡는다** — 결함마다 최소 한 개의
   테스트가 실패하거나 오류를 내야 한다

두 번째 조건이 없으면 `assert True` 만 쓴 답이 만점을 받는다. 첫 번째 조건이 없으면
아무 데서나 실패하는 테스트가 결함을 "잡은" 것으로 셈해진다. `locations` 의
`required`(맞혀야 할 지점) + `excluded`(짚으면 안 되는 함정)와 같은 모양이다.

| 필드 | 필수 | 뜻 |
|---|:---:|---|
| `module` | ✅ | 격리 디렉터리에 놓이는 파일 이름. 경로 없는 `.py` |
| `source_from` | ✅ | 올바른 구현을 가져올 `tool_outputs[].label`. **압축 전 원문**을 쓴다 |
| `defects[]` | ✅ | `name` · `why` · `replace[{old,new}]`. `old` 는 원문에 **정확히 1번** 나와야 한다 |
| `self_test` | ✅ | 이 문제가 풀린다는 것을 보이는 모범 답안 |
| `min_tests` | | 통과해야 할 최소 테스트 수 (기본 1) |
| `limits` | | 실행 한도 덮어쓰기. 생략하면 기본값이 쓰이고, 어느 쪽이든 레코드에 실린다 |

**채점 기준은 압축 전 원문이다.** 옵션 B 는 모델에게 압축된 도구 출력을 보여주지만,
판정할 때 쓰는 구현은 압축되지 않은 원본이다. 압축본으로 채점하면 압축기의 손상이
정답 쪽에도 똑같이 들어가 서로 상쇄된다.

**실행 격리.** 생성된 코드를 돌리는 것이므로 벽시계 시간·프로세서 시간·메모리·파일
쓰기·프로세스 수에 한도를 걸고, 네트워크와 자식 프로세스를 막고, 최소 환경변수만
넘기고, 임시 디렉터리에서 표준 라이브러리만으로 돌린다(인터프리터 `-E -s -S -B`).
**pytest 는 쓸 수 없다** — 그 기계에 무엇이 깔려 있느냐로 결과가 달라지지 않게 하려는
것이고, fixture 의 `instruction` 에도 그렇게 적어 두었다.

**네트워크 차단은 커널 경계가 아니다.** 이 실행 환경은 네트워크 이름공간을 쓸 수 없어
(`unshare -rn` 이 `EINVAL`, 커널 3.10) 자식 프로세스 **안쪽**에서 파이썬 이름을 바꿔
다는 방식으로 막는다. 이 사실은 문서만이 아니라 **레코드에도** 그대로 실린다
(`isolation.network_boundary`). 실행기가 거절해서 실패한 것은 모델의 오답으로 세지
않고 별도 사유(`sandbox_denied_on_reference`)로 기록한다.

**통과율이 0 이어도 신호가 남게 한다.** 판정마다 몇 개의 결함을 잡았는지를
`killed_count` 로 함께 적는다. 통과 여부와 별개인 **부차 지표**이며 통과율처럼
인용하지 않는다. 코드 리뷰 계열이 세 옵션 모두 0% 로 나와 옵션을 구분하지 못했던
일에서 나온 설계다.

fixture 가 풀 수 있는 문제인지는 모델을 부르지 않고 확인한다.

```
python -m src.tasks.generated_tests --check data/public
```

각 fixture 의 `self_test` 로 판정기를 돌려서, 심어 둔 결함을 모범 답안이 전부 잡는지
본다. 못 잡는 결함이 있으면 그 fixture 는 아무도 통과할 수 없고, 그건 모델이 아니라
fixture 를 재는 것이다. 로드 단계에서도 같은 검사를 걸어 둔다 — 심을 수 없는 결함,
두 번 이상 나오는 `old`, 원문과 같아지는 치환, 사유(`why`)가 빈 결함은 fixture 를
거부한다.

## 답안 첫 줄 규약

`code_review`와 `debugging` fixture는 모델에게 **답의 첫 줄을 고정 형식으로** 쓰게 한다.

```
수정 대상: src/orders/pagination.py:117, src/orders/views.py:41
Needs fix: src/orders/pagination.py:117, src/orders/views.py:41
원인 지점: src/client/retry.py:58
Root cause: src/client/retry.py:58
```

이 규약이 있어야 `locations` 판정기 하나로 세 가지를 동시에 판정할 수 있다.

1. 정답 위치가 **전부** 첫 줄에 있는가 (`meta.required`)
2. 오답 미끼(정적 분석 오탐, 스택 트레이스 최상단 프레임)가 첫 줄에 **없는가**
   (`meta.excluded`)
3. 설명 문단에서 미끼를 언급하는 것은 감점하지 않는다 — 판정은 첫 줄에만 걸린다

**줄 번호에만 허용 오차가 있고 파일 경로는 정확 일치다.** 다른 파일을 짚은 것은 틀린
답이다. 그리고 어긋난 지목은 **근거를 요구한다** — 답이 그 줄 주변 코드를 인용해야
인정한다. 허용 오차만 두면 근처를 찍고 맞은 것과 실제로 그 지점을 읽고 답한 것이
구분되지 않기 때문이다.

답 줄의 라벨 앞에 붙는 `**수정 대상:**`, `- 수정 대상:` 같은 마크다운 장식은 허용한다.
유니코드 정규화, 굽은 따옴표·백틱, 경로 구분자도 함께 접는다.

**한계.** 첫 줄을 여러 줄로 쪼개 쓰면 실패한다. 형식은 `instruction`에 명시했고
`temperature`는 0이지만, 형식 미준수와 오답이 같은 실패로 합쳐진다는 점은 결과 해석 시
감안해야 한다. 형식 실패를 따로 세는 것은 다음 판의 과제다.

## 정답을 어디에 두었는가 — 압축 민감도

fixture마다 `meta.compression_sensitivity_hint`가 있다. 정답의 결정적 근거가 어느
도구 출력에 들어 있는지 적어 둔 것이다. **설계 의도이며 측정으로 확인할 사항이지
검증된 성질이 아니다.**

| 값 | 뜻 |
|---|---|
| `json` | 정답이 JSON 도구 출력 안에만 있다. 구조 압축이 필드를 버리면 못 푼다 |
| `log` | 정답이 로그 안에만 있다. 로그 정규화·중복 제거가 지우면 못 푼다 |
| `code` | 정답이 코드(diff·소스 발췌)에 있다. 규칙 기반 구조 압축의 대조 케이스 |
| `log+code` | 정답 둘이 로그와 코드에 하나씩 |
| `log+json` | 규칙은 JSON 에, 그 규칙을 시험할 입력은 로그에 있다 |

이렇게 나눈 이유는, 옵션 B(도구 출력 압축)가 품질을 떨어뜨리는지 볼 때
"압축률이 얼마였나"만으로는 원인을 못 짚기 때문이다. 어느 종류의 도구 출력을
압축했을 때 무엇이 깨지는지를 fixture 설계 단계에서 갈라 둔다.

## 한국어 fixture 의 언어 분포

적용 대상 워크로드의 실제 입력 분포가 **"한국어 본문 + 영어 IT 용어 혼합"**으로
확인됐다(2026-08-27). 첫 판 fixture 의 본문은 순한국어여서 그 분포가 아니었다 — 본문 어절 중
영어가 0.8% 였다. `code_review` 와 `debugging` 의 한국어 본문을 한국어 개발자가
실제로 쓰는 방식(`tool output`, `static analysis`, `false positive`, `stack trace`,
`validation`)으로 고쳐 **15.6%** 로 올렸다 (2026-08-27).

분포는 눈대중으로 말하지 않는다. 재는 도구가 있다.

```
python -m src.tasks.language_mix data/public --lang ko
```

본문(`system` + `instruction`)과 도구 출력을 나눠서 잰다. 도구 출력은 코드·JSON·로그라
식별자가 영어인 것이 정상이고, 둘을 합쳐 한 숫자로 말하면 본문이 도구 출력에 묻힌다.

고칠 때 지킨 것.

- **답 형식을 정하는 토큰(`수정 대상:` / `원인 지점:`)은 건드리지 않았다.** 판정기
  정규식이 그 문자열을 물고 있다
- ko/en 쌍의 의미 동등성을 유지했다. 같은 태스크를 같은 순서로 시킨다
- `tokens_per_word` 는 **일부러 순한국어로 남겼다.** 이 family 의 목적이 한국어
  토큰화 비용을 격리해서 재는 것이라 영어를 섞으면 측정 대상이 사라진다
- `smoke/` 는 배선 검증용이라 손대지 않았다

**주의 — 이 수치로 말할 수 없는 것.** 본문을 고쳐도 `code_review`·`debugging` 의
도구 출력은 여전히 90% 넘게 영어(코드·경로·식별자)다. 그래서 이 두 family 에서는
한국어와 영어의 토큰 차이가 **설계상 작게 나온다.** 그 작은 차이를 "한국어에 토큰
불이익이 없다"로 읽으면 안 된다. 격리된 값은 `tokens_per_word` 가 잰다.

## tokens_per_word — 단어(어절) 하나당 토큰 수

`tokens_per_word` family는 **토큰 계측 전용이고 품질 집계에서 제외된다.**
같은 내용을 한국어와 영어로 각각 넣었을 때 billable input token이 얼마나
차이 나는지만 잰다. 문헌에서 이 값을 fertility라고 부른다.

- 판정기는 `always_pass`다. 의도적인 선택이며, 응답 품질은 측정 대상이 아니다
- `system`과 `instruction`을 짧고 같은 구조로 두어, 총 입력 토큰이 본문 구간에
  지배되도록 했다
- `meta.payload_chars` / `meta.payload_whitespace_words`에 본문 길이를 남긴다.
  한국어는 공백 기준 어절 수라 영어 단어 수와 단위가 다르다 — 두 수를 직접
  나누지 않는다. 대응의 근거는 **같은 내용을 옮겼다는 사실**이다
- 두 쌍의 문체가 다르다. `a`는 산문 위주, `b`는 산문에 식별자·경로·오류 코드가
  섞인 개발자 도메인 쪽이다. 식별자 비중이 두 언어 차이를 얼마나 좁히는지 본다

`code_review`·`debugging` fixture는 코드·경로·숫자를 두 언어가 공유하기 때문에
언어 차이가 희석된다. 그래서 한국어가 지배적인 별도 family가 따로 필요하다.

## 디렉터리

```
data/public/
├── smoke/             # 하네스 배선 검증용. 벤치마크 태스크가 아니다
├── code_review/       # 첫 판 3쌍 (ko/en)
├── debugging/         # 첫 판 3쌍 (ko/en)
├── test_generation/   # 3쌍 (ko/en). 생성된 테스트를 실제로 돌려 판정한다
└── tokens_per_word/   # 토큰 계측 전용 2쌍 (ko/en). 품질 집계 제외
```

## test_generation — 무엇을 시키는가

세 쌍 모두 **표준 라이브러리만으로 풀리는 작은 순수 함수**다. 외부 의존성이 없어야
격리 안에서 돌릴 수 있고, 함수가 작아야 심어 둔 결함이 「테스트가 잡았는가」로만
갈린다.

| fixture | 대상 | 심어 둔 결함 |
|---|---|---|
| `test_generation_001` | 1부터 세는 페이지 번호를 반열린 구간으로 (`page_range`) | 4개 |
| `test_generation_002` | 재시도 대기 시간과 상한 자르기 (`retry_delay`) | 4개 |
| `test_generation_003` | 로그 한 줄을 네 칸으로 나누기 (`parse_log_line`) | 4개 |

도구 출력은 세 개다 — 규칙과 예시가 담긴 `spec`(JSON), 채점 기준이 되는
`implementation`(코드), 그리고 그 함수가 실제로 쓰인 `log`. **옵션 B 가 실제로 줄일
것이 있도록** JSON 쪽에 같은 키를 가진 객체 배열(`examples`)을 두었다. 구현 자체는
`kind: code` 라 규칙 기반 구조 압축기가 손대지 않는다.

`instruction` 이 모델에게 명시하는 것 — 대상 모듈을 이름으로 들여올 것(구현을 테스트
파일에 다시 쓰지 말 것), 표준 라이브러리만 쓸 것, `python` 코드 블록 하나로 답할 것,
규칙 하나당 최소 한 개의 테스트를 쓸 것, **주어진 구현을 옳은 것으로 볼 것.**

## smoke/ 안의 프롬프트 캐시 확인용 fixture

`smoke_prompt_cache_ko.json` 은 다른 smoke fixture 와 목적이 다르다. 응답 내용을
재지 않고, `usage` 의 `cached_tokens`·`cache_write_tokens` 가 0 이 아닌 값으로
레코드까지 실려 오는지만 본다.

크기가 큰 이유가 있다. 타깃 배포의 프롬프트 캐시는 **입력 1,024 토큰 이상**일 때만
동작하는데, 이 fixture 를 만들 당시(2026-08-27) `data/public` 의 벤치마크 fixture 는 가장
큰 것이 1,002 토큰이었다(`code_review_001_ko`). 그래서 캐시 경로만 밟아 보는 fixture 를
2,707 토큰 크기로 따로 두었다.

**2026-08-29 에 사정이 바뀌었다.** `test_generation` fixture 는 규칙·예시·구현·로그를 함께
넣어야 해서 무압축 입력이 **1,002~1,246 토큰**이고, 여섯 중 다섯이 최소 조건을 넘는다.
**벤치마크 태스크에서 캐시가 실제로 켜진 첫 계열이다.**

| fixture | 무압축 입력 토큰 | 1,024 넘음 |
|---|---:|:-:|
| `test_generation_003_en` | 1,002 | 아니오 |
| `test_generation_001_en` | 1,079 | 예 |
| `test_generation_003_ko` | 1,086 | 예 |
| `test_generation_002_en` | 1,138 | 예 |
| `test_generation_001_ko` | 1,168 | 예 |
| `test_generation_002_ko` | 1,246 | 예 |

**그리고 옵션 B 로 압축하면 806~919 토큰이 되어 여섯 전부 다시 최소 조건 아래로 내려간다.**
압축이 캐시를 끄는 것이다. 이 fixture 를 새로 만들거나 고칠 때는 압축 **후** 크기도
함께 봐야 한다 — 압축 전만 보고 「캐시가 켜지는 크기」라고 판단하면 옵션 B 에서 조건이
달라진다. 코드 리뷰·디버깅 계열은 여전히 최소 조건 아래라 냉 호출뿐이다.

측정 결과는 작업 저장소 기록에 있다.
