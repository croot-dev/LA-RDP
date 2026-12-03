# ardp-packager 아키텍처

## 개요

| 항목 | 내용 |
|---|---|
| 대상 | `ardp-packager` (HTTP 서비스, 포트 8104) |
| 기능 | 봉인(bundling): Job 산출물을 tar.gz 팩으로 생성<br/>발행(publishing): 팩을 Job 의 목적지 FTP 로 전송 |
| 버전 | 0.2.0 |
| 관련 문서 | 인터페이스 정본: `contracts/interface.md`<br/>봉인 설계: `docs/superpowers/specs/2026-10-13-packager-bundling-design.md`<br/>발행 설계: `docs/superpowers/specs/2026-10-13-packager-publishing-design.md` |

---

## 1. 시스템 구성

패키저는 오케스트레이터의 작업 요청을 HTTP 로 수신하고, 처리 결과를 콜백으로 반환한다.
봉인 대상 조회에 한해 오케스트레이터 테이블을 직접 SELECT 한다
(`contracts/component-surface.md` §6 예외 조항).

```mermaid
flowchart LR
    ORC["ardp-handler<br/>Dagster 센서 · 콜백 수신 :3071"]
    PKG["ardp-packager :8104"]
    DB[("Postgres<br/>ardp.orc_* 테이블")]
    S3[("SeaweedFS S3<br/>s3://ardp/job/…")]
    FTP[("목적지 FTP<br/>Job 에 등록된 base_path")]

    ORC -- "POST /bundling/execute<br/>POST /publishing/execute" --> PKG
    PKG -- "POST callback_url" --> ORC
    PKG -- "SELECT 전용" --> DB
    PKG -- "원본 조회 · tar.gz 업로드" --> S3
    PKG -- "tar.gz · .sha256 업로드" --> FTP
```

| 연동 대상 | 방식 | 용도 |
|---|---|---|
| 오케스트레이터 | HTTP (요청 수신, 콜백 발신) | 작업 요청과 결과 보고 |
| Postgres | psycopg, SELECT 전용 | 봉인 대상 run 조회, 목적지 접속 정보 조회 |
| S3 | boto3 | 원본 산출물 조회, 팩 및 메타 파일 저장 |
| 목적지 FTP | ftplib, 바이너리 모드 | 팩 전송 |

## 2. 파이프라인 내 위치

봉인과 발행은 파이프라인의 5단계와 6단계이며, 둘 다 `n-file` 배리어 단계다. Job 당 각각 run 1건이 생성된다.

```mermaid
flowchart LR
    C["1 수집<br/>connector/main"] --> E["2 추출<br/>extractor/main"]
    E --> S["3 의미 분석<br/>domain-context/semantic_analysis"]
    S --> R["4 관계 분석<br/>domain-context/relation_analysis<br/>배리어"]
    R --> B["5 봉인<br/>packager/bundling<br/>배리어"]
    B --> P["6 발행<br/>packager/publishing<br/>배리어 · 목적지"]
```

| run | 생성 시점 | 미생성 조건 |
|---|---|---|
| bundling | 관계 분석 run 의 `COMPLETED` 콜백 처리 트랜잭션에서 `REQUESTED` 로 생성. 1~4단계에 미종료 run 이 없어야 함 | 앞 단계 성공 run 이 0건이면 생성하지 않고 Job 을 실패 처리 |
| publishing | bundling run 의 `COMPLETED` 콜백 처리 시 생성. Job 의 목적지 `job_connection_id` 를 함께 기록 | 목적지 커넥션이 없으면 Job 을 실패 처리 |

Dagster 센서가 30초 주기로 `REQUESTED` 행을 조회하고, 패키저 `/health` 응답이 200 이면 요청을 전송한다.
동시 전송 건수는 모듈별로 `ARDP_IN_FLIGHT_LIMIT_PACKAGER` 값으로 제한된다.

## 3. 봉인 처리 흐름

```mermaid
sequenceDiagram
    autonumber
    participant O as 오케스트레이터
    participant P as 패키저
    participant D as Postgres
    participant S as S3

    O->>P: POST /bundling/execute {output_uri, callback_url}
    P-->>O: 202 accepted
    Note over P: 이후 처리는 백그라운드 스레드에서 수행
    P->>D: Job 제목 · run 목록 SELECT (서버 측 커서)
    Note over P: run 별 lineage 레코드를 임시 파일에 기록<br/>semantic 단계까지 성공한 문서 선택
    P->>S: 미완료 멀티파트 업로드 정리 (abort_stale)
    loop 문서 run 별
        P->>S: 원본 파일 스트리밍 조회 (컴포넌트 manifest 먼저)
        Note over P: 읽은 해시를 컴포넌트 manifest 와 대조 (§4.1)
        P->>S: 64MB 단위 멀티파트 업로드 · sha256 계산
    end
    P->>S: lineage.jsonl → job.json → quality.json → manifest.json → checksums.txt 추가 · 업로드 완료
    P->>O: 콜백 COMPLETED {output_uri: …/{job}_{run}.tar.gz}
```

- 동일 run_id 의 요청이 재수신되면 진행 중인 봉인을 중단하고, 새 요청의 결과만 저장한다.
- 메타 파일은 tar 안에만 둔다. run 경로에 같은 내용의 사본을 따로 저장하지 않는다 (2026-11-27).
- 콜백은 연결 오류와 5xx 응답에 한해 최대 3회 전송한다. 시도 사이에 2초, 4초를 기다리고 시도마다 타임아웃은 30초다 (`callbacks.send_callback`).

### 3.1 문서 선택 규칙

`orc_run` 은 run 별 최신 시도만 조회하며, 엣지(`orc_run_edge`)도 해당 시도에 연결된 것만 사용한다.
수집 run 을 루트로 엣지를 추적하여 세 단계가 모두 `COMPLETED` 인 문서만 팩에 포함한다.

```mermaid
flowchart TD
    A["수집 run<br/>COMPLETED"] --> B{"하위 추출 run<br/>COMPLETED?"}
    B -- 아니오 --> X["팩 제외<br/>lineage.jsonl 에만 기록"]
    B -- 예 --> C{"하위 의미 분석 run<br/>COMPLETED?"}
    C -- 아니오 --> X
    C -- 예 --> IN["팩 포함<br/>data/extract · semantic<br/>include_raw 이면 data/raw"]
```

수집 원본(`data/raw`)은 봉인 요청의 `parameters.include_raw` 가 `true`(불리언)일 때만 넣는다.
기본값은 넣지 않는 것이다. 이 값은 Job 등록 때의 `parameters` 가 그대로 넘어온 것이다.
넣지 않아도 문서 선택 규칙은 같고, 수집 run 은 `lineage.jsonl` 에 `packaged: false` 로 남는다.

봉인, 발행 run 은 `data/` 에 포함하지 않고 `lineage.jsonl` 에만 기록한다. 관계 분석은 §4 를 따른다.
포함 대상 문서가 0건이면 `봉인 실패: NothingToPack` 사유로 실패 콜백을 전송한다.

### 3.2 스트리밍 업로드 구조

원본 파일을 로컬 디스크나 메모리에 전부 내려받지 않는다. S3 GET 응답 본문을 읽는 즉시 tar 에 기록하고,
gzip 으로 압축된 결과가 64MB 에 도달할 때마다 멀티파트 업로드의 조각(part) 하나로 전송한다.
읽기, 압축, 업로드가 하나의 연속된 스트림으로 연결되어 있어 팩 크기와 관계없이 메모리 사용량이 일정하다.

```mermaid
sequenceDiagram
    autonumber
    box rgb(235,242,255) DB 영역
        participant DB as Postgres<br/>orc_run
    end
    box rgb(255,248,225) 패키저 컨테이너
        participant P as 봉인 처리<br/>bundling/workflow.py · tarfile w|gz
        participant M as MultipartUpload<br/>메모리 버퍼 최대 64MB
        participant L as lineage 임시 파일<br/>로컬 디스크
    end
    box rgb(232,245,233) S3 영역
        participant SI as 원본 run 폴더
        participant SO as 결과 경로<br/>{job}_{run}.tar.gz
    end

    P->>DB: SELECT run 목록 · output_uri
    P->>L: run 별 lineage 레코드 기록
    P->>SO: 미완료 업로드 취소 (abort_stale)
    P->>M: 업로드 객체 생성
    M->>SO: CreateMultipartUpload (Bucket · Key 만 전달)
    SO-->>M: UploadId (오브젝트는 아직 없음)
    loop 포함 문서의 run 폴더마다
        P->>SI: ListObjectsV2 (output_uri 폴더)
        SI-->>P: 파일 Key · 크기 목록
        loop 폴더 안 파일마다
            P->>SI: GetObject
            SI-->>P: 응답 본문 스트림 (16KB 씩 읽음)
            P->>M: tar 기록 · gzip 압축 바이트 write
            opt 버퍼가 64MB 초과
                M->>SO: UploadPart (UploadId · 조각 번호 · 64MB)
                SO-->>M: ETag
            end
        end
    end
    L->>P: lineage.jsonl 읽기
    P->>M: lineage.jsonl · job.json · manifest.json · checksums.txt 기록
    M->>SO: UploadPart (남은 버퍼 = 마지막 조각)
    M->>SO: CompleteMultipartUpload (UploadId · ETag 목록)
    Note over SO: 이 시점에 tar.gz 오브젝트가 생성됨
```

| 영역 | 머무는 데이터 | 크기 | 수명 |
|---|---|---|---|
| S3 원본 | 수집 · 추출 · 의미 분석 run 의 산출물 | 원본 전체 | 변경 없음. 읽기만 함 |
| 패키저 메모리 | 읽기 청크(16KB), gzip 압축 상태, 업로드 버퍼(최대 64MB), 전송 중인 조각 복사본(64MB) | 팩 크기와 무관하게 약 130MB 내외 (4.5GB 팩 실측 138MB) | 조각 전송이 끝나면 해제 |
| 패키저 로컬 디스크 | `lineage.jsonl` 임시 파일(run 레코드 기록용, `packaged` 반영본) | Job 의 run 수에 비례. 수만 건 기준 수백 MB | 봉인 종료 시 자동 삭제 (`tempfile.TemporaryFile`) |
| S3 결과 | 전송된 조각(part). 조각은 완료 전에는 일반 오브젝트로 보이지 않음 | 압축된 팩 크기 | `CompleteMultipartUpload` 시 하나의 tar.gz 로 합쳐짐. 실패 시 `AbortMultipartUpload` 로 폐기 |

원본 파일과 tar.gz 전체는 패키저 메모리와 로컬 디스크 어디에도 저장되지 않는다.
로컬 디스크에 쓰는 것은 `lineage.jsonl` 임시 파일뿐이다.

`w|gz` 는 Python `tarfile` 의 모드 문자열이다. `w` 는 쓰기, `|` 는 되감기(seek) 없이 앞으로만 쓰는 스트림 모드,
`gz` 는 gzip 압축을 뜻한다. 이미 전송한 조각을 수정할 수 없는 멀티파트 업로드에 기록하기 위해 스트림 모드를 사용한다.
스트림 모드는 tar 헤더에 파일 크기를 먼저 기록하므로, S3 목록의 크기를 미리 전달하고 실제로 읽은 크기와 비교한다.

처리 단계는 다음과 같다.

| 단계 | 처리 | 코드 |
|---|---|---|
| 1. 대상 조회 | DB `orc_run` 에서 포함할 문서 run(수집, 추출, 의미 분석)의 `output_uri` 를 조회. `output_uri` 가 파일이면 그 파일이 있는 폴더를 원본 위치로 사용 | `db.py` `RUNS_SQL`, `bundling/workflow.py` `prefix_of` |
| 2. 업로드 시작 | 대상 키에 남은 미완료 업로드를 취소한 뒤 `CreateMultipartUpload` 로 UploadId 발급. 이 호출은 Bucket 과 Key(최종 오브젝트 이름)만 전달하며 오브젝트를 생성하지 않음. 원본 조회 전에 1회 수행 | `storage.abort_stale`, `MultipartUpload.__init__` |
| 3. 파일 목록 | run 폴더마다 `ListObjectsV2` 로 파일 Key 와 크기를 조회. 1,000건 초과 시 다음 페이지까지 조회. 파일이 없으면 `MissingOutput` 으로 중단 | `S3Storage.list` |
| 4. 원본 조회 | 목록의 파일마다 `GetObject` 를 호출하고 응답 본문을 파일 객체로 사용. 본문 전체를 미리 읽지 않음. 컴포넌트 manifest 는 폴더에서 먼저 읽고, 작아서 한 번에 읽어 파싱한다 | `S3Storage.open`, `bundling/workflow.py` `_add_run_files` |
| 5. tar 기록 | `tarfile` 이 원본 본문을 16KB 씩 읽어 tar 항목으로 기록. 헤더의 크기는 3단계의 목록 크기를 사용하고, 읽는 동안 원본 sha256 과 바이트 수를 계산 | `TarWriter.add_stream`, `_Hashing` |
| 5-1. 무결성 대조 | 5단계에서 계산한 해시와 크기를 컴포넌트가 신고한 값과 비교하고 결과를 모은다. 봉인을 막지 않는다 (§4.1) | `bundling/integrity.py` `Checker` |
| 6. 압축 | `w\|gz` 스트림 모드로 열린 `tarfile` 이 기록과 동시에 gzip 압축하여 `MultipartUpload.write` 로 전달 | `tarfile.open(mode="w\|gz")` |
| 7. 조각 전송 | 압축 바이트를 버퍼에 누적하고, 64MB 이상이 되면 앞쪽 64MB 를 잘라 2단계의 UploadId 로 `UploadPart` 전송. 응답 ETag 를 순서대로 보관 | `MultipartUpload.write`, `_send` |
| 8. 업로드 완료 | `lineage.jsonl`, `job.json`, `quality.json`, `manifest.json`, `checksums.txt` 까지 기록한 뒤 남은 버퍼를 마지막 조각으로 전송하고 `CompleteMultipartUpload` 호출 | `bundling/workflow.py` `_add_metadata`, `MultipartUpload.complete` |
| 실패 처리 | 2~8단계 중 예외가 발생하면 `AbortMultipartUpload` 로 전송된 조각을 모두 폐기 | `bundling/workflow.py` `_abort_upload`, `MultipartUpload.abort` |

설계상 제약과 검증 항목은 다음과 같다.

| 항목 | 내용 |
|---|---|
| 조각 단위 | 원본 파일 단위가 아니라 압축된 tar.gz 스트림 전체를 64MB (`archive.PART_SIZE`) 씩 나눈다 |
| 조각 1개 (팩 64MB 이하) | 업로드 완료 시 버퍼 전체를 조각 1개로 전송한다. 이 조각이 마지막 조각이므로 크기 하한이 없다. 예: 1MB 파일 2개짜리 팩 |
| 조각 2개 이상 (팩 64MB 초과) | 마지막을 제외한 조각은 모두 64MB 로 전송되어 S3 하한(5MB 이상)을 충족한다. 마지막 조각은 남은 바이트 전부이며 크기 하한이 없다 |
| 최대 크기 | S3 조각 수 상한 10,000 개 기준 약 640GB |
| 메모리 | 버퍼 1개(최대 64MB 와 마지막 write 분량)와 전송용 조각 복사본 1개. 4.5GB 팩 기준 실측 약 138MB |
| 크기 검증 | S3 목록의 크기와 실제로 읽은 바이트 수가 다르면 `SizeMismatch` 로 중단. 원본이 봉인 도중 변경된 경우를 차단 |
| 해시 | 원본 파일별 sha256 은 `manifest.json` 과 `checksums.txt` 에, 압축 결과 전체의 sha256 은 콜백 `status_msg` 에 기록. 표기는 외주 산출물과 같게 둔다. 계보(콜백 `status_msg` · `lineage.jsonl`)는 `sha256:<hex>`, manifest 와 `checksums.txt` 는 접두사 없는 소문자 64자 hex 다 |
| 순차 처리 | `w\|gz` 는 되감기(seek) 없는 순차 스트림이다. 따라서 tar 내부 파일 순서가 곧 기록 순서이며, `checksums.txt` 를 마지막에 둘 수 있음 |

`lineage.jsonl` 은 조회 단계에서 임시 파일에 먼저 기록한다. 문서 수만 건 규모에서 수백 MB 에 이를 수 있어 메모리에 보관하지 않는다.

## 4. 팩 구조

저장 경로는 `s3://ardp/job/{job_id}/{packager component_id}/{bundling run_id}/` 이다.

```mermaid
flowchart LR
    subgraph RUN["bundling run 경로"]
        T["{job_id}_{yyyymmddhhmmss}.tar.gz"]
    end
    subgraph TAR["tar.gz 내부 · {job_id}_{yyyymmddhhmmss}/"]
        D1["data/raw/{doc_id}/… · include_raw 일 때만"]
        D2["data/extract/{doc_id}/…"]
        D3["data/semantic/{doc_id}/…"]
        D4["data/relation/… · Job 당 하나"]
        L2["metadata/lineage.jsonl"]
        J2["metadata/job.json"]
        Q2["metadata/quality.json"]
        M2["manifest.json"]
        C2["checksums.txt"]
        D1 --> D2 --> D3 --> D4 --> L2 --> J2 --> Q2 --> M2 --> C2
    end
    T -. 압축 해제 .-> TAR
```

- 문서 폴더 이름은 오케스트레이터 `orc_run.doc_id`(DDL 017)다. 값은 수집 run_id 이고, 한 문서의 단계 폴더는 모두 같은 이름이다.
  LA-RDP 규격 v0.96 은 doc_id 를 추출 run_id 로 정의하지만, 여기서는 오케스트레이터 값을 따른다.
- 팩에 넣을 run 에 `doc_id` 가 없으면 `MissingDocId` 로 봉인이 실패한다.
- 팩 파일 이름의 시각은 bundling run 첫 시도의 `requested_at`(KST)이다. 재시도해도 이름이 같다.
  tar 안 최상위 폴더 이름은 팩 파일 이름에서 확장자를 뺀 것이다. 같은 Job 의 팩을 한곳에 풀어도 겹치지 않는다.
- 관계 분석은 Job 당 run 하나다. `COMPLETED` 인 run 의 폴더를 하위 폴더 없이 `data/relation/` 에 통째로 넣는다.
  그런 run 이 없으면 빈 `data/relation/` 을 두고 `components.relation` 에 `failed`(`FAILED` run 이 있음) 또는 `not_run` 을 적는다.
  관계 결과가 팩 밖 문서를 가리켜도 고치지 않고, `coverage.jsonl` 유무도 검사하지 않는다.

LA-RDP 규격 v0.96 §2 와 다른 점은 다음과 같다.

| 항목 | 규격 v0.96 | 패키저 | 이유 |
|---|---|---|---|
| 최상위 폴더 | `{dataset_name}_v{version}/` | `{job_id}_{yyyymmddhhmmss}/` | `dataset_name`(Job 제목)은 한글·공백·`/` 가 들어갈 수 있고, `version` 은 사람이 읽는 판 번호가 아니라 bundling run_id 다. Job 과 봉인 시각으로 같은 구분을 한다 |
| 실행 안 한 관계 분석 | 폴더 생략, `not_run` 기록 | 빈 `data/relation/` + `not_run`·`failed` 기록 | 팩 구조를 Job 마다 같게 둔다 (2026-10-29 결정) |
- tar 내부 순서는 `data/…`, `lineage.jsonl`, `job.json`, `quality.json`, `manifest.json`, `checksums.txt` 이며, `checksums.txt` 가 마지막에 위치한다.
- 각 run 폴더 안에서는 컴포넌트 manifest(`extractor_manifest.json` · `semantic_manifest.json` · `relation_manifest.json`)가 먼저 오고 나머지는 이름순이다.

| 파일 | 내용 |
|---|---|
| `manifest.json` | `dataset_id`(job_id), `dataset_name`(Job 제목), `version`(bundling run_id), `components`(`raw` 는 `include_raw` 가 아니면 `not_included`, `relation` 은 넣었으면 run·파일 수이고 아니면 `failed`·`not_run`), `dependencies`(빈 배열), `files[]`(path · role · component · run_id · doc_id · bytes · sha256) |
| `checksums.txt` | `sha256sum -c` 형식. 자기 자신을 제외한 tar 내부 파일 전체 |
| `metadata/lineage.jsonl` | Job 의 run 별 레코드 1행. 필드 정의는 봉인 설계서 §2.6. `doc_id` 는 `orc_run.doc_id`(n-file run 은 `null`), `packaged` 는 팩 포함 여부, `stub` 은 테스트용 컴포넌트 처리 여부 |
| `metadata/job.json` | `job_id` · `title` · `parameters` · `created_at` 은 `orc_job` 값 그대로다(`parameters` 는 해석하지 않고 옮긴다). `completed_at` 은 봉인이 데이터를 다 쓴 시각이다. `orc_job` 에 완료 시각 컬럼이 없고, 봉인 시점에는 발행이 남아 Job 이 아직 진행 중이다 |
| `metadata/quality.json` | 무결성 검사 결과. 형식은 §4.1 |

### 4.1 무결성 검사 — `metadata/quality.json`

봉인하며 읽은 파일의 sha256 · 크기를 컴포넌트가 신고한 값과 대조한다. 결과는 기록만 하고 **봉인을 막지 않는다** (2026-11-30 결정).
파일을 한 번 더 읽지 않는다. tar 에 쓰면서 계산하는 해시를 그대로 쓴다.

| 파일 | 기대값 |
|---|---|
| extract · semantic · relation 폴더 | 그 폴더의 컴포넌트 manifest `files[]` (`sha256` · `bytes`) |
| 목록 밖 파일 | 부모 run 의 콜백 `outputs`. `gov.json` 은 `policy_snapshot` run 의 콜백이다 |
| raw 폴더 (`include_raw`) | 커넥터 콜백 `outputs` |
| 컴포넌트 manifest 자신 | 검사 대상이 아니다. 다른 파일의 기준이고 자기 해시는 `null` 이다(규격 §1.5). 팩에는 넣고 결과에는 세지 않는다 |

| 결과 | 뜻 | 팩 |
|---|---|---|
| `verified` | 해시 · 크기 일치 | 넣음 |
| `mismatched` | 해시나 크기가 다르다. 기대값과 실제값을 남긴다 | 실제 파일을 넣는다. `manifest.json` · `checksums.txt` 에는 실제 해시를 쓴다 |
| `missing` | 신고됐는데 폴더에 없다. 컴포넌트 manifest 자체가 없을 때도 이것이다 | 없음 |
| `unlisted` | 어디에도 신고되지 않은 파일 | 넣음 |
| `unchecked` | 대조할 해시가 없다(`no_hash` · `unreadable_manifest`). `unresolved_checks` 에 경로를 남긴다 | 넣음 |

- `quality.json` 의 최상위 필드는 규격 §7.6 의 `package_checks` · `report_refs` · `release_decision` · `unresolved_checks` 다. `release_decision`(패키지 배포 판정)은 규격이 값과 판정 기준을 정하지 않아 `{}` 로 자리만 둔다.
  내부 구조는 규격에 없어 packager 가 정했고 `format: ardp.packager.quality/0.1` 로 표시한다.
- `report_refs` 는 팩 안 `validation_report.json` 의 경로 · 해시 · 크기만 적는다. 내용은 복사하지 않는다 (규격 §7.6).
- 이상 건수 요약은 봉인 콜백 `status_msg.integrity` 에도 싣는다. 이상이 있으면 파일마다 경고 로그를 남긴다.
- 컴포넌트 manifest 로 대조하는 run 은 콜백 `outputs` 를 메모리에 두지 않는다. 수만 건 run 의 색인을 작게 유지하기 위해서다.

## 5. 발행 처리 흐름

```mermaid
sequenceDiagram
    autonumber
    participant O as 오케스트레이터
    participant P as 패키저
    participant D as Postgres
    participant S as S3
    participant F as 목적지 FTP

    O->>P: POST /publishing/execute {input_uri: tar.gz, parameters.job_connection_id}
    P-->>O: 202 accepted
    P->>S: tar.gz 크기 조회
    P->>D: orc_job_connection 복사본 SELECT
    P->>F: 접속 · 로그인 · passive 설정 · cwd(base_path)
    P->>F: DELE {이름}.tar.gz.sha256 (미존재 시 무시)
    P->>F: DELE {이름}.tar.gz (미존재 시 무시)
    P->>S: tar.gz 스트리밍 조회 · sha256 계산
    P->>F: STOR {이름}.tar.gz (바이너리)
    P->>F: SIZE 검증 (불일치 시 삭제 후 실패 처리)
    P->>F: STOR {이름}.tar.gz.sha256
    P->>S: published.json 기록 (비밀번호 제외)
    P->>O: 콜백 COMPLETED {output_uri: …/published.json}
```

- 파일명 변경(RNFR/RNTO)은 사용하지 않는다. pure-ftpd 기본 이미지의 `-G` 옵션이 이를 금지하기 때문이다.
- 수신 측은 `.sha256` 이 존재할 때만 tar.gz 를 완성본으로 판단한다. 따라서 `.sha256` 을 가장 먼저 삭제하고 가장 마지막에 업로드한다.
- 패키저는 내부 재시도를 하지 않는다. 실패는 `FAILED` 콜백으로 보고하며, 재시도 여부는 오케스트레이터가 결정한다.

### 5.1 실패 사유 목록

실패 시 콜백 `status_msg` 는 아래 문구로 시작한다.

| 사유 | 원인 |
|---|---|
| `입력 팩 없음` | `input_uri` 가 tar.gz 형식이 아니거나 S3 에 존재하지 않음 |
| `목적지 접속 정보 없음` | `job_connection_id` 누락, 정수가 아님, 또는 DB 에 존재하지 않음 |
| `지원하지 않는 목적지` | `connection_type` 이 `ftp` 가 아니거나 필수 설정 누락 |
| `목적지 접속 실패` · `목적지 인증 실패` | FTP 서버 접속 불가 또는 로그인 실패(530) |
| `목적지 쓰기 실패` | `base_path` 미존재 또는 쓰기 · 삭제 권한 없음 |
| `전송 크기 확인 실패` · `전송 크기 불일치` | SIZE 응답 오류 또는 전송 크기 불일치 |
| `입력 팩 읽기 실패` | 전송 중 S3 조회 중단. 목적지에 남은 불완전 파일은 삭제 |

## 6. 모듈 구성

경로는 `backend/ardp-packager/src/` 기준이다. 봉인은 `bundling/`, 발행은 `publishing/` 에 있다.
두 업무가 함께 쓰는 것(`archive.py` · `db.py` · `storage.py` · `settings.py`)은 `src/` 바로 밑에 둔다.
발행이 봉인의 내부 모듈을 거치지 않게 하기 위해서다.

```mermaid
flowchart TD
    SVC["service.py<br/>앱 생성 · 라우트 · 백그라운드 작업 연결"]
    CB["callbacks.py<br/>콜백 전송 · 타임아웃 · 재시도"]
    subgraph BUN["bundling/"]
        BWF["workflow.py<br/>seal() · 기록 순서 · 업로드 완료/취소"]
        CONT["contents.py<br/>run 색인 · 문서 선택 · lineage 레코드"]
        META["metadata.py<br/>job.json · manifest.json · checksums.txt"]
        INT["integrity.py<br/>해시 · 크기 대조 · quality.json"]
        TGT["target.py<br/>output_uri 해석 · 팩 이름"]
    end
    subgraph PUBG["publishing/"]
        PWF["workflow.py<br/>publish() · 전송 순서 · published.json"]
        DEST["destination.py<br/>목적지 설정 해석"]
        FTPM["ftp.py<br/>FTP 세션 · 원격 파일 조작"]
    end
    ARC["archive.py<br/>tar.gz 스트림 · 멀티파트 업로드 · digest_of"]
    DBM["db.py<br/>오케스트레이터 테이블 SELECT"]
    STO["storage.py<br/>S3 · 메모리 구현"]

    SVC --> BWF
    SVC --> PWF
    SVC --> CB
    BWF --> CONT
    BWF --> META
    BWF --> INT
    BWF --> TGT
    BWF --> ARC
    BWF --> STO
    BWF --> DBM
    META --> TGT
    PWF --> DEST
    PWF --> FTPM
    PWF --> ARC
    PWF --> DBM
    PWF --> STO
    ARC --> STO
    DBM --> CONT
```

`bundling/target.py` 는 지침서 트리에 없던 파일이다. `workflow.py` 와 `metadata.py` 가 둘 다 `Target` 을
쓰므로, 한쪽에 두면 순환 import 가 생겨 따로 뺐다. `db.py` 는 행 타입(`JobRow` · `RunRow`)을
`bundling/contents.py` 에서 가져온다.

### 6.1 코드 읽기 순서

HTTP 요청 한 건을 받아 결과 콜백을 보내기까지를 아래 순서로 따라간다.

**봉인** — `POST /bundling/execute`

| 순서 | 위치 | 하는 일 |
|---|---|---|
| 1 | `service.py` `create_app` 안 `bundling` | `Target.of(output_uri)` 로 경로를 검사한다. 실패하면 422 `{accepted: false, error}`. 통과하면 백그라운드 작업을 등록하고 202 |
| 2 | `service.py` `_run_bundling` | 같은 run 의 이전 시도에 중단 신호를 보내고 자기 신호를 `_running` 에 등록한다. 끝나면 자기 신호일 때만 지운다 |
| 3 | `service.py` `_seal_and_report` | `seal()` 을 부르고 결과를 콜백 본문으로 바꾼다. `Superseded` 거나 중단 신호가 켜진 뒤 난 오류면 콜백을 보내지 않는다 |
| 4 | `bundling/workflow.py` `seal` | 조회(`_index_runs`) → 선택(`select_documents` · `_runs_to_archive`) → 스트리밍(`_add_run_files`) → 메타(`_add_metadata`) → 업로드 완료. 예외가 나면 `_abort_upload` |
| 5 | `bundling/workflow.py` `callback_status` · `error_code_of` | 성공 `status_msg`(LINEAGE_INFO), 실패 `error_code` |
| 6 | `callbacks.py` `send_callback` | 콜백 전송. 연결 오류 · 5xx 는 최대 3회, 4xx · 잘못된 URL 은 바로 멈춘다 |

**발행** — `POST /publishing/execute`

| 순서 | 위치 | 하는 일 |
|---|---|---|
| 1 | `service.py` `create_app` 안 `publishing` | 백그라운드 작업을 등록하고 202 |
| 2 | `service.py` `_publish_and_report` | `publish()` 를 부르고 결과를 콜백 본문으로 바꾼다. `PublishFailed` 는 그 `code`, 그 밖의 예외는 `publish_failed` |
| 3 | `publishing/workflow.py` `publish` | 입력 확인 → 목적지 해석(`destination.ftp_target`) → `.sha256` 제거 → 팩 전송 → `.sha256` 전송(`ftp.FtpUploader`) → `published.json` 기록 |
| 4 | `publishing/workflow.py` `publish_status` | 성공 `status_msg`(LINEAGE_INFO) |
| 5 | `callbacks.py` `send_callback` | 봉인과 같다 |

실패 콜백 본문은 두 업무 모두 `service.py` `_failed` 가 만든다. `status_msg` 는 `{error_code, error}` JSON 문자열이다.

### 6.2 변경할 때 볼 곳

| 변경 항목 | 수정 위치 |
|---|---|
| 팩 내부 폴더명, 단계와 폴더의 대응 | `bundling/contents.py` 의 `FOLDERS` |
| 파일 경로 형식, tar 내부 순서 | `bundling/workflow.py` 의 `_add_run_files`, `_add_metadata`, `seal` |
| manifest 필드 | `bundling/metadata.py` 의 `build_manifest`, `file_entry` |
| 봉인 실패 `error_code` | `bundling/workflow.py` 의 `_ERROR_CODES` |
| 조회 테이블과 컬럼 | `db.py` 의 `RUNS_SQL`, `REQUIRED_COLUMNS` (`doctor` 에서 검증) |
| FTP 업로드 순서 | `publishing/workflow.py` 의 `publish`, `publishing/ftp.py` 의 `put` |
| 콜백 재시도 횟수 · 타임아웃 | `callbacks.py` 의 `CALLBACK_ATTEMPTS`, `CALLBACK_TIMEOUT` |
| 목적지 유형 추가 (S3 등) | 발행 설계서 §6.1 참조 |

팩 구조 또는 manifest 필드를 변경하면 `contracts/interface.md` 의 봉인 산출물 절도 함께 수정한다. 수신 측은 해당 절을 기준으로 팩을 해석한다.
팩 바이트가 바뀌면 `tests/unit/test_pack.py` 의 `test_pack_contents_and_callback_are_byte_identical_to_the_recorded_seal` 이 깨진다. 의도한 변경이면 기대값을 갱신한다.

## 7. 동시성

| 항목 | 내용 |
|---|---|
| 전송 한도 | 오케스트레이터가 bundling, publishing 을 모듈별로 `ARDP_IN_FLIGHT_LIMIT_PACKAGER` 건까지 동시 전송 |
| 처리 방식 | 요청별로 FastAPI `BackgroundTasks` 스레드 1개에서 처리. 패키저 자체 한도 없음 |
| 측정치 | 4.5GB 팩 1건 봉인 시 약 6분, 메모리 약 138MB (2026-10-14) |
| 장애 복구 | 처리 중 작업은 메모리에만 존재. 컨테이너 재시작 시 콜백이 전송되지 않으며, 오케스트레이터의 타임아웃 스윕이 재전송 |
