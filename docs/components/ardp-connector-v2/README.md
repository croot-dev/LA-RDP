# `ardp-connector-v2` (:8110)

| 이 폴더 | 무엇 | 언제 바뀌나 |
|---|---|---|
| `README.md` | **이 컴포넌트가 무엇인가** — 한 문장 · 소유 · API 표면 · 의존 · `doctor`/`demo` · 실패 모드 · 교체 · 관련 문서 | 결정과 코드를 따라 |
| [`plan.md`](plan.md) | **작업계획서** — 작업 ID 별 어떻게 할 것인가 | 작업을 시작할 때 insert |
| [`result.md`](result.md) | **작업결과서** — 결과 · 이슈 · **어긋남** (회의 안건) | 작업을 끝낼 때 insert |

> **이 컴포넌트는 리포 규칙을 따르지 않습니다.** 완전 독립이라 자기 규칙을 자기가 갖고
> 있고, 그 규칙은 [`backend/ardp-connector-v2/CLAUDE.md`](../../../backend/ardp-connector-v2/CLAUDE.md)
> 에 있습니다. 루트 `.env` 를 읽지 않고 `ardp.core` 를 import 하지 않으며 루트 uv
> 워크스페이스의 멤버도 아닙니다. 이 폴더는 **리포가 이 컴포넌트를 어떻게 보는가**를
> 적는 자리이고, 사실의 정본은 컴포넌트 안의 문서입니다.

## 1. 한 문장

**데이터 원천에 접속해 무엇이 있는지 목록을 만들고, 고른 것을 오브젝트 스토리지로
옮기는 컴포넌트입니다.**

기존 `ardp-connector`(:8100)의 후속입니다. 둘은 아직 같이 있고, 어느 것을 언제
내릴지는 정해지지 않았습니다 (`result.md` 의 어긋남 참고).

## 2. 소유하는 것

**소유는 결정입니다.** 코드가 이것과 어긋나면 코드가 틀린 것입니다.

| 무엇 | 어디 |
|---|---|
| **테이블** | `ardp.connections` · `ardp.scans` · `ardp.scan_items` · `ardp.collections` · `ardp.collection_items` · `ardp.schema_migrations` |
| **DDL 정본** | [`backend/ardp-connector-v2/migrations/`](../../../backend/ardp-connector-v2/migrations/) — 번호 매긴 `.sql` 일곱 개. 이미지에 같이 실립니다 |
| **`.env` 키** | 이 컴포넌트만 자기 폴더의 `.env` 를 읽습니다. 접두사는 `CONNECTOR_` 이고 목차는 [`backend/ardp-connector-v2/.env.example`](../../../backend/ardp-connector-v2/.env.example) 입니다 |
| **API 경로** | `/connection-types` · `/connections/*` · `/scans/*` · `/collections/*` · `/health` · `/ready` |
| **오브젝트 스토리지 경로** | **소유하지 않습니다.** 수집 요청이 주는 `output_uri` 를 그대로 씁니다 |

**소유하지 않는 것** — 오케스트레이터의 job 테이블입니다. 이번 마일스톤에서는 커넥터가
자기 `connections` 를 읽고 있고, 그쪽 설계가 나오면 조회 경로만 바꿉니다.

## 3. API 표면

→ [`backend/ardp-connector-v2/docs/contract/api.md`](../../../backend/ardp-connector-v2/docs/contract/api.md)
· [`docs/contract/openapi.json`](../../../backend/ardp-connector-v2/docs/contract/openapi.json)

여기 다시 적지 않습니다. 두 곳에 적으면 필드를 하나 늘릴 때 한쪽만 고쳐집니다.

**`contracts/interface.md` 에는 아직 이 컴포넌트의 항목이 없습니다.** 그래서 리포의
IF-ID 체계와 이어지지 않고, 작업 ID 도 화면 ID 가 아니라 이 컴포넌트의 마일스톤 번호를
씁니다 ([`plan.md`](plan.md) 머리말).

## 4. 의존

| 무엇을 부르나 | 언제 | 없으면 |
|---|---|---|
| Postgres (`ardp` 스키마) | 커넥션 · 스캔 · 수집 상태 전부 | **못 뜹니다.** 설정이 없으면 기동 시 `ValidationError` 로 죽습니다 |
| 오브젝트 스토리지 (S3 호환) | 수집한 파일을 올릴 때 | 뜹니다. `/collections` 만 503 이고 커넥션 관리와 스캔은 그대로입니다 |
| 원천 (고객 FTP · PostgreSQL) | 연결 테스트 · 스캔 · 수집 | 그 커넥션만 실패합니다 |
| 오케스트레이터 HTTP | 완료 콜백을 보낼 때 | 폴링으로만 알립니다. 수집 자체는 동작합니다 |

**형제 컴포넌트가 하나도 안 떠 있어도 혼자 뜹니다.** 기동할 때 형제에 연결을 시도하지
않습니다.

## 5. `doctor` 가 확인하는 것

```
ardp-connector-v2 doctor
  [정상] 설정 — 이 폴더의 .env — 포트 8110, 로그 INFO
  [정상] 데이터베이스 — 10.240.1.10:5500/ardp
  [미설정] 오브젝트 스토리지 — 수집 API 가 503 을 냅니다. 커넥션 관리와 스캔은 그대로입니다
  [미설정] 오케스트레이터 DB — 커넥터의 connections 를 읽습니다 (설계문서 0002 13장)
  [정상] 임시 디렉터리 — /tmp (시스템 임시 디렉터리) — 남은 공간 114.9GB, 동시 전송 8개 × 가장 큰 파일 크기가 필요하다
```

**항목을 개별로 표시합니다.** 연결 실패 한 줄로 끝내면 다섯 중 무엇이 문제인지 몰라
설정을 여러 번 고치게 됩니다.

**미설정과 실패를 가릅니다.** 미설정은 그 기능만 안 도는 것이고 종료 코드는 0 입니다.
닿아야 하는데 못 닿은 항목이 있을 때만 1 입니다.

**`[자기 환경]` 표시가 없습니다.** 이 컴포넌트는 루트 워크스페이스의 멤버가 아니라
자기 `.venv` 하나뿐이고, 공유 환경에서 돌 수가 없습니다.

## 6. `demo` 가 보여주는 것

우리 DB 를 원천으로 삼아 한 바퀴 돕니다. 연결 테스트, `ardp` 스키마 목록 조회, 그리고
**수집 한 건을 실제로 옮깁니다.** 밖에서 준비할 것이 없습니다.

```
3) 수집 한 건
  옮겼다  s3://ardp/demo/ardp.schema_migrations.csv
          378바이트 · sha256:b74fb73cd7b4771f4685381e60798822bd28cea5ae8b31e834c048865b92db53
```

오브젝트 스토리지가 없으면 마지막 단계를 건너뛰고 이유를 한 줄로 말합니다. 옮기는
대상이 `ardp.schema_migrations` 로 고정된 이유는 `ardp.connections` 에 고객 자격증명이
평문으로 들어 있어서입니다.

## 7. 실패 모드

| 무엇이 | 어떻게 실패하나 | 그때 무엇이 보이나 |
|---|---|---|
| Postgres 가 안 뜬다 | **기동 실패** | `doctor` 의 데이터베이스 줄만 빨갛습니다. `/ready` 는 503 입니다 |
| 오브젝트 스토리지가 없다 | `/collections` 만 503 | 전송 워커를 아예 안 띄웁니다. 큐가 늘지 않으므로 나중에 설정을 채우고 다시 띄우면 됩니다 |
| 스토리지에 못 닿는다 | 그 항목만 `unreachable` | **재시도합니다.** 재시작하는 몇 초는 실패가 아니라 아직입니다 |
| 스토리지가 거절한다 | 그 항목만 `storage_failed` | 재시도하지 않습니다. 버킷 없음 · `output_uri` 형식 오류 · 권한입니다 |
| 원천이 안 뜬다 | 그 커넥션의 대기 항목 전부가 `queued` 로 남습니다 | **재시도 예산을 쓰지 않습니다.** 영구히 안 뜨는 원천은 종단 상태에 도달하지 않습니다 (`result.md` 어긋남 D-2) |
| 임시 디렉터리에 못 쓴다 | 그 항목이 `unknown` | **재시도 대상이 아닙니다.** `doctor` 가 미리 잡는 유일한 장치입니다 |
| 프로세스가 죽는다 | 물고 있던 항목이 `running` 으로 남습니다 | 다음 기동의 첫 주기에 `requeue_stale` 이 대기로 되돌립니다. 별도 청소 작업이 없습니다 |

## 8. 교체할 때

| | |
|---|---|
| **무상태인가** | 예. 진행 상태는 전부 Postgres 와 오브젝트 스토리지에 있습니다 |
| **재시작 시 무엇이 살아남나** | 티켓 번호와 항목 상태가 남습니다. 진행 중이던 전송은 클레임 만료로 회수되어 다시 집힙니다 |
| **같은 자리에 두 번 써도 되나** | 예. `output_uri` 를 부르는 쪽이 정해 주므로 중복 제출이 나도 같은 자리에 같은 결과가 쓰입니다 |
| **종료 신호** | 새 항목을 집지 않고 진행 중인 전송이 끝나기를 `CONNECTOR_COLLECT_SHUTDOWN_GRACE_SECONDS` 만큼 기다립니다. 상한을 넘겨도 강제로 끊지 않습니다. 끊으면 스토리지에 잘린 파일이 남습니다 |
| **스키마 변경 순서** | `python -m connector migrate` 를 **먼저**, 새 파드는 그다음입니다. 마이그레이션이 이미지에 실려 있습니다 |
| **`replicaCount`** | 아직 검증하지 않았습니다. 큐 선점이 `FOR UPDATE SKIP LOCKED` 라 여러 벌이 떠도 겹치지 않을 구조이지만 실제로 두 벌을 띄워 본 적이 없습니다 |
| **아직 없는 것** | 배포 차트 · SIGTERM 처리(uvicorn 기본값에 기대고 있습니다) · `contracts/interface.md` 등록 |

## 9. 관련 문서

| | |
|---|---|
| [`backend/ardp-connector-v2/docs/STATUS.md`](../../../backend/ardp-connector-v2/docs/STATUS.md) | **지금 어디까지 됐나.** 이어받는 세션은 여기부터 |
| [`docs/design/0001-connection-management.md`](../../../backend/ardp-connector-v2/docs/design/0001-connection-management.md) | 커넥션과 스캔을 왜 그렇게 정했나 |
| [`docs/design/0002-collection.md`](../../../backend/ardp-connector-v2/docs/design/0002-collection.md) | 수집을 왜 그렇게 정했나 |
| [`docs/plan/0002-collection.md`](../../../backend/ardp-connector-v2/docs/plan/0002-collection.md) | Task 1~11 의 상세 계획 |
| [`backend/ardp-connector-v2/README.md`](../../../backend/ardp-connector-v2/README.md) | 띄우는 법 · 실패 모드 |
| [ADR 0014](../../adr/0014-connection-has-a-direction.md) | connection 은 방향을 갖는다. **이 컴포넌트는 아직 방향 개념이 없습니다** |
| [ADR 0011](../../adr/0011-replaceable-without-downtime.md) | 교체해도 제품은 선다 |
| [ADR 0010](../../adr/0010-component-entrypoints.md) | `doctor` · `demo` |
