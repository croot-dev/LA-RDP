# ardp-packager 발행(publishing) 설계

**작성일** 2026-10-13
**범위** 봉인(bundling)이 만든 tar.gz 를 Job 의 목적지 FTP 로 전송한다. 목적지 접속 정보는
오케스트레이터 DB 의 접속 정보 복사본에서 읽는다.
**배경** 봉인 재구성은 [2026-10-13-packager-bundling-design.md](2026-10-13-packager-bundling-design.md)
에 있다. 이 설계는 그 위에서 같은 브랜치로 진행한다. 지금 publishing 은 팩 위치만
`published.json` 에 기록하는 임시 구현이다 (봉인 설계서 §7).

---

## 1. 무엇을 만드는가

publishing run 이 오면 입력 tar.gz 를 S3 에서 읽어 목적지 FTP 의 `base_path` 밑에 올리고,
확인용 `.sha256` 파일을 함께 올린다.

```
/incoming/data/81_7c1e….tar.gz
/incoming/data/81_7c1e….tar.gz.sha256
```

### 1.1 성공 기준

- publishing 이 끝나면 목적지 `base_path` 밑에 위 두 파일이 있고, tar.gz 크기가 S3 원본과 같다.
- 수신 측이 `sha256sum -c 81_7c1e….tar.gz.sha256` 을 실행하면 통과한다.
- 같은 팩을 다시 발행(재시도, OR-IF-009 재발행)하면 같은 이름으로 덮어쓴다.
- 수신 측은 `.sha256` 이 있을 때만 tar.gz 를 완성으로 본다. 전송하는 동안과 실패한 뒤에는 `.sha256` 이
  없다. 실패하면 올리던 tar.gz 도 지운다.
- 실패하면 원인(입력 · 접속 정보 · 접속 · 인증 · 쓰기 · 크기)이 콜백 사유에 드러나고, 비밀번호는
  어디에도 남지 않는다.

### 1.2 이번 범위가 아닌 것

| 항목 | 이유 |
|---|---|
| FTP 이외의 목적지(S3, SFTP 등) | 목적지로 등록할 수 있는 유형이 지금 FTP 뿐이다. 커넥터의 다른 드라이버(PostgreSQL, Jira)는 `destination` 을 지원하지 않는다 |
| FTPS(TLS) | 커넥터 FTP 설정에 TLS 항목이 없다 |
| `manifest.json` 등 메타 파일 전송 | 목적지에는 tar.gz 와 `.sha256` 만 보낸다. 메타 파일은 tar 안에 있다 |
| 패키저 안의 재시도 | 실패 콜백을 받으면 오케스트레이터가 새 시도를 연다. 횟수는 `ARDP_MAX_ATTEMPT_COUNT` 이다(코드 기본값 3, `.env.example` 값 1). 1이면 한 번 실패로 끝난다 |

## 2. 목적지에 놓는 것

| 파일 | 내용 |
|---|---|
| `{job_id}_{run_id}.tar.gz` | 봉인이 만든 tar.gz 그대로. 이름도 같다 |
| `{job_id}_{run_id}.tar.gz.sha256` | `sha256sum -c` 형식 한 줄: `{64자 해시}  {job_id}_{run_id}.tar.gz` |

- `base_path` 바로 밑에 놓는다. 팩별 폴더를 만들지 않는다.
- tar.gz 를 먼저, `.sha256` 을 나중에 올린다. 수신 측은 `.sha256` 이 보이면 tar.gz 가 완성된
  것으로 판단할 수 있다.
- 해시는 전송하면서 같은 스트림으로 계산한다. S3 를 한 번 더 읽지 않는다.

### 2.1 덮어쓰기

순서는 아래와 같다. 이름 바꾸기(`RNFR` / `RNTO`)는 쓰지 않는다.

1. 기존 `{name}.sha256` 을 지운다 (`DELE`, 없어서 나는 550 은 무시한다).
2. 기존 `{name}` 을 지운다 (같은 규칙).
3. 정식 이름 `{name}` 으로 올린다 (`STOR`, 바이너리 모드).
4. `SIZE` 로 올린 크기를 확인한다. 다르면 올린 파일을 지우고 실패한다.
5. `{name}.sha256` 을 같은 방식으로 올린다.

- 처음에는 임시 이름으로 올린 뒤 바꾸는 방식이었다. 2026-10-14 실제 pure-ftpd(`stilliard/pure-ftpd:hardened`)
  로 확인하니 기본 기동 옵션 `-G` 가 이름 바꾸기를 금지했다. 개발 인프라 FTP 도 같은 이미지라 정식
  이름으로 바로 올리는 방식으로 바꿨다.
- 그래서 전송하는 동안 수신 측에 반쯤 쓴 tar.gz 가 보일 수 있다. `.sha256` 을 먼저 지우고 마지막에
  올리므로 수신 측은 `.sha256` 이 없으면 완성되지 않은 것으로 판단한다.
- 같은 run 의 재시도가 겹쳐 실행되면 두 전송이 같은 파일에 쓴다. 이 경우는 크기 확인에서 실패하거나
  마지막에 끝난 전송의 내용이 남는다. 두 전송은 같은 tar.gz 를 보내므로 끝까지 성공한 쪽의 결과는 같다.
- 이 덮어쓰기 규칙을 `contracts/interface.md` OR-IF-009 절의 미정 항목(패키저 쪽 명세)에 적는다.

### 2.2 전송 방식

- 표준 `ftplib` 를 쓴다. 커넥터의 FTP 드라이버는 import 할 수 없다(컴포넌트 간 import 금지).
- 반드시 바이너리 모드(`TYPE I`)로 보낸다. 이전에 ASCII 모드 전송으로 LF 가 CRLF 로 바뀌는 손상이
  있었다.
- passive 모드는 목적지 설정의 `is_passive` 를 따른다.
- 제어 연결에 TCP keepalive 를 건다. 큰 파일을 보내는 동안 제어 연결에 트래픽이 없어 NAT · 방화벽의
  유휴 시간 제한으로 끊기는 것을 막는다.
- S3 응답 스트림을 그대로 `STOR` 에 넘긴다. 디스크에 내려받지 않는다.

## 3. 목적지 접속 정보

### 3.1 조회

```sql
SELECT connection_type, config, secret
  FROM ardp.orc_job_connection
 WHERE job_connection_id = %(job_connection_id)s
```

- `job_connection_id` 는 publishing 요청의 `parameters.job_connection_id` 다. 오케스트레이터가
  목적지 복사본을 가리키도록 이미 채워 보낸다(`stages/external.py` `_parameters`).
- 커넥터가 수집할 때 같은 테이블을 같은 방식으로 읽는다(`repositories/collect_runs.py`). 등록 시점에
  고정한 복사본이라 등록 뒤 커넥션을 고치거나 지워도 그 Job 은 등록할 때의 정보로 보낸다.
- 읽기만 한다. `db.py` 의 `REQUIRED_COLUMNS` 에 `orc_job_connection(job_connection_id,
  connection_type, config, secret)` 를 추가해 `doctor` 가 함께 확인한다.

### 3.2 FTP 설정

`config` 는 커넥터 `FtpConfig` 와 같은 모양으로 읽는다.

| 필드 | 기본값 | 쓰는 곳 |
|---|---|---|
| `host` | 필수 | 접속 |
| `port` | 21 | 접속 |
| `base_path` | 필수 | 파일을 놓는 폴더 |
| `username` | 필수 | 로그인 |
| `is_passive` | `true` | 데이터 연결 방식 |
| `secret` 컬럼 | 없을 수 있음 | 비밀번호 |

`connection_type` 이 `ftp` 가 아니거나 필수 필드가 없으면 실패한다. 비밀번호는 로그, 콜백,
`published.json` 어디에도 쓰지 않는다.

## 4. 발행 흐름

```
POST /publishing/execute ──▶ 202
        │ (응답 뒤 백그라운드)
        ▼
① 입력 확인  input_uri 가 s3://…/{job_id}_{run_id}.tar.gz 이고 S3 에 있는가 (크기 확인)
② 접속 정보  orc_job_connection 복사본 조회 → FTP 설정 해석
③ 전송      FTP 접속 · 로그인 · base_path 이동
            ├ 기존 .sha256 · tar.gz 삭제
            ├ tar.gz: 정식 이름으로 업로드(sha256 계산) → 크기 확인
            └ .sha256: 같은 방식
④ 기록      output_uri 밑 published.json
⑤ 콜백      COMPLETED, output_uri = published.json
```

### 4.1 `published.json`

```json
{
  "pack_uri": "s3://ardp/job/81/7/7c1e…/81_7c1e….tar.gz",
  "destination": "ftp://ftp.example:21/incoming/data/81_7c1e….tar.gz",
  "job_connection_id": 12,
  "bytes": 5123456789,
  "sha256": "sha256:…",
  "delivered_at": "2026-10-13T01:00:00+00:00"
}
```

`delivered: false` 와 `note` 는 없어진다. 실제로 보냈기 때문이다.

### 4.2 콜백

성공하면 `output_uri` 는 `published.json` 이고 `status_msg` 는 LINEAGE_INFO 규격이다.

- `outputs`: `published.json` (`role: primary`)
- `inputs`: tar.gz 의 `uri` · `bytes` · `sha256`
- `steps`: `connect` → `upload`, 각각 시작 · 끝 시각. `upload` 는 기존 파일 삭제, 업로드,
  크기 확인을 파일 2개에 대해 모두 포함한다

콜백 전송 규칙은 봉인과 같다. 연결 오류와 5xx 는 최대 3회 재시도하고 4xx 는 바로 멈춘다.

## 5. 실패 처리

모두 `FAILED` 콜백으로 보고하고 재시도는 오케스트레이터에 맡긴다. 사유에는 FTP 응답 코드와 원문을
넣되 비밀번호는 넣지 않는다.

| 상황 | 사유 | 목적지에 남는 것 |
|---|---|---|
| `input_uri` 가 tar.gz 모양이 아니거나 S3 에 없다 | `입력 팩 없음: …` | 없음 |
| `job_connection_id` 가 없거나 행이 없다 | `목적지 접속 정보 없음: …` | 없음 |
| 목적지 유형이 FTP 가 아니거나 필수 설정이 없다 | `지원하지 않는 목적지: …` | 없음 |
| 접속 실패, 타임아웃, 421 | `목적지 접속 실패: …` | 없음 |
| 530 | `목적지 인증 실패` | 없음 |
| 550 · 552 · 452 등 쓰기 응답 오류 | `목적지 쓰기 실패: {응답 원문}` | 올리던 파일을 지우려고 시도한다 |
| 올린 크기가 기대와 다르다 | `전송 크기 불일치: …` | 올린 파일을 지운다 |
| S3 읽기 오류 | `입력 팩 읽기 실패: …` | 올리던 파일을 지운다 |

- 올리던 파일을 지우는 데 실패하면 로그만 남기고 원래 사유를 보고한다. 다음 시도가 시작할 때 같은
  이름의 파일을 먼저 지우므로 남지 않는다. 어느 경우든 `.sha256` 은 없다.
- tar.gz 는 성공했는데 `.sha256` 이 실패하면 실패로 보고한다. tar.gz 는 남는다. 수신 측은 `.sha256`
  이 없으면 완성되지 않은 것으로 본다(§2).

## 6. 코드 구성

`backend/ardp-packager/src/` 기준이다.

| 파일 | 변경 | 역할 |
|---|---|---|
| `destination.py` | 신규 | `FtpTarget` 설정 해석. FTP 가 아니거나 필드가 없으면 `UnsupportedDestination` |
| `ftp.py` | 신규 | `ftplib` 로 기존 파일 삭제, 정식 이름 업로드, 크기 확인. 응답 코드로 실패를 분류한다 |
| `publish.py` | 신규 | 발행 순서(§4), `.sha256` 내용, `published.json`, 콜백 `status_msg` |
| `db.py` | 수정 | `JOB_CONNECTION_SQL`, `job_connection()` 추가, `REQUIRED_COLUMNS` 에 `orc_job_connection` 추가 |
| `service.py` | 수정 | `_publish` 를 `publish.py` 호출로 교체 |
| `storage.py` | 수정 | 크기 확인용 `size(uri)` 추가 |

### 6.1 목적지 유형 추가

지금은 FTP 하나만 지원하고, 유형별 등록 구조는 두지 않았다. 실제로 쓰는 유형이 하나뿐이기 때문이다.
`publish()` 는 업로더의 `remove(name)` · `put(name, stream, size)` 와 `DeliveryError` 만 사용하므로
발행 순서(§4), sha256 계산, `published.json` 기록은 유형이 늘어도 바뀌지 않는다.

S3 같은 유형을 추가할 때 고칠 곳은 아래와 같다.

| 위치 | 변경 |
|---|---|
| `destination.py` | 새 유형의 Target 과 설정 해석 함수 추가. `display` 에 비밀값을 넣지 않는다 |
| 새 업로더 파일 (예: `s3_upload.py`) | `with` 진입 시 접속, `remove(name)`(없으면 무시), `put(name, stream, size)`(크기 확인 포함). 실패는 `DeliveryError`, 입력 스트림 실패는 `SourceReadError` 로 구분한다 |
| `publish.py` | `connection_type` 으로 해석 함수와 업로더를 고른다. `_step` 의 `"tool": "ftplib"` 를 업로더가 알려 주는 값으로 바꾼다 |
| `service.py` | `_connect` 를 유형별 업로더 선택으로 바꾼다 |
| 테스트 | `tests/unit/test_destination.py` 에 설정 해석, `tests/integration/` 에 실제 서버 업로드 |

`orc_job_connection` 의 행은 Job 을 등록할 때 커넥터 커넥션에서 복사된다. 따라서 패키저보다 먼저
커넥터와 화면에서 그 유형의 커넥션을 목적지로 등록할 수 있어야 한다.

## 7. 테스트

| 층 | 위치 | 확인할 것 | 실행 |
|---|---|---|---|
| 단위 | `tests/unit/` | 설정 해석(FTP 아님, 필드 누락), `.sha256` 형식, 실패 사유 분류, `published.json` 과 콜백에 비밀번호 없음, 입력 모양 검사 | CI · 로컬 |
| FTP | `tests/integration/` | 테스트 안에서 띄우는 `pyftpdlib` 서버로 새로 올리기, 같은 이름 덮어쓰기, 크기 불일치 시 파일 정리, 이름 바꾸기 권한이 없는 계정, 인증 실패, 쓰기 권한 없음, 한글 · 공백 이름 | 로컬. `pyftpdlib` 가 없으면 skip |
| DB | `tests/integration/` | `orc_job_connection` 조회가 실제 오케스트레이터 DDL 위에서 동작 | 로컬. DB 가 없으면 skip |
| 개발서버 | | Job 하나를 끝까지 실행해 목적지에 두 파일이 생기고 `sha256sum -c` 가 통과 | 배포 후 |

- 커넥터와 같은 방식이다. 커넥터도 `pyftpdlib` FTP 테스트를 `tests/integration/` 에 두고 CI 에서는
  실행하지 않는다.
- `pyftpdlib` 는 Windows 에서 ASCII 모드 줄바꿈을 변환하지 않는다. 바이너리 모드 검사는 리눅스에서만
  차이를 잡는다.
- 로컬 실행: `uv run --package ardp-packager --with pytest --with pyftpdlib pytest backend/ardp-packager/tests/integration`.
  `backend/ardp-packager/.env.test` 주석에 적는다.

## 8. 문서 변경

| 파일 | 변경 |
|---|---|
| `contracts/interface.md` | OR-IF-009 절의 미정 항목에 패키저 발행 규칙(§2, §2.1) 기록. CN-IF-002 절의 「`publishing` 은 미구현이다」 삭제 |
| `contracts/component-surface.md` §6 | 패키저가 읽는 테이블에 `orc_job_connection` 추가 |
| `backend/ardp-app-orchestrator/docs/schema.md` | 패키저가 읽는 컬럼에 `orc_job_connection` 추가 |
| `backend/ardp-packager/.env.test` | FTP 테스트 실행 방법(주석) |
| 봉인 설계서 §7 | 임시 조정이 끝났음을 이 설계서로 연결 |
