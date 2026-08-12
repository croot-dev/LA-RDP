# deploy/dagster/

**Dagster 인스턴스 설정.** 우리 애플리케이션 설정(`config/`)이 «아니다».

| 파일 | 무엇 | 왜 여기인가 |
|---|---|---|
| `dagster-<env>.yaml` | 인스턴스 스토리지 · 런 런처 · 동시성 | 환경마다 다른 «인프라» 설정이다 |
| (모듈 안) `workspace.yaml` | 코드 로케이션 | 코드가 어디 있는지는 «코드의 사실»이라 모듈이 소유한다 |

## config/ 와 섞지 않는 이유

`config/application-*.yaml` 은 **ARDP 의 설정 스키마**다 — 어떤 구현을 조립할지 정한다.
`dagster.yaml` 은 **Dagster 제품의 설정 스키마**다 — 우리가 소유하지 않는다.

둘을 한 파일에 넣으면 엔진을 바꿀 때 우리 설정까지 흔들린다.
엔진을 Argo 로 바꾸면 `deploy/dagster/` 가 통째로 사라지고 `config/` 는 그대로여야 한다.
그것이 이 분리의 목적이다.

## 메타데이터 DB

Dagster 는 `ardp_meta` 스키마와 전용 롤(`ardp_engine`)을 쓴다.
업무 데이터(`ardp`)와 **커넥션 풀 상한을 분리**한다 — 엔진의 런 폭주가
업무 질의를 굶기지 않게 하기 위해서다. 스키마·롤 생성은
`infra/compose/postgres/init/00-roles-and-schemas.sql` 에 있다.
