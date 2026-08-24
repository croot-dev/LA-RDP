# ardp-app-orchestrator

워크플로우 엔진 **어댑터**. 현재 구현은 Dagster.

> **사실의 정본은 [`docs/components/ardp-app-orchestrator/`](../../docs/components/ardp-app-orchestrator/)** 다.
> 여기는 「이 폴더를 열었을 때 무엇이 보이는가」만 적는다 — 소유표·상태표·API 표면을
> 여기 다시 적으면 정본이 둘이 되고, 어느 쪽이 이겼는지 실행해 봐야 알게 된다 (CLAUDE.md §8).
>
> **2026-08-20 에 이 문서를 209줄에서 여기까지 줄였다.** 지운 것은 전부 `run_id × partition`
> 모델의 설명이었다 — `assets/` · `ops.py` · `io_manager.py` · `partitions.py` 는
> ADR 0012 로 사라졌는데 이 문서만 그것들을 「있는 것」으로 설명하고 있었다.

---

## 무엇이 여기 있는가

```
src/ardp/app/orchestrator/
├── definitions.py         배선 — dagster 를 import 하는 «유일한» 파일
├── stages/                전이 — 엔진 없이 도는 평범한 함수
│   ├── table.py             STAGES: consumes → produces. 순서를 정하는 표
│   └── runner.py            그 표 한 줄을 실제로 돌린다
├── adapters/              바깥과 말하는 것
│   ├── protocol.py          컴포넌트와의 요청·응답 (제출 / 폴링)
│   ├── component.py         HTTP — Transient(429·연결거부) 와 실패를 가른다
│   └── transitions.py       Postgres — 선점 · 전이 · 이벤트 기록
├── state.py               우리가 소유하는 테이블의 파이썬 모양
├── uri.py                 산출물 주소를 «우리가» 정한다 (output_uri)
└── workspace.yaml         Dagster 가 이 모듈을 찾는 지점
```

**셋의 경계가 이 컴포넌트의 설계 전부다.**

| | 아는 것 | 모르는 것 |
|---|---|---|
| `definitions.py` | dagster · 언제 부를지 | 무엇을 하는지 |
| `stages/` | 전이 규칙 | dagster · HTTP · SQL |
| `adapters/` | HTTP · SQL | 순서 |

`stages/` 가 엔진을 모르는 것이 **규칙 3(오케스트레이터를 지워도 파이프라인이 선다)의
실체**다. `tests/architecture/test_03_orchestrator_free.py` 가 그것을 집행한다 —
`dagster` 를 import 하는 파일이 `definitions.py` 밖으로 새면 실패한다.

> **지금 `definitions.py` 는 비어 있다** (executor 선언만). `make ui` 를 띄우면
> 잡 목록이 빈 채로 뜬다. **그것이 지금의 정상 상태다** — 새 배선을 쓰는 중이고,
> 옛 배선은 「돌지 않는데 있는 것」이 되지 않도록 먼저 지웠다.
> 진행 상황: [`drift.md`](../../docs/components/ardp-app-orchestrator/drift.md) O-1.

## `run_launcher` 와 `executor` 는 다른 것이다

```
run_launcher  런 하나에 파드 하나
executor      op 하나에 파드 하나   ← definitions.py 가 선언하는 쪽
```

op 를 나누는 이유(파드 크기·풀 분리)는 **executor 가 있어야 실현된다.**
executor 없이 op 만 나누면 한 파드 안에서 순서만 갈릴 뿐이다.
어느 쪽인지는 config 가 정한다 — 배선에서 분기하지 않는다.

## 일부러 쓰지 «않는» 것

「다 들어갔나」를 판단하려면 **안 넣은 것과 그 이유**가 같이 적혀 있어야 한다.
아래는 배선이 다시 채워져도 유지되는 결정이다.

| 개념 | 왜 |
|---|---|
| `DagsterType` | 계약은 `adapters/protocol.py` 와 `contracts/interface.md` 가 소유한다. 두 벌로 만들지 않는다 |
| op `config_schema` / `RunConfig` | 설정의 소스는 루트 `.env` 하나다 (규칙 2). Dagster 설정과 섞으면 진실이 둘이 된다 |
| `@success_hook` / `@failure_hook` | 훅으로 알림을 보내면 오케스트레이터가 통신 채널을 알게 된다 |
| `dagster-pipes` | 출력 계약이 Dagster 스펙에 묶인다 → [ADR-0003](../../docs/adr/0003-dagster-pipes.md) |
| `AutomationCondition` | 센서로 충분하다. 자동 구체화는 비용이 조용히 새는 지점이라 명시적으로 켠다 |
| `IOManager` (봉투) | **새 모델에는 봉투가 없다.** 전이는 DB `status` 컬럼이 바뀌는 것이고, 산출물은 `output_uri` 에 있다. 값을 나르기 시작하면 저장소가 둘이 되고 엔진 교체가 막힌다 |
| 파일 단위 파티션 | 파일 하나를 파티션으로 표현하면 100만 파티션이 된다. 실행 단위는 `job_id × file_id` 이고 그것은 DB 의 행이다 (ADR 0012) |

## 엔진을 바꾼다면

`stages/` 와 `adapters/` 는 손대지 않고 `definitions.py` 만 다시 쓴다.
바꿀 수 있는지 확인하는 방법은 하나다 — **배선을 걷어내고 `stages/runner.run_stage()`
를 그냥 부른다.** 그것이 도는 한 엔진은 갈아 끼울 수 있다.

## 손으로 불러 보기

```bash
python -m ardp.app.orchestrator doctor   # 정의 로드 · Postgres · 담당 있음/없음
python -m ardp.app.orchestrator demo     # 컨베이어 한 장 — 어느 상태에서 어디로, 누가
```

## 검사

| 규칙 | 테스트 |
|---|---|
| 3 — 엔진을 아는 곳은 배선뿐 | `tests/architecture/test_03_orchestrator_free.py` |
| 7 — 얇다 · 값을 나르지 않는다 | `tests/architecture/test_09_orchestrator_thinness.py` |
| 12 — Transient 는 실패가 아니다 | `tests/test_transient_is_not_failure.py` · `tests/test_attempt_count_resets.py` |
