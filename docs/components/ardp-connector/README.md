# `ardp-connector` (:8100)

> **컴포넌트 문서의 본보기다.** 나머지 컴포넌트도 같은 세 장을 갖는다
> ([../README.md](../README.md)). 「아직 없다」로 적힌 것은 승격이 끝나면 채워진다.

| 이 폴더 | 무엇 | 언제 바뀌나 |
|---|---|---|
| `README.md` | **이 컴포넌트가 무엇인가** — 한 문장 · 소유 · API 표면 · 의존 · `doctor`/`demo` · 실패 모드 · 교체 · 관련 ADR (아홉 절) | 결정과 코드를 따라 |
| [`plan.md`](plan.md) | **작업계획서** — 작업 ID 별 「어떻게 할 것인가」 | 작업을 시작할 때 insert |
| [`result.md`](result.md) | **작업결과서** — 결과 · 이슈 · **어긋남** (회의 안건) | 작업을 끝낼 때 insert |

## 1. 한 문장

**바깥과 파일을 주고받는 컴포넌트다.**

「수집 컴포넌트」가 아니다. ADR 0014 로 `source` 와 `destination` 이 하나의
`connection` 으로 합쳐지면서, 원천에서 받는 것과 목적지로 보내는 것을 **둘 다**
이 컴포넌트가 한다. 이름이 이미 그 뜻이었고, 좁게 쓰고 있었을 뿐이다.

## 2. 소유하는 것

**소유는 결정이다** — 코드가 이것과 어긋나면 코드가 틀린 것이다.

| 무엇 | 어디 |
|---|---|
| **테이블** | `connection` · `scan` · `spec` · `spec_file` |
| **DDL 정본** | `backend/ardp-connector/schema/` — **아직 없다.** 지금은 `adapters/postgres.py` 안의 파이썬 문자열이다 |
| **S3 경로** | `s3://<bucket>/job/{job_id}/raw/{file_id}/{파일명}` (inbound) |
| **`.env` 키** | `ARDP_CONNECTOR_URL` · `ARDP_CONNECTOR_PORT` · `ARDP_CONNECTOR_ALLOWED_ROOTS` · `ARDP_CONNECTOR_ALLOWED_HOSTS` |
| **API 경로** | `/data-connector/*` · 공통 `/jobs` · `/jobs/status` · `/health` |

**소유하지 않는 것** — `job` · `job_run` · `pipeline_file` 은 오케스트레이터의 것이다
(ADR 0012 §4). 「어떤 파일이 있나」까지가 여기이고, 「그중 무엇을 언제까지 보낼 것인가」는
저쪽이다.

## 3. API 표면

→ [`contracts/interface.md` §3~§5](../../../contracts/interface.md)

여기 다시 적지 않는다. 두 곳에 적으면 필드를 하나 늘릴 때 한쪽만 고쳐진다.

## 4. 의존

| 무엇을 부르나 | 언제 |
|---|---|
| Postgres (`ardp` DB) | 제어면 — 연결·스캔·정의 |
| 오브젝트 스토리지 (S3 호환) | 데이터면 — 원본 업로드 · 번들 내려받기 |
| `ardp-governance` (:8103) | 자기 일을 하기 **전** 판정 (ADR 0013) — **아직 안 붙었다** |

**무엇이 없으면 못 뜨나** — Postgres 와 오브젝트 스토리지. 이 둘은 개발서버에
이미 떠 있는 기성 제품이고 우리는 `.env` 의 접속 정보만 안다.

**형제 컴포넌트가 하나도 안 떠 있어도 혼자 뜬다.** 오케스트레이터·extractor·packager 를
기동 시 확인하지 않는다 — 확인하면 그 순간 독립 가동이 아니다.

> 거버넌스만 예외다. 판정 없이 통과한 데이터는 판정받은 적 없는 데이터이므로
> **뜨기는 하되 일은 멈춘다** (ADR 0013 「잃는 것」).

## 5. `doctor` 가 확인하는 것

```
[ardp-connector] doctor
  env  …\backend\ardp-connector\.venv  [자기 환경]
  ok 허용 루트                D:/AIRDP/ardp-otel-seaweedfs/data
  ok Postgres             스키마 준비됨
  ok 오브젝트 스토리지          s3://ardp/
  ─ 설 수 있다
```

**항목을 개별로 표시한다.** 「연결 실패」 한 줄로 끝내면 셋 중 무엇이 문제인지 몰라
설정을 세 번 고치게 된다.

**`[자기 환경]` 표시를 본다.** 루트 venv 에서 나온 초록은 「배포 가능」이 아니다 (ADR 0006).

| 확인 | 아직 없는 것 |
|---|---|
| 허용 루트 · Postgres · 오브젝트 스토리지 | **허용 호스트**(`ARDP_CONNECTOR_ALLOWED_HOSTS`) · **outbound 목적지** — ADR 0014 로 배포가 여기로 왔는데 `doctor` 가 아직 안 본다. 그러면 배포 경로가 「있다고 믿는 것」으로 남고, 그 사실은 배포 당일에 드러난다 |

## 6. `demo` 가 보여주는 것

허용 루트 하나를 스캔해 파일 목록을 낸다 — **원천에 실제로 닿는다**는 것을
눈으로 확인하는 최소 한 건이다. 로그 덤프가 되면 아무도 안 본다.

## 7. 실패 모드

| 무엇이 | 어떻게 실패하나 | 그때 무엇이 보이나 |
|---|---|---|
| 허용 루트 밖의 경로 | **거절** | 4xx + 사유. `ardp-app-api` 가 그대로 올린다 |
| `ARDP_CONNECTOR_ALLOWED_ROOTS` 가 비었다 | **전부 거절** | ⚠️ 「전부 허용」이 아니다. 고객이 경로를 정하는 구조라 화이트리스트가 없으면 임의 경로 열람과 같은 말이다 |
| 원천이 안 뜬다 | 제출 실패 | `Transient` — **실패로 세지 않는다.** 다음 주기 재시도 (ADR 0011) |
| Postgres 가 안 뜬다 | 기동 실패 | `doctor` 가 그 줄만 빨갛게 |
| 스캔 중 파일이 사라졌다 | 그 파일만 실패 | 나머지 배치는 진행. 부분 성공을 성공이라 하지 않는다 |

## 8. 교체할 때 (ADR 0011)

| | |
|---|---|
| **무상태인가** | 예. 진행 상태는 전부 Postgres 와 S3 에 있다 |
| **재시작 시 무엇이 살아남나** | 전부. 선점은 `stale_claim_minutes` 만료로 자동 회수되므로 물고 있던 작업이 사라지지 않는다 |
| **교체 중 들어온 요청** | 연결 거부는 부르는 쪽에서 `Transient` 로 다뤄진다 — 파일이 죽지 않는다 |
| **스키마 변경 순서** | `migrate` 를 **먼저**, 새 파드는 그다음. 컬럼 추가는 optional, 삭제는 두 세대에 걸쳐 |
| **`replicaCount`** | 2 이상. 한 벌이면 롤링이 성립하지 않는다 |
| **아직 없는 것** | `schema/` 디렉터리 · `migrate` 명령 · graceful shutdown(SIGTERM 처리) |

## 9. 관련 ADR

| | |
|---|---|
| [0008](../../adr/0008-data-connector.md) | 제어면과 데이터면을 나눈다 |
| [0014](../../adr/0014-connection-has-a-direction.md) | **connection 은 방향을 갖는다** — 배포가 여기로 온 근거 |
| [0012](../../adr/0012-execution-unit-job-file.md) | 실행 단위 · 소유표 · 파일 해시 제거 |
| [0013](../../adr/0013-governance-is-a-service.md) | 판정을 어떻게 받나 |
| [0011](../../adr/0011-replaceable-without-downtime.md) | 교체해도 제품은 선다 |
| [0010](../../adr/0010-component-entrypoints.md) | `doctor` · `demo` |
| [0006](../../adr/0006-per-module-environments.md) | 자기 환경에서 서는가 |
