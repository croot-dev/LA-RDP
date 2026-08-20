# `ardp-connector` (:8100)

> **컴포넌트 문서의 본보기다.** 나머지 컴포넌트도 같은 세 장을 갖는다
> ([../README.md](../README.md)). 「아직 없다」로 적힌 것은 승격이 끝나면 채워진다.

| 이 폴더 | 무엇 | 언제 바뀌나 |
|---|---|---|
| `README.md` | 정체성 — 한 문장 · **소유** · 의존 · 관련 ADR | 거의 안 바뀐다. 결정에 묶여 있다 |
| [`operating.md`](operating.md) | `doctor` · `demo` · 실패 모드 · 교체할 때 | 코드 따라 바뀐다 |
| [`drift.md`](drift.md) | **가이드와 달라진 것** — 회의 안건 | 사건마다 늘어난다 |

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
| **`.env` 키** | `ARDP_CONNECTOR_URL` · `ARDP_CONNECTOR_PORT` · `ARDP_CONNECTOR_ALLOWED_ROOTS` |
| **API 경로** | `/data-connector/*` · 공통 `/jobs` · `/jobs/status` · `/health` |

**소유하지 않는 것** — `job` · `job_file` · `pipeline_file` 은 오케스트레이터의 것이다
(ADR 0012 §4). 「어떤 파일이 있나」까지가 여기이고, 「그중 무엇을 언제까지 보낼 것인가」는
저쪽이다.

## 3. API 표면

→ [`contracts/interface.md` §4.1](../../../contracts/interface.md)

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
