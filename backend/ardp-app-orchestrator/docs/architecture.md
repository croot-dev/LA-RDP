# 구조 — 무엇이 무엇을 아는가

> `ardp-app-orchestrator` 컴포넌트 문서 — 정본은 이 폴더(`docs/`)다.
> 여기는 「이 폴더를 열었을 때 무엇이 보이는가」만 적는다.

---

## 파이프라인 — `(component_id, run)` 의 순서열

```
1  ardp-connector     / main                 1-file   수집
2  ardp-extractor     / main                 1-file   파싱·구조·청크
3  ardp-domain-agent  / semantic_analysis    n-file   의미 분석          ← 배리어
4  ardp-domain-agent  / relation_extraction  n-file   관계 추출          ← 배리어
5  ardp-packager      / bundling             n-file   팩 봉인            ← 배리어
6  ardp-packager      / publishing           n-file   목적지로 발행      ← 배리어 · 목적지
```

**단계 신원은 «짝»이다.** `ardp-domain-agent` 가 3·4번, `ardp-packager` 가 5·6번에
두 번씩 나오므로 `component_id` 하나로는 안 갈린다. 모듈이 그 둘을 가른다.
마지막 단계(`publishing`)만 목적지 사본을 갖는다 — 2026-09-07 에 `connector/deliver` 를
지우고 팩을 보내는 일을 봉인한 쪽으로 옮겼다 (카탈로그 씨앗은 `ddl/008`).

`n-file` 은 배리어다 — Job 의 앞단계가 «전부» 끝나야 1건이 생긴다.
`ordinal=0` 이라 `run_id` 가 Job 당 하나로 결정되고, 중복은 `ON CONFLICT` 가 접는다.

## 지금 배선된 것

```
activate_jobs   센서 30초   RUNNING 인데 run 이 0건인 Job → 1단계 run 생성
dispatch_* × 6  센서 30초   REQUESTED 인 그 단계 run → POST /{모듈}/execute
sweep_runs      스케줄 10분  만료된 run 회수 — 콜백 유실을 되돌리는 유일한 장치
asset_events    센서 30초   끝난 단계 → 에셋 실체화 이벤트 · 시작된 Job → 파티션 등록
ardp/* × 6      에셋       Job 파티션 × 단계. 백필이 부르면 끊긴 자리를 «열어 두고» 끝난다
```

`make ui` → **잡 9개 · 센서 8개 · 스케줄 1개 · 에셋 6개.** 전부 기본 `STOPPED` 다 —
`dagster dev` 를 띄우는 것만으로 실제 DB 에 자동 처리가 시작되면 안 된다.
켜는 것은 `python tools/dagsterctl.py sensor on <이름>`.

## 에셋 층 — 기록하고 재개한다. 실행하지 않는다 (2026-09-07)

```
   실행 (그대로)                              기록 · 재개 (얹은 것)
   ─────────────────────────────              ───────────────────────────────────────
   dispatch_* 센서 ──POST /execute──▶ 컴포넌트   asset_events 센서: DB 에서 「단계 전체가
   콜백(:3071) ◀── 결과 ──────────── 컴포넌트      COMPLETED 된 (Job, 단계)」를 커서로 읽어
   콜백이 다음 run 을 열고 간선을 쓴다            런 «없이» AssetMaterialization(partition=job_id)
                                               백필 런: resume_stage() — 실패한 run 에 새 시도를
                                               열어 두고 «즉시» 끝난다. 보내는 것은 dispatch_*
```

- **에셋 = Job 파티션 × 단계의 결과 집합.** 파일마다 에셋을 만들지 않는다 (100만 파티션).
  파일별 run 은 `GET /runs/{run_id}/lineage` 가 답한다.
- **에셋 함수는 기다리지 않는다.** 컴포넌트를 기다리며 런 슬롯을 쥐는 순간 3장의
  「보내고 기다리지 않는다」가 깨진다. `resume_stage` 가 «목록»을 돌려주고 배선은
  `yield from` 할 뿐이다 — 빈 목록이면 실체화 없이 «성공»으로 끝난다 (`output_required=False`).
- **백필의 선택 단위는 Job × 단계.** 이미 성공한 파일은 다시 보내지 않고 격리된(FAILED)
  run 만 새 시도와 새 예산(`retry_limit`)을 받는다. 앞 단계는 끝났는데 자식이 없는 자리는
  콜백이 하던 그대로 `open_next` 로 연다. **성공 결과의 재계산은 새 Job 이다.**
- `stages/assets.py` 는 dagster 를 모른다 — 엔진을 아는 곳은 여전히 `definitions.py` 하나다.
- **실체화마다 버전을 싣는다 (2026-09-08).** `assets.Versions` 가 값을 만들고 `definitions.py` 가
  엔진의 시스템 태그로 옮긴다 — `code_version` 은 콜백이 실어 온 **컴포넌트 버전**(우리 에셋
  함수의 코드가 아니다 — 일은 컨테이너가 했다), `data_version` 은 성공한 시도
  `(run_id, attempt_seq, component_version)` 집합의 sha256, `input_data_version/<앞 단계>` 는
  앞 단계의 같은 지문이다. 파일을 읽지 않는다 — 시도가 행이라 그 행들이 「무엇이 다시
  만들어졌나」를 이미 말한다. 앞 단계가 다시 끝나 지문이 바뀌면 엔진이 뒤 단계에 「입력이
  바뀌었다」를 표시한다. **이것은 기록의 버전이지 데이터의 버전이 아니다** — 산출물은 같은
  자리에 덮어쓰고, 옛 파일로 되돌리는 장치는 없다. 콜백이 `component_version` 을 안 실으면
  `code_version` 태그가 빠지고 엔진은 그 실체화의 계보(provenance)를 만들지 않는다.

## 데이터의 버전 — 단위는 Job, 복원은 새 시도 (ddl/009, 2026-09-08)

완료된 산출물은 덮어써지지 않는다 (재시도는 `FAILED` 에만, 재계산은 새 Job, 경로에 `job_id`).
그래서 버전 관리에 필요한 것은 저장이 아니라 **잇는 것과 되돌리는 것** 둘이다.

- **잇기** — `orc_job.supersedes_job_id`. 사슬의 뿌리가 데이터셋의 신원이고,
  `GET /jobs/{job_id}/versions` 가 뿌리부터 자손까지 낸다. `is_current` 는 같은 목적지로 나간
  것 중 마지막으로 발행된 Job — **계산하지 저장하지 않는다.** 포인터가 있으면 실제 발행과 어긋난다.
- **되돌리기** — `POST /jobs/{job_id}/publish`. 그 Job 의 publishing run 에 `attempt_seq + 1` 을
  연다 (`Transitions.republish`). 팩은 다시 만들지 않고, 보내는 것은 dispatch 센서, 정산은 콜백,
  닫는 것은 `settle_job` — 여느 시도와 같다. 에셋 층은 발행 단계가 다시 끝난 것을 새
  `data_version` 으로 한 번 더 실체화한다.
- 조건은 패키저의 publishing 이 같은 목적지에 **덮어쓴다**는 것이다. 그것은 패키저의 계약이고
  여기서 확인하지 않는다 (interface.md `OR-IF-009`, 미정).

## 계보 — 「이 run 다음은 어느 run 인가」는 행이다 (ddl/007)

`orc_run_edge(parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq, input_uri)`.
**다음 run 을 INSERT 하는 그 트랜잭션에서** 같이 쓴다 — 1-file 은 부모 하나, 배리어는
앞 단계의 성공한 run 전부. 재시도는 새 행이므로 간선도 새 시도로 복사된다. 배리어의
`input_uri` 는 Job 프리픽스지만 «실제로 들어간 파일»은 간선이 말한다.
`publishing` 의 입력은 계산한 번들 자리가 아니라 `bundling` 이 **실제로 쓴** `output_uri` 다.

콜백은 `?a={attempt_seq}&t={token}` 으로 나가고 토큰이 시도에 묶인다. 시도 1 의 늦은
콜백은 시도 2 를 옮기지 못한다 — 토큰이 첫 울타리, `settle(attempt_seq=)` 가 둘째다.

**`dispatch_*` 를 루프로 만들지 않는다.** `dg.op(...)(fn)` 로 만들면 데코레이터가
사라져 `test_09` 의 검사 넷이 영원히 skip 된다 — 이 리포에서 4번 반복된 사고다.
단계가 여섯이므로 op 도 손으로 여섯 번 적는다.

담당이 `/execute` 를 아직 안 여는 단계도 배선은 있다. 「없다」는 `doctor` 가
회색으로 말하고, 대기열은 담당이 뜨는 순간 흘러간다.

## `run_launcher` 와 `executor` 는 다른 것이다

```
run_launcher  런 1개에 파드 1개
executor      op 1개에 파드 1개   ← definitions.py 가 선언하는 쪽
```

op 를 나누는 이유(파드 크기·풀 분리)는 **executor 가 있어야 실현된다.**
executor 없이 op 만 나누면 한 파드 안에서 순서만 갈릴 뿐이다.
어느 쪽인지는 config 가 정한다 — 배선에서 분기하지 않는다.

## 일부러 쓰지 «않는» 것

「다 들어갔나」를 판단하려면 **안 넣은 것과 그 이유**가 같이 적혀 있어야 한다.

| 개념 | 왜 |
|---|---|
| `DagsterType` | 계약은 `adapters/protocol.py` 와 `contracts/interface.md` 가 소유한다. 두 벌로 만들지 않는다 |
| op `config_schema` / `RunConfig` | 설정의 소스는 루트 `.env` 하나다 (규칙 2). Dagster 설정과 섞으면 진실이 둘이 된다 |
| `@success_hook` / `@failure_hook` | 훅으로 알림을 보내면 오케스트레이터가 통신 채널을 알게 된다 |
| `dagster-pipes` | 출력 계약이 Dagster 스펙에 묶인다 |
| `AutomationCondition` | 센서로 충분하다. 자동 구체화는 비용이 조용히 새는 지점이라 명시적으로 켠다. 에셋의 «실체화»도 센서(`asset_events`)가 런 없이 적는다 |
| 에셋 함수 안의 대기 루프 | 컴포넌트를 기다리며 런 슬롯을 쥔다 — 3장 「보내고 기다리지 않는다」. 에셋은 재개만 하고 즉시 끝난다 |
| 오케스트레이터의 S3 접근 (매니페스트 · HEAD) | 저장소를 아는 컴포넌트가 하나 늘어난다. 입력 집합의 고정은 간선 행이 이미 한다 |
| `IOManager` (봉투) | **이 모델에는 봉투가 없다.** 전이는 DB `status` 가 바뀌는 것이고, 산출물은 `output_uri` 에 있다. 값을 나르기 시작하면 저장소가 둘이 되고 엔진 교체가 막힌다 |
| 파일 단위 파티션 | 파일 1개를 파티션으로 표현하면 100만 파티션이 된다. 실행 단위는 `job_id × component_id × run_id` 이고 그것은 DB 의 행이다. 파티션은 `job_id` 하나다 |
| `uvicorn[standard]` | 선언 안 한 가속기(`httptools`)를 uvicorn 이 집으면 우리 동작이 형제 설치 상태에 갈린다. `serve()` 가 `http="h11"` 을 명시하는 이유 (result.md O-20) |

## 엔진을 바꾼다면

`stages/` 와 `adapters/` 는 손대지 않고 `definitions.py` 만 다시 쓴다.
바꿀 수 있는지 확인하는 방법은 하나다 — **배선을 걷어내고 `stages/external.run_submit()`
을 그냥 부른다.** 그것이 도는 한 엔진은 갈아 끼울 수 있다.
