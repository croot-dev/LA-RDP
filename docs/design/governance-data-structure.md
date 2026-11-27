# Governance Data 설계

## 1. 범위와 식별자

| 항목           | 기준                                                                                      |
| -------------- | ----------------------------------------------------------------------------------------- |
| GD 그룹        | GDB 빌드 `job_id`로 식별. 생성 완료 후 데이터 변경 없음                                 |
| 작업           | `ardp-handler`의 `ardp.orc_job`                                                       |
| `id`         | `gov_gd_group`의 `BIGINT` sequence ID. 생성 요청과 화면 상태 추적                     |
| `gdb_job_id` | GDB `job_id` UUID. 작업 쪽에서는 `orc_job.parameters.gd_job_ids`에 UUID 문자열로 저장 |

- 화면 경로: UI → `ardp-app-api` → `ardp-governance` → GDB. GDB 주소: `ARDP_GD_URL`.
- 소유: `gov_gd_group`은 `ardp-governance`, 작업의 GD 선택(`orc_job.parameters.gd_job_ids`)은 `ardp-handler`. 컴포넌트 간 FK 없음.
- GDB 상태: `ardp-governance` 주기 조회. GDB 완료 콜백 없음.
- GD 삭제: GDB 삭제 API 없음. `ardp-governance`가 `ARDP_DCE_GOVERNANCE_PATH`의 GD LanceDB에서 대상 행 삭제.
- 시퀀스 다이어그램에서 중계 전용 `ardp-app-api` 생략.

**S3 경로** (`s3://ardp/component/governance-builder/`)

| 경로                                        | 내용                                                                                                                                                                              |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `upload/{yyyyMMddHHmmss}_{id}/{filename}` | 업로드 원본. 접두 경로가 `input_uri`. `id`는 `gov_gd_group.id`, 시각은 그룹 생성 시각(UTC). `filename`은 원래 파일명(GDB가 확장자로 형식 판단, 상대 키를 문서명으로 사용) |
| `db/governance/`                          | GDB `output_uri` = `ARDP_DCE_GOVERNANCE_PATH`. 모든 GD 그룹의 Lance 테이블 공용, `job_id`로 구분                                                                            |

- `input_uri`는 그룹 생성 시 서버가 확정. 그룹이 먼저 있어야 하므로 순서는 생성 → 업로드 → 빌드 시작.
- 같은 그룹에 같은 `filename` 재업로드 거부(409).
- `output_uri`에 기본 경로 루트 금지: GDB는 `input_uri`를 포함하는 `output_uri`를 거부.

## 2. 데이터 구조

### 2.1 `gov_gd_group`

GD 목록·생성 상태·삭제 상태 관리. 생성 결과는 GDB `report.json`, 지식·용어·출처 상세는 GDB 조회 경로 사용.

| 컬럼                       | 타입         | 필수 | 용도                                                           |
| -------------------------- | ------------ | ---- | -------------------------------------------------------------- |
| `id`                     | BIGINT       | O    | sequence로 발급하는 내부 ID, PK                                |
| `gdb_job_id`             | UUID         | —   | GDB `job_id`, 유니크. 상태 조회·GD 그룹 식별                |
| `name`                   | VARCHAR(200) | O    | 화면 표시 이름                                                 |
| `status`                 | VARCHAR(20)  | O    | `CREATING`, `READY`, `FAILED`, `DELETING`, `DELETED` |
| `input_uri`              | TEXT         | O    | 업로드 파일 S3 위치. 유니크. 재생성 입력                       |
| `report_uri`             | TEXT         | —   | GDB 상태 응답의 `report_uri`                                 |
| `status_msg`             | TEXT         | —   | 마지막 요청·조회·생성·삭제 오류                             |
| `created_at`             | TIMESTAMPTZ  | O    | 최초 등록 시각                                                 |
| `updated_at`             | TIMESTAMPTZ  | O    | 마지막 상태 변경 시각                                          |
| `deleted_at`             | TIMESTAMPTZ  | —   | 삭제 완료 시각                                                 |
| `last_status_checked_at` | TIMESTAMPTZ  | —   | 마지막 GDB 상태 조회 시각                                      |

- 동시 생성·재생성 최대 1건: `status IN ('CREATING', 'CANCELLING')` 부분 유니크 인덱스(`014`). 취소 중에도 GDB가 Lance에 쓸 수 있어 슬롯 유지.
- 다른 그룹이 `CREATING`·`CANCELLING`이면 Lance를 건드리는 삭제·재생성 거절(409). 삭제는 지운 뒤 이전 버전을 남기지 않고 정리(`optimize(cleanup_older_than=0)`)하므로 GDB 쓰기와 겹치면 안 됨.
- `READY` 조건: `gdb_job_id` 존재. 새 작업에는 `READY` 그룹만 선택 허용.
- 조회 인덱스: `status`, `created_at`. 상태 변경 시 `updated_at` 갱신.

```mermaid
stateDiagram-v2
	direction LR
    [*] --> CREATING: 최초 생성
    CREATING --> READY: GDB completed
    CREATING --> FAILED: GDB failed 또는 cancelled
    CREATING --> CANCELLING: 취소 요청 접수
    CANCELLING --> FAILED: GDB cancelled 또는 failed
    CANCELLING --> READY: 취소 전에 GDB completed
    FAILED --> CREATING: 재생성
    READY --> DELETING: 삭제 요청
    FAILED --> DELETING: 삭제 요청
    DELETING --> READY: 참조 발견, 원래 READY
    DELETING --> FAILED: 참조 발견, 원래 FAILED
    DELETING --> DELETING: 데이터 삭제 재시도
    DELETING --> DELETED: 데이터 삭제 완료
```

### 2.2 작업의 GD 선택 — `orc_job.parameters.gd_job_ids`

작업 등록 요청의 `parameters`에 DCE가 받을 값 그대로 저장.

| 작업 옵션 | `parameters.gd_job_ids`     | DCE 동작          |
| --------- | ----------------------------- | ----------------- |
| GD 미사용 | 키 없음                       | GD 조회 생략      |
| 전체 사용 | `[]`                        | 실행 시점 GD 전체 |
| 특정 그룹 | `["job-a", "job-b"]` (정렬) | `job_id` 필터   |

- 값: 문자열 배열. `null`·빈 문자열·쉼표 구분 문자열·중복 금지.
- DCE 전달: `parameters` 그대로. 받는 단계는 의미 분석(`semantic`)만 — `own_parameters`로 한정(`stages/table.py`).
- 불변: `orc_job.parameters`는 등록 시 INSERT만 하고 갱신 경로 없음. run의 `parameters`는 매번 `job.parameters`에서 생성(`stages/external._parameters`). 등록 때 확인한 값이 그대로 DCE에 전달됨.
- 참조 조회: `parameters->'gd_job_ids' ? :gdb_job_id`. 작업 상태 무관, `CANCELED` 포함.
- `rerun`·`supersedes`: 옛 작업의 `parameters`를 복사하므로 새 작업도 자동으로 참조에 포함.
- 예외: handler는 `parameters`를 해석하지 않는 것이 원칙. `gd_job_ids`만 참조 조회에서 읽음(값 변경 없음).
- 작업별 GD Lance 병합·복제 없음.
- 전체 사용: GD 삭제를 막지 않으며 재실행 시 대상 집합 변경 가능.

## 3. GD 생성과 상태 확인

1. 화면: `/governance/knowledge`의 탭 두 개. 기본 탭 `지식 그룹`은 GD 목록이고 행을 고르면 상세 Dialog가 그 그룹의 `job_id` 행만 Lance에서 조회해 표시. `전체 지식` 탭은 Lance 표 전체. `지식 생성` 폼에서 이름·파일(복수) 입력. 작업 생성 화면에는 파일 입력 없음.
2. 그룹 생성: `{name}` → DB sequence로 `id` 발급, `CREATING`(`gdb_job_id` 없음) 등록, `input_uri` 확정. 생성 슬롯은 이때부터 점유.
3. 파일 업로드: 파일마다 `id`의 `input_uri` 밑에 저장. 업로드마다 `updated_at` 갱신.
4. 빌드 시작: GDB 생성 요청 → 반환 `job_id`를 `gdb_job_id`에 저장.
5. 재시도: 업로드 중 실패하면 화면이 같은 `id`로 이어서 업로드(이미 있는 파일의 409는 건너뜀).
6. 서버 상태 확인: GDB `accepted`·`running` → 현재 상태 유지(`CREATING` 또는 `CANCELLING`); `cancelling` → `CANCELLING`; `completed` → `READY`; `failed`·`cancelled`·`job_not_found` → `FAILED`.
7. 화면 상태 표시: `ardp-governance` GD 상태 주기 조회. 화면 종료 후에도 서버 확인 지속.
8. 상세 Dialog: `report_uri`의 `report.json`과 GDB 상세 조회 경로 사용.

```mermaid
sequenceDiagram
    actor User as 사용자
    participant UI as 지식 관리 UI
    participant Gov as ardp-governance
    participant GovDB as 거버넌스 DB
    participant S3 as 입력 파일 S3
    participant GDB as GDB
    participant Monitor as 상태 확인 작업
    User->>UI: 이름·파일 입력 후 생성
    UI->>Gov: GD 생성 요청 {name}
    Gov->>GovDB: sequence ID 발급, CREATING 등록, input_uri 확정
    Gov-->>UI: id
    loop 파일마다
        UI->>Gov: 파일 업로드 (id)
        Gov->>S3: upload/{yyyyMMddHHmmss}_{id}/{filename} 저장
    end
    UI->>Gov: 빌드 시작 (id)
    Gov->>GDB: 빌드 요청
    GDB-->>Gov: job_id
    Gov->>GovDB: gov_gd_group.gdb_job_id 저장
    Gov-->>UI: id, CREATING
    par 서버 상태 확인
        loop GDB 종료 상태까지
            Monitor->>GDB: job_id 상태 조회
            GDB-->>Monitor: status, report_uri
        end
        Monitor->>GovDB: gov_gd_group의 gdb_job_id 확인 후 상태 반영
    and 화면 표시
        loop 화면이 열려 있는 동안
            UI->>Gov: GD 상태 조회
            Gov->>GovDB: gov_gd_group 상태 조회
            Gov-->>UI: 저장된 상태
        end
    end
```

**오류·재시작**

- GDB 요청 실패·`job_id` 미수신: `FAILED`, `status_msg` 기록.
- `gdb_job_id` 없는 `CREATING`(업로드 중단·GDB 응답 유실)이 마지막 갱신 후 10분 지남: `FAILED`, `status_msg` 기록. GDB에 작업 목록 조회가 없어 `input_uri`로 복구 불가. 업로드된 파일로 재생성하거나 삭제.
- GDB `job_not_found`(GDB 재시작으로 작업 소실): `FAILED`.
- 상태 조회 오류: 다음 주기 재시도. 서버 재시작 후 `CREATING` 조회 재개. 경과 시간만으로 실패 처리 금지.
- 조회 주기: GDB 권장값 우선; 없으면 1~5분. 지속 실패 시 경보.
- `report_uri`: GDB 상태 응답값 사용. 경로 조합 금지.
- GDB `completed`의 문서별 `partial`·`failed`: GD 상태는 `READY`; 상세 Dialog에서 문서별 결과 표시.

## 4. GD 생성 취소·재생성

### 4.1 취소

- 취소 가능: `CREATING` + `gdb_job_id` 존재. UI → `ardp-governance` → GDB 취소 API.
- GDB 계약: `POST /v1/knowledge_build/cancel`, `{"job_id":"…"}`. `cancelling` → `cancelled` 비동기 완료.
- GDB가 취소를 접수하면 `CANCELLING`. GDB `cancelled` 확인 후 `FAILED`; 먼저 `completed`면 `READY`. `CANCELLING`에서는 취소·삭제 불가.
- `gdb_job_id` 없음: 취소 비활성화, 식별자 복구 전 생성 슬롯 유지.
- 취소 빌드의 잔여 Lance 행: 재생성·삭제 시 이전 `gdb_job_id`로 제거.

```mermaid
sequenceDiagram
    actor User as 사용자
    participant UI as 지식 관리 UI
    participant Gov as ardp-governance
    participant GovDB as 거버넌스 DB
    participant GDB as GDB
    participant Monitor as 상태 확인 작업
    User->>UI: GD 생성 취소
    UI->>Gov: 취소 요청
    Gov->>GovDB: gov_gd_group의 상태·gdb_job_id 조회
    alt gdb_job_id 있음
        Gov->>GDB: job_id 취소 요청
        GDB-->>Gov: 취소 접수
        Gov->>GovDB: gov_gd_group에 CANCELLING 기록
        Gov-->>UI: 취소 중
        Monitor->>GDB: job_id 상태 조회
        GDB-->>Monitor: cancelled 또는 completed
        Monitor->>GovDB: gov_gd_group에 FAILED 또는 READY 반영
    else gdb_job_id 없음
        Gov-->>UI: 식별자 복구 전 취소 불가
    end
```

### 4.2 재생성

- 대상: `FAILED`. 입력: 기존 이름·업로드 파일. `gov_gd_group.id` 유지.
- GDB 재요청 전: 이전 `gdb_job_id`의 잔여 Lance 행 삭제. 실패 시 `FAILED` 유지.
- 새 GDB `job_id` → `gdb_job_id` 갱신. 이전 작업의 지연 상태 응답 무시.
- 상태·화면 조회: [§3](#3-gd-생성과-상태-확인)과 동일.

```mermaid
sequenceDiagram
    actor User as 사용자
    participant Gov as ardp-governance
    participant GovDB as 거버넌스 DB
    participant Lance as GD LanceDB
    participant GDB as GDB
    participant Monitor as 상태 확인 작업
    User->>Gov: FAILED GD 재생성
    Gov->>GovDB: gov_gd_group 상태 확인
    opt 이전 gdb_job_id 있음
        Gov->>Lance: 잔여 행 삭제
    end
    Gov->>GovDB: gov_gd_group을 CREATING으로 전환
    Gov->>GDB: 기존 입력으로 빌드 요청
    GDB-->>Gov: 새 job_id
    Gov->>GovDB: gov_gd_group.gdb_job_id 갱신
    Gov-->>User: CREATING
    Monitor->>GDB: 새 job_id 상태 조회 반복
    GDB-->>Monitor: 종료 상태
    Monitor->>GovDB: gov_gd_group의 gdb_job_id 확인 후 상태 반영
```

## 5. 작업 등록·실행·삭제

### 5.1 등록과 DCE 호출

1. 작업 옵션: `ardp-governance`의 `READY` GD 그룹 목록. 파일 선택 없음.
2. 등록: 선택 결과를 `parameters.gd_job_ids`에 담아 `POST /jobs`.
3. DCE 호출: `parameters.gd_job_ids`를 그대로 전달([§2.2](#22-작업의-gd-선택--orc_jobparametersgd_job_ids)).

```mermaid
sequenceDiagram
    actor User as 사용자
    participant Handler as ardp-handler
    participant JobDB as 작업 DB
    participant DCE as DCE
    participant Lance as GD LanceDB
    User->>Handler: parameters.gd_job_ids와 작업 생성
    Handler->>JobDB: orc_job 저장
    User->>Handler: 작업 실행
    Handler->>DCE: job.parameters의 gd_job_ids 그대로 전달
    DCE->>Lance: 키 없음은 조회 생략, 빈 배열은 전체, 값은 job_id 필터
```

### 5.2 작업 삭제

- 작업 물리 삭제 → `orc_job` 행과 함께 `gd_job_ids` 참조 소멸. GD 데이터 유지.
- 작업 취소(`CANCELED`) → 참조 유지, GD 삭제 제한 유지.

## 6. GD 삭제

- 대상: `READY`·`FAILED`; 실패 후 재시도는 `DELETING`. `CREATING` 삭제 금지.
- 확인 Dialog: GD 이름·데이터 삭제·새 작업 선택 불가 안내.
- `DELETING` 기록 → `ardp-handler`의 참조 작업 조회(`ARDP_HANDLER_CALLBACK_URL`). `gd_job_ids`에 그 그룹을 가진 작업이 하나라도 있거나 조회 오류면 삭제 거부. 작업 상태와 무관.
- 거부 시 원래 상태로 복원. 삭제 재시도 중이던 행은 `DELETING` 유지(부분 삭제 가능성 때문에 `READY` 복원 금지).
- 참조 없음: `ardp-governance`가 각 GD LanceDB 테이블의 `job_id = gdb_job_id` 행 삭제. `gdb_job_id` 없으면 생략.
- 완료: `DELETED`, `deleted_at` 기록. Lance 삭제 실패: `DELETING`·`status_msg` 유지, 재요청 시 남은 행 삭제.
- `DELETED` 그룹: 기본 목록·새 작업 선택 목록에서 제외. GD 입력 파일은 재생성 정책에 따라 보존.

```mermaid
sequenceDiagram
    actor User as 사용자
    participant Gov as ardp-governance
    participant GovDB as 거버넌스 DB
    participant Handler as ardp-handler
    participant Lance as GD LanceDB
    User->>Gov: GD 삭제 요청
    Gov->>GovDB: gov_gd_group을 DELETING으로 전환
    Gov->>Handler: gdb_job_id 참조 작업 조회
    alt 참조 작업 있음 또는 조회 실패
        Gov->>GovDB: gov_gd_group 원래 상태 복원 또는 DELETING 유지
        Gov-->>User: 삭제 거부
    else 참조 없음
        Gov->>Lance: job_id가 gdb_job_id인 행 삭제
        alt 삭제 성공
            Gov->>GovDB: gov_gd_group에 DELETED·deleted_at 기록
            Gov-->>User: 삭제 완료
        else 삭제 실패
            Gov->>GovDB: gov_gd_group에 DELETING·status_msg 기록
            Gov-->>User: 재시도 안내
        end
    end
```

## 7. API 작업 목록

### 7.1 `ardp-governance` — 신규

| 메서드·경로                             | 용도                                                                  | 호출자                     | 비고                                                                                     |
| ---------------------------------------- | --------------------------------------------------------------------- | -------------------------- | ---------------------------------------------------------------------------------------- |
| `POST /gd_groups`                      | GD 생성. `{name}` → sequence ID로 `CREATING`, `input_uri` 확정 | UI                         | 201. `CREATING`·`CANCELLING` 존재 시 409                                            |
| `POST /gd_groups/{id}/files?filename=` | 파일 1개 업로드. 본문이 파일                                          | UI                         | `gdb_job_id` 없는 `CREATING`만. 같은 이름 409, 형식·빈 파일 400, 100 MB 초과 413    |
| `POST /gd_groups/{id}/start`           | GDB 빌드 요청                                                         | UI                         | 업로드 파일 없음·이미 시작 시 409. GDB 실패 시 `FAILED`·502                          |
| `GET /gd_groups`                       | GD 목록. `status` 필터                                              | UI(지식 관리·작업 옵션)   | 기본: `DELETED` 제외. 작업 옵션은 `status=READY`                                     |
| `GET /gd_groups/{id}`                  | GD 상세·상태                                                         | UI(상태 폴링·상세 Dialog) | DB 저장값 반환. GDB 직접 조회 없음                                                       |
| `GET /gd_groups/{id}/report`           | `report.json` 내용                                                  | UI(상세 Dialog)            | 화면은 S3를 모름. `report_uri` 없으면 404                                              |
| `POST /gd_groups/{id}/cancel`          | 생성 취소                                                             | UI                         | `CREATING` + `gdb_job_id` 존재 시만. 202, 상태 `CANCELLING`                        |
| `POST /gd_groups/{id}/rebuild`         | 재생성                                                                | UI                         | `FAILED`만. 이전 Lance 행 삭제 후 GDB 재요청. `CREATING`·`CANCELLING` 존재 시 409 |
| `DELETE /gd_groups/{id}`               | GD 삭제                                                               | UI                         | 동기. 완료 200 / 참조 작업 있음 409(작업 목록) / Lance 실패 5xx(`DELETING` 유지)       |
| `GET /gd_groups/{id}/tables/{name}`    | 이 그룹이 만든 Lance 행. 서버가 `gdb_job_id`로 거름                 | UI(상세 Dialog)            | `gdb_job_id` 없음·표에 `job_id` 컬럼 없음 409                                       |
| `GET /gd_tables`                       | Lance 표 이름·저장 경로                                              | UI(전체 지식)              |                                                                                          |
| `GET /gd_tables/{name}`                | 모든 그룹을 합친 Lance 행                                             | UI(전체 지식)              | `offset`·`limit`·`id`(ID 앞부분)                                                 |

- 경로 규칙: 화면용 API라 다른 governance 리소스(`/terms`·`/rules`)처럼 `/v1` 없이 리소스 이름만. `/v1/{module_id}/execute`는 파이프라인 모듈 자리.
- 옮김: `/v1/knowledge_lance/tables…` → `/gd_tables…`. 저장 기술 이름(`lance`)을 URL에서 뺌.
- 삭제: `POST /v1/knowledge_lance/upload`(batch 발급 업로드). 업로드는 `POST /gd_groups/{id}/files`로 이동.
- `gdb_job_id`는 GDB 형식(32자 hex)으로 주고받음. GDB가 문자열로 비교하므로 대시 형식은 `job_not_found`.
- 내부 작업(API 아님): Monitor — `CREATING` 행의 GDB 상태 주기 조회, `gdb_job_id` 없는 행 복구.

### 7.2 `ardp-handler` — 신규·변경

| 구분 | 메서드·경로                         | 용도                                                                                    | 호출자                            |
| ---- | ------------------------------------ | --------------------------------------------------------------------------------------- | --------------------------------- |
| 신규 | `GET /gd_groups/{gdb_job_id}/jobs` | `parameters.gd_job_ids`에 그 그룹을 가진 작업 목록. 작업 상태 무관, `CANCELED` 포함 | `ardp-governance`(삭제 전 확인) |

- `stages/table.py`: 의미 분석 단계 `own_parameters`에 `gd_job_ids` 추가.

### 7.3 `ardp-app-api`·프론트

- governance 중계: `ARDP_GOVERNANCE_PREFIX` 경로.
- 7.1·7.2의 요청·응답 모델을 `ardp-app-api`에 선언 → `openapi.json` 갱신 → `@ardp/api-client` 재생성.
- 지식 관리 화면은 7.1만 호출. governance-builder 직접 호출 금지.
