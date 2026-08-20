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

Dagster 는 **별도 `dagster` DB** 를 쓴다. 접속 정보는 루트 `.env` 의
`ARDP_DAGSTER_PG_DSN` 하나이고, yaml 은 `postgres_url: {env: …}` 로 그것을 읽는다.
DB·롤 생성은 `infra/compose/postgres/init/00-databases.sh` 가 한다.

업무 데이터(`ardp` DB)와 나누는 이유는 둘이다.

- **커넥션 풀 상한 분리** — 엔진의 런 폭주가 업무 질의를 굶기지 않는다.
- **버릴 수 있음** — 엔진을 바꾸기로 하면 이 DB 를 통째로 버린다.
  스키마로 나누면 남길 것을 골라내야 하고, 그 작업은 언제나 마이그레이션 중에 한다.
  `backend/ardp-app-orchestrator/…/handoff.py` 가 같은 근거를 적어 두고 있다.

> 예전에는 이 문서가 `ardp` DB 의 `ardp_meta` 스키마와 롤 `ardp_engine` 을 적고
> 그 근거로 `00-roles-and-schemas.sql` 을 가리켰다. **그 파일은 존재한 적이 없고**,
> 로컬 compose 도 개발서버도 별도 `dagster` DB 로 떠 있었다. 즉 문서와 yaml 둘만
> 혼자 다른 곳을 가리키고 있었고, `make ui` 가 그 yaml 을 읽지 않아 아무도 몰랐다.

## dagster-postgres 는 «의존성»이다

`storage: postgres` 를 적으면 `dagster-postgres` 가 필요하다. 없으면 인스턴스를
만드는 순간 「Couldn't import module dagster_postgres」로 죽는다. 루트
`pyproject.toml` 의 `orchestrator` extra 가 그것을 선언한다 — 스토리지를 «적는» 쪽과
그것을 «구현하는» 패키지는 같이 있어야 한다.
