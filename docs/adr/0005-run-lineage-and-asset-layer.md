# 0005 — 실행 계보는 행이고, 에셋은 기록·재개 층이다

2026-09-07 · 채택

## 무엇을 결정했는가

**① 「이 run 다음은 어느 run 인가」는 추정이 아니라 행이다.**
`ardp.orc_run_edge(parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq, input_uri)`.
관계 하나가 행 하나(n:m)이고, **다음 run 을 INSERT 하는 그 트랜잭션에서** 같이 쓴다
(`external.open_next` → `Transitions.link_inputs`). 자식이 재시도되면 새 시도로 복사한다.
부모의 «성공한 시도 번호»가 고정된다 — 부모가 세 번 시도됐어도 자식이 먹은 것은 하나다.

**② 콜백은 시도에 묶인다.** `/callback/{run_id}?a={attempt_seq}&t={token}`. 토큰이 시도
번호를 재료로 갖고, `settle` · `fail` · `mark_running` · `release` 가 그 시도만 옮긴다.
시도 1 이 타임아웃으로 접히고 시도 2 가 나간 뒤 시도 1 의 결과가 도착하면 200 `already`.

**③ Dagster 에셋은 «기록·재개 층»이다. 실행 층이 아니다.**
에셋 = Job 파티션 × 단계의 결과 집합 (5개). 정상 종료는 `asset_events_sensor` 가 DB 를
커서로 읽어 **런 없이** `AssetMaterialization` 으로 적는다. 백필 런은 `resume_stage` 로
격리된(FAILED) run 에 새 시도와 새 예산(`retry_limit`)을 열어 두고 **즉시 끝난다.**
보내는 것은 그대로 `dispatch_*` 센서이고, 다음 run 을 여는 것은 그대로 콜백이다.
기존 센서 6개와 스윕은 하나도 지우지 않았다.

## 무엇을 포기했는가

- **에셋 함수가 컴포넌트 완료를 기다리는 모델** (2026-09-07 외부 제안 `AIRDP_UPDATE`).
  에셋 함수가 최대 8시간 DB 를 폴링하며 런 슬롯을 쥔다. CLAUDE.md 3장 「보내고 기다리지
  않는다」와 정면으로 어긋나고, 기존 센서를 지워 폴링 경로가 사라진다. 그 제안에서
  계보 표 · 시도 펜싱 · 계보 API 의 «모양»만 가져왔다.
- **오케스트레이터가 S3 를 아는 것** (입력 매니페스트 쓰기 · 산출물 HEAD). 저장소를 아는
  컴포넌트가 하나 늘고 boto3 가 들어온다. 입력 집합의 고정은 간선 행이 이미 하고,
  산출물의 존재는 「COMPLETED 는 썼다는 뜻」이라는 컴포넌트 계약에 맡긴다.
- **`next_run_id` 컬럼 하나.** 배리어에서 부모 n 개가 자식 하나를 가리키고 분할 단계가
  생기면 반대다. 컬럼 하나로는 n:m 이 안 남는다.
- **007 이전 run 의 계보 복원.** 같은 경로·시각으로 관계를 확정하면 기록이 아니라 추정이다.
  API 가 `lineage_coverage=UNRECORDED` 로 표시하고 끝낸다.
- **성공 결과의 재계산을 같은 Job 에서.** `run_id` 에 코드 버전이 없어 같은 자리에
  덮어쓰게 된다. 재계산은 새 Job 이다.
- **파일 단위 파티션.** 100만 파티션이 된다. 파일별 run 은 계보 API 가 답한다.

## 이 결정이 틀렸다면 무엇을 보고 알 수 있는가

- `GET /runs/{run_id}/lineage` 가 `NOT_CREATED` 를 오래 답하는데 형제가 다 끝나 있다 —
  배리어가 안 열린 것이다. `resume_stage` 가 그 자리를 여는지, 아니면 콜백 트랜잭션이
  간선 INSERT 에서 깨져 롤백되는지 본다 (`orc_run_edge` 의 FK 가 첫 용의자다).
- 컴포넌트가 `?a=` 를 떼고 부른다 — 404 가 아니라 «옛 토큰 불일치» 404 가 난다.
  계약(interface.md §2.2)은 「쿼리까지 그대로 부른다」이고, 그것을 지키지 않는 컴포넌트가
  있으면 이 결정이 아니라 그 컴포넌트가 틀린 것이다.
- `asset_events_sensor` 의 커서가 멈춰 같은 단계가 매 주기 실체화된다 — 동시각 상한 잘림의
  `keys` 처리가 틀린 것이다 (`stages/assets.py::poll`).
- 백필 런이 초 단위가 아니라 분 단위로 걸린다 — 재개 층에 대기가 들어온 것이다.
  그 순간 3장이 깨졌다.
- Dagster 를 바꿔야 할 때 `stages/assets.py` 를 고쳐야 한다 — 엔진이 샌 것이다.

## 어떤 테스트가 이 결정을 집행하는가

| 무엇 | 어디 |
|---|---|
| 간선이 다음 run 을 여는 트랜잭션에서 쓰이고, 재시도가 복사한다 (구조) | `backend/ardp-app-orchestrator/tests/unit/test_lineage_is_recorded.py` |
| 네 전이 전부가 `attempt_seq` 로 좁힌다 · 토큰이 시도에 묶인다 · 늦은 콜백은 `already` | 위 파일 |
| 1:1 · n:1 간선 · 재시도 복사 · 울타리 · 백필 예산 · 완료 판정 · 계보 API (실제 Postgres) | `backend/ardp-app-orchestrator/integration-tests/test_run_lineage.py` |
| 에셋 5개가 표의 순서로 이어지고, 재개만 한 런이 실체화 없이 «성공»이며, 센서가 런 없이 기록한다 | `backend/ardp-app-orchestrator/tests/unit/test_asset_layer.py` |
| 에셋 본문이 얇고(≤20줄) 분기가 없으며 pool 을 선언한다 | `tests/architecture/test_09_orchestrator_thinness.py` |
| dagster 를 아는 파일이 `definitions.py` 하나다 | `tests/architecture/test_03_orchestrator_free.py` |
| 배리어의 자식이 성공한 부모 «전부»를 잇는다 (가짜 저장소) | `backend/ardp-app-orchestrator/tests/unit/test_barrier_opens_after_a_failed_last_run.py` |

## 남긴 것 (미정)

- 배리어의 열림 조건은 지금 「하나라도 성공하면」이다. 「전부 성공해야」로 바꾸고 Job
  파라미터로 부분 성공을 허용하는 안은 **미정** — 이 ADR 의 범위 밖이다.
- 배리어 단계의 컴포넌트에 «명시적 입력 목록»(간선에서 뽑은 `output_uri` 들)을
  `parameters.inputs` 로 실어 보내는 것. 컴포넌트 계약이 같이 바뀌어야 하므로 **미정**.
- `retry_limit` 을 사람이 API 로 조정하는 문. 지금은 백필이 설정값(`ARDP_MAX_ATTEMPT_COUNT`)
  만큼을 준다.
