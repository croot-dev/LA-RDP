# 구조 — 무엇이 무엇을 아는가

> `ardp-app-orchestrator` 컴포넌트 문서 — 정본은 이 폴더(`docs/`)다.
> 여기는 「이 폴더를 열었을 때 무엇이 보이는가」만 적는다.

---

## 파이프라인 — `(component_id, run)` 의 순서열

```
1  ardp-connector     / main      1-file   수집
2  ardp-extractor     / main      1-file   파싱·구조·청크
3  ardp-domain-agent  / main      n-file   의미·관계 분석      ← 배리어
4  ardp-packager      / main      n-file   팩 봉인            ← 배리어
5  ardp-connector     / deliver   n-file   목적지 전송         ← 배리어
```

**단계 신원은 «짝»이다.** `ardp-connector` 가 1번과 5번에 두 번 나오므로
`component_id` 하나로는 안 갈린다. `run`(모듈)이 그 둘을 가른다.

`n-file` 은 배리어다 — Job 의 앞단계가 «전부» 끝나야 1건이 생긴다.
`ordinal=0` 이라 `run_id` 가 Job 당 하나로 결정되고, 중복은 `ON CONFLICT` 가 접는다.

## 지금 배선된 것

```
activate_jobs   센서 30초   RUNNING 인데 run 이 0건인 Job → 1단계 run 생성
dispatch_* × 5  센서 30초   REQUESTED 인 그 단계 run → POST /{모듈}/execute
sweep_runs      스케줄 10분  만료된 run 회수 — 콜백 유실을 되돌리는 유일한 장치
```

`make ui` → **잡 7개 · 센서 6개 · 스케줄 1개.** 전부 기본 `STOPPED` 다 —
`dagster dev` 를 띄우는 것만으로 실제 DB 에 자동 처리가 시작되면 안 된다.
켜는 것은 `python tools/dagsterctl.py sensor on <이름>`.

**`dispatch_*` 를 루프로 만들지 않는다.** `dg.op(...)(fn)` 로 만들면 데코레이터가
사라져 `test_09` 의 검사 넷이 영원히 skip 된다 — 이 리포에서 4번 반복된 사고다.
단계가 다섯이므로 op 도 손으로 다섯 번 적는다.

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
| `AutomationCondition` | 센서로 충분하다. 자동 구체화는 비용이 조용히 새는 지점이라 명시적으로 켠다 |
| `IOManager` (봉투) | **이 모델에는 봉투가 없다.** 전이는 DB `status` 가 바뀌는 것이고, 산출물은 `output_uri` 에 있다. 값을 나르기 시작하면 저장소가 둘이 되고 엔진 교체가 막힌다 |
| 파일 단위 파티션 | 파일 1개를 파티션으로 표현하면 100만 파티션이 된다. 실행 단위는 `job_id × component_id × run_id` 이고 그것은 DB 의 행이다 |
| `uvicorn[standard]` | 선언 안 한 가속기(`httptools`)를 uvicorn 이 집으면 우리 동작이 형제 설치 상태에 갈린다. `serve()` 가 `http="h11"` 을 명시하는 이유 (result.md O-20) |

## 엔진을 바꾼다면

`stages/` 와 `adapters/` 는 손대지 않고 `definitions.py` 만 다시 쓴다.
바꿀 수 있는지 확인하는 방법은 하나다 — **배선을 걷어내고 `stages/external.run_submit()`
을 그냥 부른다.** 그것이 도는 한 엔진은 갈아 끼울 수 있다.
