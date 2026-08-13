# 아키텍처

## 무엇을 만드는가

원천의 문서를 모아 **AIReadyDataPack** 으로 봉인한다. 팩이 파는 것은 데이터가 아니라
**그 데이터에 대해 답할 수 있다는 사실**이다.

    어디서 왔어?        provenance   ← 커넥터가 만든 source_hash 가 뿌리
    무슨 처리 했어?      lineage      ← 입력 digest → 연산 → 출력 digest
    어떤 코드였어?      execution    ← engine_digest · operation_version
    어떤 모델이?        execution    ← model_version · prompt_version
    왜 이렇게 됐어?      governance   ← 판정 + 규칙 + 근거
    원본까지 갈 수 있어?  lineage 역방향 접기

이 여섯 질문에 답하지 못하는 산출물은 이 제품이 아니다. 설계의 거의 모든 제약이
여기서 나온다.

## 전체 그림

```
                    ┌─────────────┐
   브라우저 ──REST──▶│    door     │  ardp-app-api :8000
                    │ (프록시)     │  프론트가 보는 유일한 백엔드
                    └──────┬──────┘
                           │ httpx
                    ┌──────▼───────────────┐
                    │   DataConnector      │  ardp-connector :8100
                    │  제어면: 연결·스캔·선택 │
                    │  데이터면: collect     │
                    └──┬────────────────┬──┘
                       │                │
              Postgres │                │ S3
              (ardp DB)│                │
                       ▼                ▼
              connection·spec      SeaweedFS
              spec_file·scan       sources/  원본
                                   runs/     아티팩트 · 매니페스트

   ┌──────────────────────┐
   │ ardp-app-orchestrator│  Dagster
   │  센서 → 파티션        │──┐
   │  op  → 단계 요청      │  │ httpx  /data-connector/step
   └───────┬──────────────┘  └────────────▶ (담당 컴포넌트)
           │ 봉투
           ▼
      Postgres (dagster DB)
```

## 컴포넌트 여섯

| 모듈 | 역할 | 프로세스로 뜨나 |
|---|---|---|
| `ardp-core` | 계약 · 파이프라인 로직 · 계보. **인프라를 모른다** | ✗ 라이브러리 |
| `ardp-connector` | 원천 연결 · 스캔 · 선택 · 수집 | ✓ `:8100` |
| `ardp-governance` | 정책 판정 + 근거 | ✗ 라이브러리 |
| `ardp-packager` | AIReadyDataPack 봉인 | ✗ 라이브러리 |
| `ardp-app-api` | door — 컴포넌트 API 중계 | ✓ `:8000` |
| `ardp-app-orchestrator` | Dagster 자산 · op · 센서 | ✓ Dagster |

**각 모듈은 자기 `.venv` 를 갖는다** (ADR 0006). `ardp-app-orchestrator` 에 `boto3` 가 없고
`ardp-connector` 에 `dagster` 가 없다 — 컨테이너 단위 교체가 말이 아니라 사실이 되게.

### 헥사고널 배치 — `ardp-connector` 예시

```
ardp-connector/src/ardp/connector/
  domain.py     제어면의 말 (Connection · Spec · SpecFile · Scan)
  ports.py      SourceScannerPort · SpecStorePort · ObjectWriterPort
  service.py    유즈케이스 ← 헥사곤 안쪽. 프레임워크를 모른다
  adapters/
    filesystem.py  원천 훑기
    postgres.py    제어면 영속
    seaweed.py     목적지 (S3)
  api.py        인바운드 어댑터 — 컴포넌트 API
  pipeline.py   인바운드 어댑터 — ConnectorPort (오케스트레이터가 부른다)
  __main__.py   컴포지션 루트 (serve · doctor · demo)
```

**포트는 «누가 필요로 하는가»의 자리다.** `ardp.core.ports` 는 파이프라인이 부르는 것,
`ardp.connector.ports` 는 커넥터 자신이 부르는 것. 컴포넌트마다 포트가 다르다.

**인바운드 어댑터가 둘이어도 로직은 한 벌**이다 (`api.py` 와 `pipeline.py` 가 같은
`service` 를 부른다). 로직이 두 벌이 되는 순간 「화면으로 한 것」과 「파이프라인이 한 것」이 갈린다.

## 파이프라인 9단계

```
collect ─▶ parse ─▶ chunk ─▶ embed ──────────────┐
                        └─▶ analyze_semantics ─▶ analyze_relations
                                    └─▶ govern ──┤
                                                 ▼
                                            package ─▶ publish
```

`make demo` 의 `ardp-core` 출력이 이 표를 그대로 찍는다. **이 표가 곧 의존 그래프**이고,
Dagster 자산 그래프와 같은 모양이어야 한다.

### 단계별 담당

| 단계 | 담당 | 상태 |
|---|---|---|
| `collect` | DataConnector | ✅ 동작 |
| `parse` · `chunk` · `embed` | **외주 컨테이너** | ⬜ 미연결 |
| `analyze_semantics` · `analyze_relations` | **외주 컨테이너** | ⬜ 미연결 |
| `govern` | `ardp-governance` (모듈은 있고 컴포넌트가 없다) | ⬜ 미연결 |
| `package` · `publish` | `ardp-packager` (〃) | ⬜ 미연결 |

담당표는 `ardp/app/orchestrator/dispatcher.py` 의 `COMPONENT_OF` 한 곳에 있다.
빈 자리는 `StepNotDispatchable` 로 **시끄럽게** 멈춘다 — 조용히 넘어가면 자산이
«성공한 채로» 아무것도 안 하고 끝난다.

## 데이터가 놓이는 곳

| 어디 | 무엇 |
|---|---|
| **Postgres `ardp`** | 제어면 — `connection` · `spec` · `spec_file` · `scan` |
| **Postgres `dagster`** | 워크플로우 엔진 저장소 + 핸드오프 봉투(`handoff`) |
| **SeaweedFS `sources/<spec_id>/…`** | 고객 원본. 키가 원천 구조를 비춘다 |
| **SeaweedFS `runs/<run_id>/<partition>/<step>/`** | 단계 산출물(`*.jsonl`) + `manifest.json` |
| **SeaweedFS `datapacks/…`** | 발행된 팩 포인터 |

DB 를 둘로 나누는 이유: 엔진을 바꾸기로 하면 `dagster` DB 를 **통째로 버릴 수 있어야** 한다.

## 계약의 핵심 두 개

### `StepRequest` — 「무엇을 실행하라」

```python
StepRequest(run_id, step, partition, inputs: tuple[ArtifactRef, ...], operation_version, parameters)
```

`inputs` 가 핵심이다. 담당 컴포넌트는 저장소를 **탐색하지 않고** 여기 적힌 것만 읽는다.
탐색이 들어오면 같은 파티션을 두 번 돌렸을 때 어느 산출물이 어느 실행의 것인지 말할 수 없고,
계보가 사후 추정이 된다.

### `StepManifest` — 「어디에 있고 어떻게 만들어졌나」

```python
StepManifest(external_id, run_id, step, status, partition,
             outputs: tuple[ArtifactRef, ...], operation: OperationManifest, message)
```

**데이터가 아니다.** 실제 산출물은 오브젝트 스토리지에 있고 `ArtifactRef.uri` 가 가리킨다.
`digest` 가 「그때 그 산출물인가」에 답한다.

## 관련 결정

- [ADR 0004](../adr/0004-structure-reduction.md) — 왜 모듈이 17개에서 6개가 됐는가
- [ADR 0005](../adr/0005-component-dispatch.md) — 단계를 누가 실행하는가
- [ADR 0008](../adr/0008-data-connector.md) — DataConnector 의 제어면/데이터면
- [ADR 0009](../adr/0009-door-as-gateway.md) — door 가 왜 얇은가
