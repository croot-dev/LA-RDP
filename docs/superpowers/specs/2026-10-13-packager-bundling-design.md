# ardp-packager 봉인(bundling) 재구성 설계

**작성일** 2026-10-13
**범위** 패키저의 봉인 단계를 새 팩 구조(tar.gz)로 다시 만든다. 대상 run 은 오케스트레이터 DB 를
직접 읽어서 정한다. 기존 봉인 코드의 알려진 문제도 함께 고친다. 목적지 전송(publishing)은
2차 설계로 넘긴다.
**배경** 현재 패키저 분석은 `docs/packager-interface-analysis.md` 에 있다. 팩 구조는
`LA-RDP_AI-Ready_데이터셋_통합규격_v0.9`(저장소 밖) 의 일부만 채택했다. 이 팩을 수신 측은
이 데이터로 애플리케이션을 개발할 예정이고, 어떤 파일을 먼저 읽을지는 아직 정해지지 않았다.

---

## 1. 무엇을 만드는가

Job 하나의 산출물을 tar.gz 파일 하나로 묶는다. 수신 측은 압축을 풀고 `checksums.txt` 로
무결성을 확인한 뒤 원본, 추출 결과, 의미 분석 결과를 문서별로 사용한다.

현재 봉인은 계보 API(OR-IF-014)를 읽어 파일 주소와 해시만 기록한 JSON 여러 장을 만든다.
실제 파일은 팩에 들어가지 않는다. 이번 변경으로 실제 파일이 팩에 들어가고, 팩은
목적지로 보낼 수 있는 파일 하나가 된다.

### 1.1 성공 기준

- Job 하나를 끝까지 실행하면 bundling run 경로에 `{job_id}_{run_id}.tar.gz` 와 메타 파일
  3개가 생긴다.
- tar.gz 를 풀어 `sha256sum -c checksums.txt` 를 실행하면 모든 파일이 통과한다.
- semantic 단계까지 성공한 문서만 팩에 들어가고, 나머지 run 은 `lineage.jsonl` 에만 기록된다.
- 문서가 수만 건이고 팩이 4GB 를 넘어도 파일 내용은 메모리에 올리지 않는다. 메모리는 파일 메타데이터
  (`files[]`, run 색인, `manifest.json`, `checksums.txt`)에 비례하고, 파일 수십만 개에서 수백 MB 수준이다.
- bundling 콜백이 `COMPLETED` 이고, `output_uri` 가 tar.gz 를 가리키며, `status_msg` 가
  LINEAGE_INFO 규격(`contracts/component-surface.md` §4.1)을 따른다.

### 1.2 이번 범위가 아닌 것

| 항목 | 이유 |
|---|---|
| 목적지 전송(publishing) | 2차 설계에서 다룬다. 이번에는 입력 형식 변경에 맞춰 최소한만 고친다 (§7) |
| relation 결과 폴더 | 규격 v0.9 에서 파일별 관계 분석으로 정했지만 오케스트레이터는 Job 단위 run 1개로 실행한다. 규격이 확정될 때까지 넣지 않는다 |
| zip 형식 | tar.gz 만 만든다. 필요하면 Job 파라미터로 형식을 고르게 확장한다 |
| qa(파일 검사 결과), `is_canonical`, `spec_version` | 나중에 추가한다. `is_canonical` 은 `구성명세.json` 의 `files[].authoritative` 를 옮겨 적으면 된다 |
| 규격의 `job.json` · `documents.jsonl` · `sources.jsonl` · `quality.json` · `policy.json` · `usage.json`, `ground_truth/` · `splits/` · `context/` | 이번에 채택하지 않았다 |
| 실패한 이전 시도(attempt) 이력 | 최신 시도만 기록한다 |

## 2. 팩 구조

### 2.1 S3 에 남는 것

```
s3://ardp/job/{job_id}/{component_id}/{run_id}/       ← bundling run 의 output_uri (component_id 는 패키저)
├── {job_id}_{run_id}.tar.gz                           ← 팩 본체. 콜백 output_uri, publishing 입력
├── manifest.json                                      ← tar 안의 것과 같은 내용
├── checksums.txt                                      ← tar 안의 것과 같은 내용
└── metadata/lineage.jsonl                             ← tar 안의 것과 같은 내용
```

풀린 `data/` 복사본은 S3 에 남기지 않는다. 복사본을 남기면 원본 크기만큼 저장 공간이 더 들고,
복사 실패와 반쯤 복사된 폴더를 정리하는 처리가 따로 필요하다. 메타 파일 3개만 tar.gz 와 같은 경로에
두어 압축을 풀지 않고도 팩의 내용을 확인할 수 있게 한다.

### 2.2 tar.gz 안의 구조

```
{job_id}_{run_id}/
├── data/
│   ├── raw/{커넥터 run_id}/                    커넥터가 쓴 파일 전부
│   ├── extract/{extractor run_id}/            extractor 가 쓴 파일 전부 (구성명세.json 포함)
│   └── semantic/{semantic_analysis run_id}/   domain-agent 가 쓴 파일 전부
├── metadata/lineage.jsonl
├── manifest.json
└── checksums.txt                               ← tar 의 마지막 항목
```

- 폴더 이름은 그 단계의 run_id 다. 같은 문서의 raw, extract, semantic 폴더 이름은 서로 다르다.
  문서 하나의 폴더들은 `lineage.jsonl` 의 `depends_on_run_ids` 를 따라가면 이어진다.
  > **2026-10-28 변경**: 폴더 이름은 `orc_run.doc_id`(수집 run_id)로 바뀌었고, 한 문서의 세 폴더가
  > 같은 이름이다. `data/raw` 는 `parameters.include_raw` 가 `true` 일 때만 넣는다 (기본값 넣지 않음).
  > 현재 구조는 `backend/ardp-packager/docs/architecture.md` §4 를 따른다.
  >
  > **2026-10-29 변경**: 팩 이름은 `{job_id}_{KST yyyymmddhhmmss}.tar.gz`, 압축 안 최상위 폴더는 팩 이름에서 확장자를 뺀 `{job_id}_{yyyymmddhhmmss}/` 다.
  > 관계 분석 run 의 폴더를 `data/relation/` 에 통째로 넣는다 (§1.2 · §9 의 relation 항목은 이것으로 닫는다).
- 각 run 폴더에는 그 run 의 S3 폴더(콜백 `output_uri` 가 가리키는 파일의 폴더)에 있는 파일을
  이름 그대로 모두 넣는다. `구성명세.json` 도 이름을 바꾸지 않는다.
- tar 안의 순서는 `data/…` → `metadata/lineage.jsonl` → `manifest.json` → `checksums.txt` 다.
  모든 파일을 한 번만 읽으며 해시를 계산하기 때문에 메타 파일은 뒤에 온다.
  `checksums.txt` 는 `manifest.json` 의 해시를 담으므로 가장 마지막이다.

### 2.3 포함 대상

문서의 루트는 커넥터 run 이다. 엣지를 따라 커넥터 run → extractor run → semantic_analysis run 이
모두 `COMPLETED` 인 문서만 포함한다. 셋 중 하나라도 아니면 그 문서의 raw, extract 도 넣지 않는다.

| component_nm / module_nm | 팩 안 위치 |
|---|---|
| `ardp-connector` / `main` | `data/raw/` |
| `ardp-extractor` / `main` | `data/extract/` |
| `ardp-domain-agent` / `semantic_analysis` | `data/semantic/` |
| 그 밖 (relation_extraction, bundling, publishing) | `metadata/lineage.jsonl` 에만 기록 |

### 2.4 `manifest.json`

| 필드 | 값 |
|---|---|
| `dataset_id` | `job_id` |
| `dataset_name` | `orc_job.title` |
| `version` | bundling `run_id` |
| `job_id` | `job_id` |
| `created_at` | 봉인 시각 (UTC, ISO 8601) |
| `components` | `raw` · `extract` · `semantic` 은 `{"runs": 포함한 run 수, "files": 파일 수}`. `relation` 은 `"not_included"`. `ground_truth` · `splits` 는 `"not_run"` |
| `dependencies` | `[]` |
| `files[]` | 팩 안 파일마다 `path`(팩 루트 기준 상대경로), `role`, `component`, `run_id`, `bytes`, `sha256` |

- `files[]` 에는 `data/…` 와 `metadata/lineage.jsonl` 이 들어간다. `manifest.json` 과
  `checksums.txt` 는 넣지 않는다. 자기 해시를 자기 안에 적을 수 없기 때문이다.
- `role` 은 커넥터 run 의 파일이면 `source` 다. 나머지는 그 run 의 LINEAGE_INFO `outputs[]` 에서
  이름이 같은 항목의 `role` 을 쓰고, 없으면 `null` 이다. `metadata/lineage.jsonl` 은 `lineage` 다.
- `sha256` 은 `sha256:` 접두사를 붙인 값이다. 패키저가 S3 에서 읽으며 직접 계산한다.

### 2.5 `checksums.txt`

리눅스 `sha256sum -c` 가 그대로 읽는 형식이다. 한 줄에 파일 하나이고, 해시(접두사 없이 64자),
공백 2칸, 팩 루트 기준 경로 순서다. `data/…`, `metadata/lineage.jsonl`, `manifest.json` 을 담고
자기 자신은 담지 않는다.

```
9f2c4e1a…  data/raw/a1b2c3d4-…/2146252.pdf
4fddafa3…  data/extract/3d4e5f60-…/blocks.jsonl
…
7e3a90b2…  metadata/lineage.jsonl
c41d77f0…  manifest.json
```

### 2.6 `metadata/lineage.jsonl`

Job 의 모든 run 을 한 줄씩 기록한다. 팩에 포함되지 않은 run(실패 run, relation run 등)도 기록하므로
수신 측은 어떤 문서가 왜 빠졌는지 알 수 있다. 봉인 중인 bundling run 자신은 기록하지 않는다.

| 필드 | 값 |
|---|---|
| `run_id` | run_id |
| `job_id` | job_id |
| `doc_id` | `orc_run.doc_id`. 팩 안 문서 폴더 이름과 같다. n-file run(관계 분석·봉인·발행)은 `null` (2026-10-29 추가) |
| `component` · `module` | `component_nm` · `module_nm` |
| `status` | `orc_run.status` 그대로 (`COMPLETED`, `FAILED` 등) |
| `attempt` | `attempt_seq` |
| `version` | `component_version` |
| `input_refs` | LINEAGE_INFO `inputs[]`. 없으면 `[{"uri": input_uri}]` |
| `output_refs` | LINEAGE_INFO `outputs[]`. 없으면 `[{"uri": output_uri}]` (output_uri 가 없으면 빈 배열) |
| `method_refs` | LINEAGE_INFO `steps[]`. 없으면 빈 배열 |
| `depends_on_run_ids` | 최신 시도에 연결된 부모 run_id 목록 |
| `started_at` · `ended_at` | `requested_at` · `completed_at` |
| `error` | 실패 run 이면 `status_msg` 원문. 아니면 `null` |
| `packaged` | 이 run 의 파일이 팩에 들어갔으면 `true` |
| `stub` | LINEAGE_INFO `stub` 이 참이면 `true` |

LINEAGE_INFO 는 `status_msg` 가 JSON 객체일 때만 푼다. 오케스트레이터 `api.py` 의 `_lineage_info`
와 같은 규칙이다.

## 3. 대상 run 조회 — 오케스트레이터 DB 직접 읽기

### 3.1 결정

패키저는 오케스트레이터 DB 의 테이블을 직접 읽는다. 계보 API 를 쓰지 않는다.

계보 API 는 화면용이라 문서 5000건, 엣지 10000건의 상한이 있다. Job 하나에 문서가 수만 건일 수
있어서 그대로 쓸 수 없다. 봉인 전용 API 를 새로 만드는 방안도 검토했다. 그러나 수만 건을 처리하려면
NDJSON 스트리밍, 끝 표시 줄, 줄 단위 타임아웃이 필요했고, 결과적으로 DB 커서를 HTTP 로 감싼 것과
같아졌다. 문서별 사슬 계산은 어느 방안이든 패키저가 하므로, DB 를 직접 읽는 쪽이 코드가 적다.
2차(publishing)에서 패키저가 `orc_job_connection` 을 읽어야 하므로 DB 접속도 어차피 생긴다.

뷰(view)를 계약으로 두는 방안도 검토했으나 채택하지 않았다. 테이블을 직접 읽는다.

### 3.2 대가와 대응

오케스트레이터가 아래 테이블이나 컬럼의 이름을 바꾸면 패키저가 깨진다. 이전에 `orc_` 접두사로 테이블 이름을
바꿀 때 배포 순서 사고가 났던 것과 같은 종류의 위험이다. 다음 세 가지로 대응한다.

- 패키저 통합 테스트가 오케스트레이터의 실제 DDL 파일을 적용해 SQL 을 검증한다 (§6.3).
- 패키저 `doctor` 가 테이블과 컬럼이 있는지 항목별로 확인한다 (§5).
- 오케스트레이터 `docs/schema.md` 에 패키저가 읽는 컬럼 목록을 적는다.

`contracts/component-surface.md` §6 에는 패키저 예외를 적는다. 패키저는 아래 테이블만 읽기 전용으로
읽는다.

### 3.3 읽는 테이블과 컬럼

| 테이블 | 컬럼 |
|---|---|
| `ardp.orc_job` | `job_id`, `title` |
| `ardp.orc_run` | `run_id`, `attempt_seq`, `job_id`, `module_id`, `status`, `input_uri`, `output_uri`, `component_version`, `status_msg`, `requested_at`, `completed_at` |
| `ardp.orc_component_module` | `module_id`, `component_id`, `module_nm` |
| `ardp.orc_component` | `component_id`, `component_nm` |
| `ardp.orc_run_edge` | `parent_run_id`, `child_run_id`, `child_attempt_seq` |
| `ardp.orc_job_connection` | 2차(publishing)에서 읽는다 |

### 3.4 질의

```sql
WITH latest AS (
    SELECT DISTINCT ON (run_id) *
      FROM ardp.orc_run
     WHERE job_id = %(job_id)s
     ORDER BY run_id, attempt_seq DESC
)
SELECT l.run_id, c.component_nm, m.module_nm, l.status, l.attempt_seq,
       l.input_uri, l.output_uri, l.component_version, l.status_msg,
       l.requested_at, l.completed_at,
       coalesce(array_agg(e.parent_run_id) FILTER (WHERE e.parent_run_id IS NOT NULL),
                '{}') AS parent_run_ids
  FROM latest l
  JOIN ardp.orc_component_module m ON m.module_id = l.module_id
  JOIN ardp.orc_component c        ON c.component_id = m.component_id
  LEFT JOIN ardp.orc_run_edge e    ON e.child_run_id = l.run_id
                                  AND e.child_attempt_seq = l.attempt_seq
 GROUP BY l.run_id, c.component_nm, m.module_nm, l.status, l.attempt_seq, l.input_uri,
          l.output_uri, l.component_version, l.status_msg, l.requested_at, l.completed_at
```

- run 마다 최신 시도 하나만 가져온다.
- 엣지는 시도별로 기록되어 있으므로 자식의 최신 시도에 연결된 엣지만 붙인다. 이 조건이 없으면
  실패한 이전 시도의 부모가 섞인다.
- 서버 측 커서(이름 있는 커서)로 한 줄씩 읽는다. 수만 건이어도 메모리가 일정하다.
- 드라이버는 `psycopg`(3) 이다. 오케스트레이터와 같은 드라이버이고 봉인 코드는 동기 방식이다.
- 접속 정보는 루트 `.env` 의 `ARDP_PG_DSN` 이다. 커넥터와 같은 키이고 `.env.example` 에 이미 있다.

## 4. 봉인 흐름

```
POST /bundling/execute ──▶ 202
        │ (응답 뒤 백그라운드)
        ▼
① 조회     orc_job.title 과 run 전체를 커서로 읽는다
        │   ├ run 색인(run_id · 분류 · 상태 · output_uri · 부모)을 메모리에 둔다
        │   └ lineage.jsonl 한 줄을 임시 파일에 바로 쓴다
        ▼
② 선택     커넥터 → extractor → semantic 이 모두 COMPLETED 인 문서를 고른다
        ▼
③ 압축     포함된 run 마다 S3 폴더 목록을 조회하고, 파일마다
        │   tar 머리글(이름 · 크기) → S3 스트림 읽기 ─┬─ sha256 계산
        │                                            └─ tar.gz 스트림 → 멀티파트 업로드
        ▼
④ 메타     lineage.jsonl → manifest.json → checksums.txt 를 tar 끝에 추가하고 업로드를 완료한다.
        │   같은 세 파일을 tar.gz 와 같은 경로에 따로 저장한다
        ▼
⑤ 콜백     COMPLETED, output_uri = {job_id}_{run_id}.tar.gz
```

### 4.1 스트리밍 압축

- 파이썬 표준 `tarfile` 의 스트림 모드(`w|gz`)로 쓴다. 출력은 S3 멀티파트 업로드에 조각(64MB)
  단위로 올리는 쓰기 객체다.
- 파일 크기는 S3 목록 조회 결과에서 가져와 tar 머리글에 먼저 쓴다. 내용은 S3 응답 스트림을 조각으로
  읽어 tar 에 넣으면서 같은 바이트로 sha256 을 계산한다.
- 압축된 바이트의 sha256 도 업로드하면서 계산해 콜백에 포함한다.
- 패키저가 동시에 메모리에 두는 데이터는 조각 크기 정도이고 디스크는 쓰지 않는다. 예외는
  `lineage.jsonl` 임시 파일이다. 수만 건이면 수백 MB 가 될 수 있어 메모리 대신 임시 파일에 쓴다.
  `packaged` 값은 대상 선택이 끝나야 정해지므로, 조회하면서 쓴 임시 파일을 한 번 더 읽어
  `packaged` 를 채운 최종 파일을 만든다.
- 압축률이 낮은 원본(PDF, 이미지)이 대부분이라 압축 시간보다 S3 읽기 시간이 더 크다. gzip 은 단일
  스레드라 큰 팩은 봉인에 수 분 이상 걸린다. 콜백 방식이라 오케스트레이터 실행 슬롯은 묶이지 않는다.

SeaweedFS 3.68(개발서버와 같은 버전)에서 멀티파트 업로드, 업로드 취소, 스트리밍 tar.gz 업로드가
동작하는 것을 로컬 컨테이너로 확인했다(2026-10-13). 4GB 를 넘는 팩은 아직 확인하지 않았다 (§6.4).

### 4.2 콜백

성공하면 아래 본문을 보낸다. `status_msg` 는 LINEAGE_INFO 규격의 JSON 문자열이다.

```json
{
  "status": "COMPLETED",
  "output_uri": "s3://ardp/job/81/7/7c1e…/81_7c1e….tar.gz",
  "component_version": "0.2.0",
  "status_msg": {
    "outputs": [
      {"uri": "…/81_7c1e….tar.gz", "name": "81_7c1e….tar.gz", "bytes": 5123456789, "sha256": "sha256:…", "role": "primary"},
      {"uri": "…/manifest.json", "name": "manifest.json", "bytes": 81234, "sha256": "sha256:…", "role": "artifact"},
      {"uri": "…/checksums.txt", "name": "checksums.txt", "bytes": 61234, "sha256": "sha256:…", "role": "artifact"},
      {"uri": "…/metadata/lineage.jsonl", "name": "metadata/lineage.jsonl", "bytes": 912345, "sha256": "sha256:…", "role": "artifact"}
    ],
    "inputs": [{"uri": "s3://ardp/job/81/", "documents": 4820, "runs": 14460}],
    "steps": [
      {"name": "query", "tool": "ardp-packager/0.2.0", "started_at": "…", "ended_at": "…"},
      {"name": "archive", "tool": "ardp-packager/0.2.0", "started_at": "…", "ended_at": "…"},
      {"name": "seal", "tool": "ardp-packager/0.2.0", "started_at": "…", "ended_at": "…"}
    ]
  }
}
```

(`status_msg` 는 실제로는 위 객체를 직렬화한 문자열이다.)

- `inputs` 는 run 경로 목록 대신 요약만 포함한다. 수만 건의 목록을 포함하면 `orc_run.status_msg` 에
  수 MB 가 저장되기 때문이다. 상세는 팩의 `lineage.jsonl` 에 있다.
- 콜백 전송이 연결 오류이거나 5xx 를 받으면 간격을 늘려 가며 최대 3회 재시도한다. 4xx 를 받으면
  재시도하지 않는다 (`component-surface.md` §4).

### 4.3 실패 처리

| 상황 | 처리 |
|---|---|
| `output_uri` 모양이 run 프리픽스가 아니다 | 422 로 거절한다 (지금과 같다) |
| 포함할 문서가 0건이다 | `FAILED`, 사유 `봉인 대상 문서 없음`. 빈 팩을 만들지 않는다 |
| 포함된 run 의 `output_uri` 가 없다 | `FAILED`. 성공한 run 에 산출물 위치가 없는 것은 데이터 오류다 |
| 목록 조회 뒤 파일이 사라졌거나 읽은 크기가 목록의 크기와 다르다 | 업로드를 취소하고 `FAILED` |
| DB 또는 S3 오류 | 업로드를 취소하고 `FAILED`. 사유에 예외 종류와 메시지를 적는다. 취소 자체가 실패하면 로그만 남기고 원래 사유를 보낸다 |
| tar.gz 완료 뒤 메타 파일 저장이 실패한다 | 완료된 tar.gz 를 지우고 `FAILED`. 메타 파일 없는 tar 가 정상 팩처럼 남지 않게 한다 |
| 재시작 전 봉인이 같은 키에 업로드를 남겼다 | 새 업로드를 시작하기 전에 그 키로 열려 있는 멀티파트 업로드를 모두 취소한다 |
| 같은 요청이 다시 온다 (스윕 재제출, 재시도) | 같은 이름으로 처음부터 다시 만든다. 멀티파트 업로드가 완료되기 전에는 기존 tar.gz 가 그대로 보이므로 반쯤 쓴 파일은 노출되지 않는다 |
| 이전 봉인이 아직 진행 중인데 같은 run 이 다시 온다 | 이전 봉인을 중단하고(업로드 취소, 콜백 없음) 새 시도만 결과를 쓴다. 두 봉인이 같은 키를 덮어쓰면 tar 와 메타 파일이 어긋나기 때문이다. 같은 프로세스 안에서만 보장하며, 패키저를 여러 대 띄우면 보장되지 않는다 |

## 5. 코드 구성

`backend/ardp-packager/src/` 기준이다.

| 파일 | 변경 | 역할 |
|---|---|---|
| `service.py` | 수정 | 라우트(`/health`, `/bundling/execute`, `/publishing/execute`), 백그라운드 실행, 콜백 전송과 재시도 |
| `settings.py` | 수정 | `pg_dsn` 추가. `orchestrator_callback_url` 제거. `s3_bucket` 은 `doctor` 의 멀티파트 시험에 쓴다 |
| `db.py` | 신규 | DB 접속, §3.4 질의 상수, 서버 측 커서로 행을 하나씩 반환. 읽기만 한다 |
| `contents.py` | 신규 | run 분류, 문서 사슬, 포함 판정, `lineage.jsonl` 한 줄 생성. DB 와 S3 를 모르는 순수 로직 |
| `archive.py` | 신규 | 멀티파트 업로드 쓰기 객체, tar.gz 스트리밍, sha256 계산, 실패 시 업로드 취소 |
| `pack.py` | 신규 | 봉인 순서 구성(§4), `manifest.json` · `checksums.txt` 생성, 메타 파일 저장, 콜백 본문 생성 |
| `storage.py` | 수정 | 스트림 읽기와 멀티파트 업로드 메서드 추가 |
| `__main__.py` | 수정 | `doctor` · `demo` 재작성 |
| `console.py` | 유지 | |
| `assemble.py` · `bundle.py` · `codec.py` · `contract.py` | 삭제 | 기존 팩 형식이다. 새 형식은 `pack.py` 가 dict 로 직접 만든다 |

- `pyproject.toml` 에 `psycopg[binary]` 를 추가한다.
- `VERSION` 을 `0.2.0` 으로 올린다. 팩 형식이 바뀌었기 때문이다.
- `.env.example` 의 패키저 절에서 `ARDP_ORCHESTRATOR_CALLBACK_URL` 을 읽는다는 설명을 고친다.
  키 자체는 다른 컴포넌트가 쓰므로 지우지 않는다.

### 5.1 doctor

의존하는 것에 하나씩 접속해 항목별로 표시한다.

```
[ardp-packager] doctor
  env  …/backend/ardp-packager/.venv  [자기 환경]
  ok DB 접속                ARDP_PG_DSN → host:port/db
  ok 오케스트레이터 테이블        orc_job · orc_run · orc_run_edge · orc_component_module · orc_component
  ok 필요한 컬럼             §3.3 의 컬럼 전부
  ok S3 접속                ARDP_S3_ENDPOINT
  ok S3 멀티파트             시험 업로드를 시작하고 취소한다
```

컬럼 검사는 `information_schema.columns` 로 §3.3 목록과 대조하고, 없는 컬럼을 이름으로 표시한다.

### 5.2 demo

DB 와 S3 없이 메모리 안의 샘플 run 몇 개와 메모리 저장소로 팩을 만든다. tar 안 파일 목록과
`manifest.json` 요약을 출력해 어떤 파일이 어떤 이름으로 들어가는지 보여준다.

## 6. 테스트

### 6.1 단위 (CI 에서 실행, `make test-packager`)

| 대상 | 확인할 것 |
|---|---|
| `contents` | 분류, 문서 사슬, 포함 판정(셋 다 성공 · extractor 실패 · semantic 실패 · relation 만 실패 · 부모 없는 run), `lineage.jsonl` 한 줄의 필드 |
| `pack` | `manifest.json` 필드, `files[]` 의 `role`, `checksums.txt` 형식과 자기 자신 제외, 콜백 본문 |
| `archive` | 메모리 저장소로 만든 tar.gz 를 풀어 순서(맨 끝이 `checksums.txt`)와 sha256 일치 확인, 크기 불일치와 S3 오류에서 업로드 취소 호출 |
| `service` | `/health`, 잘못된 `output_uri` 422, 콜백 5xx 재시도와 4xx 중단 |

### 6.2 S3 통합 (로컬, 없으면 skip)

WSL 도커의 SeaweedFS 3.68 에서 실제 멀티파트 업로드와 취소를 확인한다.

### 6.3 DB 통합 (로컬, 없으면 skip)

- WSL 도커의 테스트용 Postgres 를 쓴다. 오케스트레이터 테스트 DB 와 같은 방식이다.
- 테스트가 `backend/ardp-app-orchestrator/schema/ddl/*.sql` 을 번호 순서대로 적용해 실제 테이블을 만든다.
  제품 코드는 이 파일을 읽지 않는다.
- 샘플 행으로 확인할 것은 세 가지다. 최신 시도만 가져오는가, 최신 시도의 엣지만 붙는가,
  부모가 없는 run 의 `parent_run_ids` 가 빈 배열인가.
- CI 에는 DB 가 없어 건너뛴다. 오케스트레이터가 컬럼을 바꾼 것은 이 테스트를 로컬에서 실행할 때와
  배포 뒤 `doctor` 에서 드러난다.

### 6.4 개발서버 확인

- Job 하나를 끝까지 실행해 tar.gz 를 받고, 풀어서 `sha256sum -c checksums.txt` 가 통과하는지 확인한다.
- 4GB 를 넘는 팩을 한 번 만들어 업로드 완료와 압축 해제를 확인한다.

## 7. publishing 임시 조정

publishing 은 지금 입력을 manifest JSON 으로 읽는다. 입력이 tar.gz 로 바뀌면 그대로 두면 실패한다.
2차 설계 전까지는 입력 tar.gz 의 주소를 포인터 파일(`published.json`)에 적고 `COMPLETED` 로
콜백하는 것만 한다. `delivered: false` 는 그대로 둔다. 목적지 접속 정보 조회(`orc_job_connection`)와
실제 전송은 2차에서 다룬다.

이 임시 조정은 [발행 설계서](2026-10-13-packager-publishing-design.md)로 대체되었다.

## 8. 문서 변경

| 파일 | 변경 |
|---|---|
| `contracts/component-surface.md` §6 | 패키저가 §3.3 의 테이블을 읽기 전용으로 읽는다는 예외 추가 |
| `contracts/interface.md` | 패키저 봉인 산출물(tar.gz, 메타 파일 3개)과 콜백 `output_uri` 설명 추가 |
| `backend/ardp-app-orchestrator/docs/schema.md` | 패키저가 읽는 컬럼 목록 추가 |
| `backend/ardp-packager/.env.test` (신규) | 로컬 통합 테스트 주소와 실행 방법(주석) |

## 9. 남은 결정

| 항목 | 언제 |
|---|---|
| 목적지 전송, 재발행 시 덮어쓰기 계약 | 2차 설계 |
| domain-agent 산출물 파일 이름 규격 (`items.jsonl` 등) | domain-agent 와 합의 후 `role` · `is_canonical` 을 채운다 |
| relation 결과 포함 방식 | 규격 v0.9 의 관계 분석 단위 확정 후 |
| qa · `is_canonical` · `spec_version` | 필요할 때 추가 |
