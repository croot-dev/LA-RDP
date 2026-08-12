# ardp-app-orchestrator

워크플로우 엔진 **어댑터**. 현재 구현은 Dagster.

## 무엇이 여기 있고, 무엇이 없는가

```
src/ardp/app/orchestrator/
├── definitions.py    코드 로케이션 진입점 — 선언만, 로직 없음
├── assets/           자산 = «상태». 도메인 하나에 파일 하나
│   └── document.py
├── ops.py            op = «엔진 호출 한 번» + 재시도 · 풀 정책
├── partitions.py     «무엇을 다시 처리할지»의 단위 (날짜 × 원천)
├── sensors.py        사건 반응 — 원천 발견 · 도착 · 실패 알림
├── resources.py      ArdpResource — 자산이 컨테이너에 닿는 유일한 통로
├── io_manager.py     핸드오프 «봉투»만 나른다 (데이터 아님)
├── jobs.py           어떤 자산 묶음을 한 번에 돌릴지
├── schedules.py      «언제» 도는지
└── workspace.yaml    Dagster 가 이 모듈을 찾는 지점
```

## Dagster 개념별 분리 — 필요한 만큼만

| 개념 | 두는가 | 이유 |
|---|---|---|
| `assets/` | **패키지** | 도메인 모델이다. 도메인이 늘면 파일이 는다 |
| `resources.py` | 파일 | 하나뿐이고 커질 이유가 없다 |
| `io_manager.py` | **파일** | 없으면 운영에서 깨진다 (아래) |
| `jobs.py` | 파일 | 백필·부분 재처리가 늘어나는 자리 |
| `schedules.py` | 파일 | 센서가 생기면 `sensors.py` 를 옆에 만든다 |
| `partitions.py` | 아직 없음 | 파티션이 실제로 필요해지면 그때 |
| `ops.py` | **파일** | 자산 하나가 «엔진 호출 여러 번»일 때 |

---

## 자산과 기능을 나눈다 — asset = 상태, op = 호출

```
@asset         엔진 호출이 «한 번»인 단계
@graph_asset   엔진 호출이 «여러 번»인 단계. 안에서 op 들이 이어진다
@op            엔진 호출 «한 번» + 재시도 · 풀 · 파드 크기 정책
@asset_check   그 상태가 «쓸 수 있는 상태인지» 묻는다
```

```python
@dg.graph_asset(key_prefix=[DOMAIN], group_name=GROUP)
def extracted_chunks(raw_documents: StepResult) -> StepResult:
    return ops.embed_chunks(ops.chunk_documents(ops.parse_documents()))
```

하류가 보는 것은 **«추출이 끝난 상태» 하나**다. 그 안이 세 번의 호출이라는 사실은
자산 그래프에 드러나지 않는다 — 그것이 `@graph_asset` 을 쓰는 이유다.

### 왜 나누는가

| 얻는 것 | 예 |
|---|---|
| 재시도 단위가 작아진다 | 임베딩만 실패했는데 파싱부터 다시 하지 않는다 |
| 풀을 따로 건다 | 파싱은 CPU(`extract`), 임베딩은 GPU 대기(`embed`) |
| 파드 크기를 따로 준다 | `k8s_job_executor` 에서 op 마다 파드가 뜬다 |

**호출이 한 번뿐인 단계는 op 로 쪼개지 않는다.** 껍데기만 늘어난다.
지금 6단계 중 `extracted_chunks` 와 `domain_analyses` 만 `@graph_asset` 이다.

### op 에 «기능»을 넣으면 안 되는 이유

이 모듈은 컴파일되지 않은 이미지로 배포된다. op 안에 파싱·임베딩 로직을 넣으면
그 소스가 이 이미지로 따라 들어오고, **엔진을 Nuitka 로 컴파일해 감춘 의미가 사라진다.**

op 본문은 언제나 이 형태다.

```python
@dg.op(pool="embed", retry_policy=NETWORK_RETRY)
def embed_chunks(context, ardp, chunked: StepResult) -> StepResult:
    return _invoke(context, ardp, "embed")
```

`test_09` 가 강제하는 것 — op 는 `ops.py` 에만, 본문 12줄 이하,
반드시 러너를 호출, `pool=` 과 `retry_policy=` 둘 다 선언,
`graph_asset` 본문에 `if`/`for` 금지(분기는 엔진 안에서 한다).

### run_launcher 와 executor 는 다른 것이다

```
run_launcher  런 하나에 파드 하나   → deploy/dagster/dagster-prod.yaml
executor      op 하나에 파드 하나   → 같은 파일의 execution.config.k8s
```

op 로 나눈 이유(파드 크기 분리)는 **executor 가 있어야 실현된다.**
executor 없이 op 만 나누면 한 파드 안에서 순서만 갈릴 뿐이다.

## IOManager 가 «반드시» 필요한 이유

Dagster 의 기본 `fs_io_manager` 는 반환값을 **로컬 디스크**에 피클로 쓴다.
`K8sRunLauncher` 를 쓰면 각 단계가 다른 파드에서 돌기 때문에,
앞 단계가 쓴 파일을 뒤 단계가 읽을 수 없다.

**로컬에서는 되고 운영에서만 깨지는** 전형적인 함정이다.

`PointerIOManager` 는 `ObjectStorePort` 에 위임해 «봉투»만 나른다.

```
StepResult(external_id=…, record_count=…, artifact_uri="s3://…")
```

실제 산출물은 엔진이 이미 저장소에 써 두었고 Dagster 는 그것을 다시 옮기지 않는다.
옮기기 시작하면 같은 데이터가 두 곳에 생기고, 엔진을 바꿀 때 Dagster 스토리지가 발목을 잡는다.

그래서 봉투에 **16KB 상한**을 두고 넘으면 «조용히 느려지는» 대신 **시끄럽게 실패**시킨다.

| 여기 있다 | 여기 없다 | 어디 있나 |
|---|---|---|
| 자산 순서 (리니지) | 파이프라인 로직 | `ardp-core/…/pipeline/` |
| 풀 «이름» 선언 | 풀 «상한값» | `config/application-*.yaml` |
| 스케줄 크론 | 컴포넌트 구현 | `ardp-connector` 등 각 모듈 |
| 자산 체크 | 인스턴스 스토리지 · 런 런처 | `deploy/dagster/dagster-*.yaml` |

## 자산이 `ardp.core.pipeline` 을 import 하지 «않는» 이유

이 모듈은 **컴파일되지 않은 파이썬 이미지**로 배포된다.
여기서 step 함수를 직접 부르면 파이프라인 로직이 이 이미지로 따라 들어오고,
엔진을 Nuitka 로 컴파일해 소스를 감춘 의미가 사라진다.

그래서 자산은 «무엇을 실행할지»만 말하고, 실행은 항상 러너를 통한다.

```python
def _step(context, ardp, step):
    result = ardp.runner.submit(step=step, run_id=context.run_id)
    context.add_output_metadata({...})
    return {"step": step, "artifact_uri": result.artifact_uri}
```

```
inprocess 바인딩 → 같은 프로세스에서 엔진 코드 호출        (로컬 개발)
k8s 바인딩       → ardp-engine 바이너리를 K8s Job 으로     (개발서버 · 운영)
```

두 경우 모두 이 파일은 같다. 자산 코드가 환경에 따라 달라지지 않는다.

검사: `tests/architecture/test_09_orchestrator_thinness.py`
— 로직 import 금지 · 컴포넌트 import 금지 · 자산 본문 20줄 상한 · 풀 미지정 금지.

## 엔진을 바꾼다면

`ardp-app-orchestrator-argo` 를 옆에 만들고, `ardp-core` 와 컴포넌트 모듈은 손대지 않는다.
`deploy/dagster/` 는 통째로 사라지고 `config/` 는 그대로여야 한다 — 그것이 이 분리의 목적이다.

바꿀 수 있는지 확인하는 방법은 하나뿐이다. 이 모듈을 지우고 `ardp-engine run` 을 돌려본다.
`tests/architecture/test_03_orchestrator_free.py` 가 그것을 자동으로 한다.


---

## Dagster 개념 커버리지

「다 들어갔나」를 판단하려면 «안 넣은 것과 그 이유»가 같이 적혀 있어야 한다.

### 쓰고 있다

| 개념 | 어디 | 왜 |
|---|---|---|
| `@asset` | `assets/document.py` | 호출 한 번인 단계 |
| `@graph_asset` | 같은 곳 | 호출 여러 번인 단계 |
| `@op` + `RetryPolicy` | `ops.py` | 재시도·풀·파드 크기 분리 |
| `@asset_check` | `assets/document.py` | 임베딩 계약 · production_ready |
| `MultiPartitionsDefinition` | `partitions.py` | 날짜 × 원천 — 증분의 단위 |
| `DynamicPartitionsDefinition` | 같은 곳 | 원천은 고객마다 다르다 |
| `BackfillPolicy` | 같은 곳 | 30일치를 한 런으로 |
| `code_version` · `owners` | `assets/document.py` | 낡음 감지 · 소유 책임 |
| `@sensor` · `@run_failure_sensor` | `sensors.py` | 도착 반응 · 실패 알림 |
| `build_schedule_from_partitioned_job` | `schedules.py` | 전량이 아니라 «어제치» |
| `define_asset_job` | `jobs.py` | 전 구간 · 부분 재처리 |
| `ConfigurableResource` | `resources.py` | 컨테이너 주입 |
| `ConfigurableIOManager` | `io_manager.py` | 파드 간 봉투 전달 |
| `executor` | `definitions.py` | op 마다 파드 |
| 풀(동시성) | 자산·op 데코레이터 | 상한값은 `config/` |

### 일부러 쓰지 않는다

| 개념 | 왜 |
|---|---|
| `@graph` (비자산) | 자산 없는 그래프가 필요한 작업이 없다. 생기면 그때 |
| op 기반 `@job` | 모든 작업이 자산을 낳는다 |
| `DagsterType` | 계약은 `ardp.core.contracts` 의 pydantic 모델이 소유한다. 두 벌로 만들지 않는다 |
| op `config_schema` / `RunConfig` | 설정은 `config/` 4겹이 소유한다. Dagster 설정과 섞으면 진실이 둘이 된다 |
| `@success_hook` / `@failure_hook` | 관측은 OTel 이 가져간다. 훅으로 알림을 보내면 오케스트레이터가 통신 채널을 알게 된다 |
| `dagster-pipes` | 엔진 출력 계약이 Dagster 스펙에 묶인다 → [ADR-0003](../../docs/adr/0003-dagster-pipes.md) |
| `AutomationCondition` | 센서로 충분하다. 자동 구체화는 비용이 조용히 새는 지점이라 명시적으로 켠다 |
| `FreshnessPolicy` | 신선도는 `@asset_check` 로 표현한다 — 판정 근거가 코드에 남는다 |

### 아직 없다 — 필요해지면 추가

| 개념 | 언제 |
|---|---|
| `@multi_asset` | 한 번의 엔진 호출이 자산 여럿을 낳을 때 (예: 청크 + 임베딩을 따로 노출) |
| `DynamicOut` 팬아웃 | 원천 하나를 샤드로 쪼개 병렬 처리할 때 |
| `AssetSpec` (외부 자산) | 고객사 원천 테이블을 그래프에 «관측만» 표시할 때 |
| `AssetObservation` | 구체화 없이 메타데이터만 기록할 때 |

## 테스트

```
tests/
├── conftest.py          FakeRunner — JobRunnerPort 의 가짜 구현
├── test_assets.py       «무엇을 어떤 순서로 요청했는가»만 본다
└── test_definitions.py  로드 · 전 자산 파티션 · 소유자 · 기본 STOPPED
```

**실제 DB·모델·엔진 바이너리가 필요해지면 자산이 두꺼워진 것이다.**
가짜 러너 하나로 전부 검증된다는 사실이 이 모듈이 얇다는 증거다.