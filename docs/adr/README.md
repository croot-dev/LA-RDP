# docs/adr/

**결정만 적는다.** 고민이 없었던 것은 여기 오지 않는다.

각 ADR은 넷을 갖춘다.

1. 무엇을 결정했는가
2. 무엇을 포기했는가 (채택하지 않은 대안과 그 이유)
3. 이 결정이 틀렸다면 무엇을 보고 알 수 있는가
4. 어떤 테스트가 이 결정을 집행하는가

4번이 없는 ADR은 장식이다. 구조 규칙이라면 `tests/architecture/` 에 짝이 있어야 한다.

## 번호에 대하여

**번호는 다시 매기지 않는다.** 코드 주석·테스트·`.env.example` 이 「ADR 0004」처럼
번호로 결정을 가리키고 있어서, 번호를 옮기면 그 참조가 전부 거짓이 된다. 결정이
뒤집히면 새 번호를 받고 옛 번호는 «대체됨»으로 남는다.

**0001·0002 는 이 리포에 없다.** 초기 «모듈 + starter + autoconfigure» 조립 모델을
기록한 것이었고 문서가 유실됐다. ADR 0004 가 그 결정을 대체하면서 내용을 요약해
두었으므로, 없는 문서를 복원하지 않고 그 요약을 정본으로 본다.

## 목록

| 번호 | 결정 | 상태 |
|---|---|---|
| [0003](0003-dagster-pipes.md) | Dagster Pipes 를 «지금은» 쓰지 않는다 | **보류** — 전제(엔진 바이너리·K8s 러너)가 0004 로 소멸 |
| [0004](0004-structure-reduction.md) | 구조 축소 — 모듈을 지우고 경계를 두 개만 남긴다 | 채택 · 0001~0002 대체 |
| [0005](0005-component-dispatch.md) | 단계는 «담당 컴포넌트»가 실행한다 (`JobRunnerPort` 폐기) | **대체됨 (0012)** |
| [0006](0006-per-module-environments.md) | 락은 한 벌, 환경은 모듈별 | 채택 |
| [0007](0007-handoff-envelope.md) | 핸드오프 봉투는 `dagster` DB 에 둔다 | **대체됨 (0012 §3)** |
| [0008](0008-data-connector.md) | DataConnector — 제어면과 데이터면을 나눈다 | 채택 · **§3·§4 개정 2026-08-19** (`source_hash` 삭제 · 경로 규칙) |
| [0009](0009-api-as-gateway.md) | `ardp-app-api` 는 중계한다 — 계약은 컴포넌트가 소유한다 | 채택 · **§3 개정 2026-08-19** (`ardp-app-api` 가 응답 스키마를 선언) |
| [0010](0010-component-entrypoints.md) | 컴포넌트마다 손으로 부를 자리를 둔다 | 채택 |
| [0011](0011-replaceable-without-downtime.md) | 컴포넌트를 교체해도 제품은 서 있다 | 채택 · **§2 개정 2026-08-21** (`ardp-core` 축소로 적용 대상 이동) |
| [0012](0012-execution-unit-job-file.md) | 실행 단위는 `job_id × component_id × run_id` 다 | 채택 · **0005·0007 대체** · **§1 개정 2026-08-21** |
| [0013](0013-governance-is-a-service.md) | 거버넌스는 «부르는 것»이지 «가져가는 것»이 아니다 | 채택 · **§1·§4 개정 2026-08-21** (계약 위치 · 승인은 사람) |
| [0014](0014-connection-has-a-direction.md) | connection 은 방향을 갖는다 — source 와 destination 은 같은 것이다 | 채택 |

## 결정이 아닌 것

「어떻게 돌리는가」는 결정이 아니라 절차다. 여기 두면 ADR 이 런북이 되고,
런북이 된 문서는 결정이 바뀌지 않아도 계속 고쳐진다. 그래서 따로 둔다.

- [docs/guide/](../guide/) — 컴포넌트별 개발 «전» 가이드
- [docs/components/](../components/) — 컴포넌트별 `plan.md`(작업계획서) · `result.md`(작업결과서 · 어긋남)
- [contracts/interface.md](../../contracts/interface.md) — 인터페이스 명세 **정본** (외주가 읽는 계약)
