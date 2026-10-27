# 거버넌스 정책 교환 형식 — ardp-governance ↔ ardp-domain-context

> 상태: 초안 (2026-10-12). 파일로 주고받는 형식이다. 정책 판이 파이프라인 안에서 놓이는
> 자리와 방법은 정했다(2026-10-15, §4.1). 제안의 경로는 아직 **미정**이다 — §4.2.

두 문서를 주고받는다.

| 방향 | 형식 이름 | 무엇 | 만드는 명령 |
|---|---|---|---|
| governance → domain-context | `ardp.governance.policy/1` | 봉인된 판 하나: 표준용어 · 규칙 · 변형표현 | `python -m src export` |
| domain-context → governance | `ardp.governance.proposals/1` | 제안 묶음: 새 용어 · 표현 · 규칙과 각각의 근거 | (의미 분석이 `candidates.json` 으로 작성) → `POST /v1/proposal_import/execute` ([`interface.md`](interface.md) `GV-IF-002`) · 손으로는 `python -m src import` |

제안은 전부 **후보(`CANDIDATE`)** 로 들어간다. 판정 기준이 되는 것은 사람이 화면에서
승인하고 새 판을 봉인한 뒤다. 제안 묶음으로 기존 데이터를 고치거나 지울 수는 없다.

---

## 1. 정책 판 — `ardp.governance.policy/1`

| 키 | 뜻 |
|---|---|
| `policy_version` | 판 이름. `gov-YYYY-MM-DD.N` |
| `sealed_at` · `sealed_by` · `note` | 봉인 시각(UTC) · 봉인한 사람 · 무엇이 달라졌나 |
| `digest` | `{algorithm, value, verified}`. `verified=false` 인 파일은 쓰지 않는다 |
| `counts` | `{terms, rules, expressions}` |
| `terms[]` | ACTIVE 표준용어. `term_id` · `domain_cd` · `term_nm` · `description` · `parent_term_id` |
| `rules[]` | ACTIVE 규칙(대상 용어도 ACTIVE). `rule_id` · `domain_cd` · `rule_nm` · `rule_policy` · `rule_type` · `term_id` · `term_nm` · `pattern` · `description` · `updated_at` · `updated_by` |
| `expressions[]` | ACTIVE 변형표현(용어도 ACTIVE). `expression_id` · `expression` · `expression_type` · `term_id` · `term_nm` · `domain_cd` |

- 판 안의 참조는 판 안에서 닫혀 있다. `rules[].term_id` · `expressions[].term_id` ·
  `terms[].parent_term_id` 가 가리키는 용어는 모두 `terms[]` 에 있다. 상위 용어가
  비활성이면 `parent_term_id` 는 `null` 이다.
- 용어 이름(`term_nm`)은 `expressions[]` 에 없다. 매칭할 때는 `terms[].term_nm` 도 쓴다.
- 객체 안 키의 순서는 의미가 없다.

## 2. 제안 묶음 — `ardp.governance.proposals/1`

예시: [`examples/governance-proposals.example.json`](examples/governance-proposals.example.json)

### 2.1 머리

| 키 | 필수 | 뜻 |
|---|---|---|
| `format` | ✓ | `"ardp.governance.proposals/1"` |
| `batch_id` | ✓ | UUID. 묶음마다 새로. 근거의 `run_id` 와 후보의 `source_ref` 로 저장된다. 파이프라인 안에서 만든 묶음이면 그 run 의 `run_id` 를 쓴다 |
| `base_policy_version` | | 이 제안의 기준이 된 판. 우리 DB 에 없으면 경고만 한다 |
| `proposed_by` | ✓ | 만든 쪽과 버전. 예: `ardp-domain-context 0.1.6` |
| `terms[]` · `expressions[]` · `rules[]` | | 비어도 된다. 셋 다 비면 할 일이 없다 |

### 2.2 용어를 가리키는 법 — `TermRef`

`{"term_id": 108}` 또는 `{"key": "t-op-code"}` — **정확히 하나**.

- `term_id`: 이미 있는 용어(판의 `terms[].term_id`).
- `key`: 같은 파일의 `terms[]` 에 있는 새 용어. 새 용어와 그 용어의 표현 · 규칙을 한
  파일에 같이 보낼 수 있게 하기 위한 것. 파일 밖에서는 의미가 없다.

### 2.3 항목

| 배열 | 필드 |
|---|---|
| `terms[]` | `key` · `domain_cd` · `term_nm`(≤200) · `description` · `parent`(TermRef, 선택) · `evidence[]` |
| `expressions[]` | `term`(TermRef) · `expression`(≤200) · `expression_type` · `evidence[]` |
| `rules[]` | `term`(TermRef) · `domain_cd` · `rule_nm` · `rule_policy` · `rule_type` · `pattern`(`FORMAT` 이면 필수) · `description` · `evidence[]` |

`evidence[]` 는 **항목마다 1건 이상**:

| 필드 | 필수 | 뜻 |
|---|---|---|
| `ref_type` | ✓ | `doc` · `block` · `section` · `page` · `chunk` |
| `ref_id` | ✓ | 그 종류에서 대상을 가리키는 값. `doc` 이면 완전한 URI(`s3://…`) |
| `ref_reason` | | 왜 근거가 되는가 |
| `ref_confidence` | | 0 ~ 1 |

### 2.4 코드값 (2026-10-20 기준, governance 코드표가 정본)

| 필드 | 값 |
|---|---|
| `domain_cd` | `{축}-{분류코드}`. 축은 산업 `IND` · 기술 `TEC` · 기능 `BFN`, 분류코드는 분류표 그대로 (예: `IND-62010` · `TEC-300802` · `BFN-200102`). 아래 참조 |
| `expression_type` | `SYNONYM` · `ABBREVIATION` · `ENGLISH_NM` · `FIELD_NAME` · `CODE_VALUE` |
| `rule_policy` | `STANDARD` · `QUALITY` · `SECURITY` |
| `rule_type` | `FORMAT` · `REQUIRED` · `ENUM` · `RANGE` · `RELATION` |

코드표에 없는 값은 거부된다. 새 값이 필요하면 우리 쪽 코드표에 먼저 추가한다.

**`domain_cd` — 분류표 3종 (2026-10-20).** 의미 분석 이미지(`ardp-context-engine`)가 판의
`terms[].domain_cd` 를 축 접두사 형식으로만 받고, 축 뒤의 코드를 ardp-expert-builder 의 도메인
트리와 같은 코드로 읽는다. 그래서 코드는 같은 분류표에서 온다.

| 축 | 접두사 | 분류표 | 코드 예 |
|---|---|---|---|
| 산업 (`industry`) | `IND` | 한국표준산업분류 제11차 — 대 · 중 · 소 · 세 · 세세분류 | `IND-A` · `IND-62` · `IND-62010` |
| 기술 (`technology`) | `TEC` | 산업기술분류 — 대 · 중 · 소분류 | `TEC-3` · `TEC-3008` · `TEC-300802` |
| 기능 (`business_function`) | `BFN` | NCS 직무분류 — 대 · 중 · 소분류 | `BFN-20` · `BFN-2001` · `BFN-200102` |

코드표는 `backend/ardp-governance/schema/010_domain_classification.sql`(분류표에서 생성 —
`scripts/build_domain_codes.py`)이다. 옛 값 `COMMON` · `DEFENSE` 는 쓰지 않는다 — 그 도메인의
용어 · 기준은 INACTIVE 로 내렸고(`011`) 판에 나오지 않는다. 판에 접두사 없는 `domain_cd` 가
하나라도 있으면 이미지는 판 전체를 거부한다. 새 분류의 첫 기준(축마다 용어 1 · 기준 · 변형표현)은
`012_sample_terms.sql` 이 싣는다 — ACTIVE 기준이 0건이면 판이 봉인되지 않기 때문이다.

## 3. 받는 쪽 처리 (`python -m src import <파일> [--dry-run] [--report 결과.json]`)

- **전부 아니면 전무.** 거부가 하나라도 있으면 아무것도 반영하지 않고, 거부된 항목과
  사유를 **모두** 보고한다.
- **이미 있는 것은 건너뛴다**(거부 아님). 기준: 용어 `(domain_cd, term_nm)`, 표현
  `(term_id, expression)`, 규칙 `(domain_cd, rule_nm)`. 같은 묶음을 다시 보내도 안전하다.
  이미 있는 용어를 `key` 로 정의하면 그 `key` 는 기존 용어를 가리키고, 그 용어의
  상위 용어는 바꾸지 않는다.
- 거부된 새 용어를 `key` 로 가리키는 표현 · 규칙도 거부된다.
- `--report` 결과 파일은 항목마다 `{kind, label, result: created|skipped|rejected, id, reason}`
  이다. 보낸 쪽에 돌려줘 고칠 곳을 알린다.

## 4. 파이프라인 안에서

### 4.1 정한 것 (2026-10-15)

- **정책 판은 의미 분석 run 의 `output_uri` 바로 밑에 `gov.json` 이라는 이름으로 놓인다.**
  의미 분석을 보내기 «전»에 놓이고, 의미 분석은 그 자리에서 읽는다
  ([`interface.md`](interface.md) `DC-IF-001`). 주소를 `parameters` 로 따로 넘기지 않는다 —
  카탈로그의 옛 `governance_uri` 선언은 지웠다 (오케스트레이터 `schema/ddl/014`).
- **문서를 만드는 것은 governance 다.** 형식(§1)과 `digest` 검증이 거기 있다. 다른 컴포넌트가
  governance 의 표를 읽어 조립하지 않는다.
- **Job 하나는 판 하나로 분석한다.** Job 이 도는 사이에 새 판이 봉인돼도 같은 Job 의 문서는
  같은 판을 받는다.
- 관계 분석에는 정책 판을 주지 않는다.
- 없으면 의미 분석은 정책 없이 진행하고 그렇다고 남긴다 — 실패가 아니다.

- **놓는 방법** (2026-10-15). governance 는 다른 컴포넌트와 같은 표면을 연다 —
  `POST /v1/policy_snapshot/execute`(202) → 자기 run 폴더(`job/{id}/7/{run}/gov.json`)에 쓰고 콜백
  ([`interface.md`](interface.md) `GV-IF-001`). Job 이 시작될 때 1건 열리고, 그 run 의 결과가 곧
  Job 의 판이다 — 판을 지정하지 않으면 그 순간의 ACTIVE 기준을 봉인한다(내용이 같으면 이미 있는 판).
  의미 분석 run 을 보내기 직전에 오케스트레이터가 그 파일을 의미 분석
  `output_uri` 밑으로 서버 쪽 복사한다.

### 4.2 미정

- ~~제안의 경로~~ — **정함 (2026-10-27).** 파이프라인 단계로 가져온다: 의미 분석이 전부 끝나면
  오케스트레이터가 문서마다 `candidates.json` 을 제안 가져오기 run 폴더로 복사해 두고
  `POST /v1/proposal_import/execute` 로 한 번에 등록시킨다(governance 는 자기 run 폴더만 읽는다).
  새 후보가 있으면 관계 분석을 검수 대기로 연다 ([`interface.md`](interface.md) `GV-IF-002`).
- 기존 항목의 수정 · 비활성화 제안. 지금은 새로 만드는 제안만 받는다.
