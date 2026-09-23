---
name: db-naming
description: DB 테이블·컬럼·DDL·마이그레이션·ORM 모델·SQL 을 작성하거나 검토할 때 사용한다. 스키마는 `ardp` 하나이고 테이블명은 소유 모듈의 접두사(`orc_`·`con_`·`ext_`·`dom_`·`gov_`·`pkg_`)로 시작한다. 새 테이블이나 컬럼의 이름을 짓는 순간에 적용한다. 기존 이름을 명명 규칙에 맞추려는 일괄 변경에는 적용하지 않는다.
---

# DB 개발 에이전트 지침

DB 테이블, 컬럼, DDL, 마이그레이션, ORM 모델 또는 SQL을 작성하거나 검토할 때 이 지침을 따른다.

## 1. 작업 원칙

- 새 DB 객체와 관련 코드에는 아래 규칙을 일관되게 적용한다.
- 기존 DB 객체가 규칙과 다르더라도 명명 규칙을 맞추기 위한 일괄 변경을 임의로 수행하지 않는다. 이름 변경은 요청된 작업 범위에서 수행하고 참조 코드와 마이그레이션에 함께 반영한다.
- 동일한 개념에 새로운 이름을 만들기 전에 기존 테이블과 컬럼의 명칭을 확인한다.
- 이 문서에서 정하지 않은 DBMS별 문법이나 설계 정책을 확정된 규칙으로 간주하지 않는다.

## 2. 스키마

- 모든 테이블은 전용 스키마 `ardp`에 생성한다. 다른 시스템과 DB를 공유하더라도 스키마로 구분한다.
- DDL과 SQL의 테이블 참조에는 `ardp.`를 명시한다.
- 예: `ardp.orc_job_run`, `ardp.con_collection_file`.

## 3. 모듈별 테이블 접두사

- 테이블명은 `<모듈 접두사><엔티티명>` 형식으로 작성한다.
- 다음 접두사를 정확히 사용한다. 모듈의 표시 이름과 관계없이 DB 이름은 소문자로 작성한다.

| 모듈 | 접두사 | 테이블명 예시 |
| --- | --- | --- |
| orchestrator | `orc_` | `orc_job_run` |
| connector | `con_` | `con_connection` |
| extractor | `ext_` | `ext_extraction_run` |
| domainAgent | `dom_` | `dom_analysis_run` |
| governanceManager | `gov_` | `gov_policy` |
| Packager | `pkg_` | `pkg_package` |

- 데이터를 소유하고 관리하는 모듈을 기준으로 접두사를 결정한다.
- 여러 모듈에서 참조하더라도 소유 모듈의 접두사 하나만 사용한다.
- 컬럼명에는 모듈 접두사를 반복하지 않는다. 예: `orc_job_run.job_id`.

## 4. 테이블 이름

- 소문자 `snake_case`를 사용한다.
- 단수형을 사용하고 복수형은 사용하지 않는다.
  - 올바른 예: `con_collection_file`.
  - 잘못된 예: `con_collection_files`.
- 모호한 엔티티명에는 상위 엔티티를 포함해 역할과 소속을 표현한다.
  - `orc_run` 대신 `orc_job_run`을 사용한다.
  - 작업 실행의 이벤트는 `orc_job_run_event`로 표현한다.
- 파일 단위 엔티티는 `_file`, 실행 단위 엔티티는 `_run`으로 표현한다.
  - 예: `con_collection_file`, `dom_relation_analysis_run`.
  - 모든 테이블에 해당 접미사를 강제로 붙이지 않는다. 실행 이벤트처럼 별도 엔티티는 `_event` 등 의미에 맞는 이름을 사용한다.
- 지정된 모듈 접두사를 제외하고 불필요한 약어를 사용하지 않는다.

## 5. 컬럼 이름

- 소문자 `snake_case`를 사용한다.
- 동일한 의미의 컬럼은 테이블 전반에서 동일한 이름으로 유지한다.
- 다음 패턴을 의미에 맞게 적용한다.

| 접미사·패턴 | 의미 | 예 |
| --- | --- | --- |
| `_id` | 내부 식별자·대리키·참조키 | `job_id`, `run_id`, `file_id`, `connection_id` |
| `_seq` | 식별자가 아닌 순서·순번 | `step_seq`, `display_seq` |
| `_at` | 시각, 타임스탬프 | `created_at`, `updated_at`, `started_at`, `finished_at`, `dispatched_at` |
| `_by` | 행위 주체의 식별자 | `created_by`, `applied_by`, `triggered_by` |
| `_count` | 개수 | `done_count`, `failed_count`, `total_file_count`, `item_count` |
| `_uri` | 스킴을 포함한 자원 주소 | `input_uri`, `output_uri` |
| `_ref` | 소스 위치·외부 자원 참조 | `source_ref` |
| `is_` | boolean 값 | `is_restart`, `is_enabled` |
| `status` | 상태 코드 | `status` |
| `error` | 실패 사유·오류 메시지 | `error` |

### 식별자와 순번

- 내부 대리키는 `_id`로 명명하고 `BIGINT`를 사용한다.
- 참조키는 참조 대상 식별자와 동일한 타입을 사용한다.
- 외부 시스템 식별자는 원본 형식을 유지할 수 있다. `external_job_id`처럼 내부 식별자와 구분되는 이름을 사용한다.
- `_seq`는 처리 순서나 정렬 순번에만 사용한다. 식별자를 `file_seq` 또는 `connection_seq`로 명명하지 않는다.
- 같은 식별자를 역할별로 참조할 때는 역할을 앞에 붙인다. 예: `root_run_id`, `parent_run_id`.

### 의미의 일관성

- 파일 식별자는 관련 테이블에서 `file_id`, 연결 식별자는 `connection_id`로 통일한다.
- `conn_id`처럼 불필요하게 줄이지 않는다.
- 개수 컬럼에는 `_count`를 사용한다. `total_files` 대신 `total_file_count`를 사용한다.
- `_by`에는 표시 이름이 아닌 행위 주체의 식별자를 저장하고, 대상 식별자에 맞는 타입을 사용한다.
- `status`의 허용 값과 의미는 테이블 정의에 명시한다.
- `error`에 저장하는 정보와 형식은 테이블 정의에 명시한다.
- 오브젝트 스토리지의 자원은 버킷 내부 키가 아니라 스킴을 포함한 전체 주소로 저장하고 `_uri`로 명명한다. 예: `s3://ardp/job/81/3/...`. 스킴이 없으면 같은 값을 읽는 쪽마다 버킷과 프로토콜을 따로 알고 있어야 한다.
- `_uri`와 `_ref`를 구분한다. `_uri`는 그 자체로 자원을 찾을 수 있는 주소이고, `_ref`는 이 스키마 밖의 무언가를 가리키는 식별자다. 패치 버전이나 `run_id`처럼 주소가 아닌 값은 `_ref`에 둔다.
- 한 `_uri` 컬럼에 스킴이 다른 값을 섞지 않는다. 로컬 경로만 담는 컬럼은 `source_path`처럼 `_path`로 명명한다.

## 6. 완료 전 검토

DB 변경을 완료하기 전에 다음을 확인하고, 위반한 새 이름은 수정한다.

- 스키마가 `ardp`이고 DDL·SQL 참조에 스키마명이 명시되어 있는가?
- 테이블 접두사가 소유 모듈과 일치하는가?
- 테이블명이 소문자 `snake_case`, 단수형이며 역할을 설명하는가?
- 컬럼명이 의미에 맞는 패턴을 따르는가?
- 식별자와 순번을 `_id`와 `_seq`로 구분했는가?
- 동일 의미의 컬럼명과 참조키 타입이 일관되는가?
- 이름을 변경했다면 관련 DDL, 마이그레이션, ORM 모델, SQL 참조에 반영했는가?
