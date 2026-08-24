# ADR 0012 — 실행 단위는 `job_id × component_id × run_id` 다

- 상태: 채택 (Accepted)
- 날짜: 2026-08-19 · **§1 개정 2026-08-21** (`file_id` → `component_id × run_id`)
- 전제: ADR 0004 (교체 단위는 컨테이너) · ADR 0011 (교체해도 제품은 선다)
- 대체하는 것: **ADR 0005** (`StepDispatcherPort` 동기 `submit`) · **ADR 0007** (핸드오프 봉투)
- 근거 자료: **폐기됐다.** `incubator/ardp-app-pipeline` 은 `ardp-app-orchestrator` 로
  승격하고 삭제됐고(2026-08-20), 대조표 `docs/incubator-mapping.md` 도 결정이 이 ADR 과
  0013·0014 로 옮겨간 뒤 지웠다. **거기서 나온 결론은 아래 §맥락·§1~§3 에 옮겨 적었다** —
  ADR 은 스스로 완결되어야 하므로 없는 문서를 근거로 인용하지 않는다.
- **파일명은 바꾸지 않는다** (`…-job-file.md`). README 「번호는 다시 매기지 않는다」와 같은
  이유로, 링크가 이미 이 이름을 가리키고 있다.

## 맥락

이 리포는 **두 개의 실행 모델**을 동시에 갖고 있었다.

|  | `backend/` | `incubator/ardp-app-pipeline` |
|---|---|---|
| 실행 단위 | `run_id × partition` — 「언제 실행했나 × 무엇을 다시 처리하나」 | `job_id × 처리 단위` — 「무엇을 배포하나 × 무엇을 처리하나」 |
| 단계 호출 | `submit(StepRequest) -> StepManifest` **동기 1회** | **제출 / 폴링 2단계** |
| 단계 간 전달 | 핸드오프 봉투 (`dagster` DB) | **DB 의 `status` 컬럼** |
| 검증 | 수직 슬라이스 테스트 | **1만 건 실측** |

둘을 칸칸이 대조했을 때 **첫 항목(실행 단위)이 정해지면 나머지의 절반이 자동으로 따라왔다.**
이 ADR 이 그 첫 항목과, 그것을 따라오는 것들을 정한다.

### 왜 인큐베이터 쪽인가

**우리 모델에는 외주의 1분~1시간을 담을 자리가 없다.** `submit()` 이 동기라서
단계 하나가 끝날 때까지 런이 실행 슬롯을 점유한다. 파일 10만 건 규모에서 이것은
동작하지 않는다 — 그리고 그 사실은 **1만 건 실측**으로 비로소 드러났다.

`run_id × partition` 은 「배치 재처리」의 축이다. 우리 요구는 그것이 아니라
**「이 배포 지시서에 든 파일들을 끝까지 보낸다」**였다.

## 결정

### 1. 실행 단위는 `job_id × component_id × run_id`  *(2026-08-21 개정)*

```
job                배포 지시서 — 「무엇을 만들어 어디로 보낼 것인가」   (오케스트레이터 소유)
 └ component_id    어느 컴포넌트의 일인가 — CONN · EXTR · DAGT · GVNC · PACK
     └ run_id      그 컴포넌트의 처리 단위 한 건. 상태를 갖는 것은 이것이다
```

**개정 이유 — 처리 단위가 컴포넌트마다 다르다.** 초판은 이 자리를 `file_id` 로 못 박았다.
그런데 파일 한 건이 단위인 것은 connector · extractor 뿐이고, domainAgent · governance ·
packager 는 **여러 파일 또는 파일 안의 블록**을 한 번에 처리한다. `file_id` 로 고정하면
그 셋은 자기 단위를 표현할 자리가 없어 「대표 파일 하나」를 골라 넣게 되고, 그 순간
상태가 어느 파일의 것인지 아무도 모르게 된다.

그래서 축을 `run_id` 로 **일반화**한다. 물리적 매핑키는 컴포넌트마다 다를 수 있고,
무엇을 묶었는지는 `run_level` 이 말한다.

| `run_level` | 뜻 | 쓰는 곳 |
|---|---|---|
| `1-file` | 파일 한 건 | connector · extractor |
| `n-file` | 파일 여러 건 | domainAgent · governance · packager |
| `block` | 파일 안의 특정 블록 | domainAgent |

**`run_level` 은 PK 로 쓰지 않는다.** 그것은 「이 run 이 무엇을 묶었는가」의 설명이지
식별자가 아니다. 식별자는 `run_id` 하나다.

`file_id` 는 사라지지 않는다 — **계보의 잎**으로 남는다 (`pipeline_file_event`).
`run_id` 는 「누가 언제 무엇을 처리했나」이고 `file_id` 는 「그 결과가 어느 파일에
닿았나」다. 둘은 축이 아니라 층이다.

Dagster 런 참조는 `dagster_run_ref` 로 **따로** 둔다 — 디버깅용이고, 계보의 축이 아니다.

`partition` 은 없앤다. run 이 곧 단위이므로 그 위에 재처리 축을 하나 더 둘 이유가 없다.

### 2. 단계 호출은 비동기 — 제출과 폴링을 나눈다

```
제출  POST /jobs         {job_id, component_id, run_id, run_level, input_uri, output_uri}
                         → {job_ref}
조회  POST /jobs/status  {job_refs: [… 최대 500]}
                         → {runs: [{job_ref, state, output_uri, component_version}]}
```

**`job_ref` 와 `job_id` 는 다른 것이다.** `job_id` 는 «우리» Job 의 번호이고,
`job_ref` 는 **컴포넌트가 발급한 작업번호**다. 이름을 같게 두면 외주가 우리 `job_id` 를
그대로 돌려줘도 계약을 지킨 것이 되고, 그러면 폴링이 자기가 낸 것을 되받는다.
오케스트레이터는 `job_ref` 를 **DB 에 저장한다** — 메모리에 들고 있으면 교체 후에
「모르는 번호」가 된다 (ADR 0011 §4).

**조회는 벌크, 제출은 건당.** 건당 조회는 규모를 못 버틴다 (10만 건 × 2분 주기 =
초당 800 요청). 상세는 `contracts/interface.md` §2.

이것이 ADR 0005 의 `StepDispatcherPort.submit(StepRequest) -> StepManifest` 를 대체한다.
포트가 감추던 「어디서 돌릴 것인가」는 ADR 0005 가 이미 「누가 담당하는가」로 바꿨고,
이 ADR 은 거기에 **「언제 끝나는가를 어떻게 아는가」**를 더한다.

### 3. 단계 간 전달은 DB 의 `status` — **봉투를 없앤다**

전이는 **두 층**이고, 둘은 같은 사실의 다른 해상도다.

**① run 한 행의 상태 — 3개** (`job_id × component_id × run_id`, CLAUDE.md 3장)

```
작업등록(SUBMITTED) → 작업중(RUNNING) → 작업완료(DONE)        (실패는 FAILED)
```

**② 파일 관점으로 접은 컨베이어 — 7개** (`pipeline_file`)

```
DISCOVERED → INGESTED → EXTRACT_SUBMITTED → EXTRACTED
           → ANALYZE_SUBMITTED → ANALYZED → DELIVERED      (실패는 FAILED)
```

②는 ①을 파일 관점에서 접은 것이다 — `EXTRACT_SUBMITTED` 는 「그 파일이 걸린
`component_id=EXTR` run 이 «작업등록»이다」의 다른 표현이다. **정본은 ①**이고,
②는 화면과 질의를 위한 파생이다. 어긋나면 ①이 옳다.

> **아직 안 정해진 것 — GVNC · PACK 의 자리.** ②의 `ANALYZED → DELIVERED` 화살표 하나에
> packager 의 봉인과 connector 의 outbound 배포가 같이 들어 있다. 컴포넌트가 다섯인데
> 컨베이어에 그 둘의 상태가 없다. **미정으로 명시해 둔다** — 채울 때는 ①을 건드리지 않고
> ②만 늘린다.

단계가 다음 단계에 값을 넘기지 않는다. **행 하나의 `status` 가 바뀌는 것이 곧 전이다.**

ADR 0007 의 봉투는 「자산 A 의 반환값을 자산 B 가 집어온다」를 위한 것이었다.
반환값이 없어지면 봉투도 없어진다. `handoff.py` · `io_manager.py` 를 지운다.

> ADR 0007 이 스스로 적은 근거 — 「같은 내용이 이미 저장돼 있다. 봉투는 그 사본이었다」 —
> 가 여기서 끝까지 간다. 사본이 아니라 **원본을 상태 컬럼 하나로 줄인다.**

선점은 `FOR UPDATE SKIP LOCKED` + **즉시 커밋**이고, 죽은 런의 선점은
`stale_claim_minutes`(설정 키) 만료로 회수한다. 별도 청소 작업을 두지 않는다.

### 4. `job` · `job_file` 은 **오케스트레이터가 소유한다**

Job 은 진행·완료·배포 상태를 갖는다. 그것을 아는 컴포넌트가 소유자다.
connector 는 「어떤 파일이 있나」(`connection` · `scan` · `spec`)까지이고,
「그중 무엇을 언제까지 보낼 것인가」는 오케스트레이터의 것이다.

따라서 화면의 **Job 생성·조회는 `ardp-app-api` 가 오케스트레이터로 중계한다.**

| 테이블 | 소유 |
|---|---|
| `connection` · `scan` · `spec` · `spec_file` | `ardp-connector` |
| `job` · `job_run` · `pipeline_file` · `pipeline_file_event` | `ardp-app-orchestrator` |

### 5. 파일 해시는 지우고, **팩 봉인은 남긴다**

`digest` 가 두 가지 다른 일에 쓰이고 있었다. 갈라서 결정한다.

| | 무엇 | 개수 | 결정 |
|---|---|---|---|
| (a) **처리 대상 파일의 해시** | `ArtifactRef.digest` · `spec_file.source_hash` | 파일 수만큼 (100만) | **지운다** |
| (b) **팩 자체의 봉인** | `DataPackManifest.sections{}` | 팩 하나당 1 | **남긴다** |

(a) 를 지우는 이유는 **비용이 실제 값보다 크기 때문**이다. 100만 건을 해싱하는데
그 값을 읽는 곳이 없었다. 인큐베이터가 먼저 지웠고 1만 건 실측에서 문제가 없었다.

**잃는 것을 명시한다 — 파일 내용의 변조·손상을 감지할 수단이 없어진다.**
재시도 안전성은 `job_id/file_id` 기준 경로가 대신한다 (같은 행이면 같은 키에 덮어쓴다).

(b) 를 남기는 이유는 **비용이 없고 그것이 제품이 파는 것이기 때문**이다.
팩을 받은 쪽이 우리에게 묻지 않고 「이게 그 팩인가」를 확인할 수 있어야 한다.

리니지의 역추적은 digest 대신 **`file_id` 로 잇는다** — `pipeline_file_event` 가
이미 그렇게 되어 있다. §1 이 말한 「`file_id` 는 축이 아니라 계보의 잎」이 이 자리다.

### 6. 리니지의 정본은 **우리 DB** — Dagster asset 은 「보는 창」이다

| | 정본 | 창 |
|---|---|---|
| 어디 | `ardp.pipeline_file_event` | Dagster asset |
| 단위 | **파일 하나** | **컴포넌트 하나** (파이프라인에 참여하는 5개: CONN · EXTR · DAGT · GVNC · PACK) |
| 개수 | 100만 | 7 |
| Dagster 를 지우면 | **남는다** | 사라진다 — 그래도 된다 |

파일 단위를 asset 으로 표현하려면 파일 하나 = 파티션 하나인데 **100만 파티션은
Dagster 가 못 버틴다.** UI 는 그보다 훨씬 앞서 무너진다.

더 근본적으로, 계보가 워크플로우 엔진의 이벤트 로그에 살면 **옛 규칙 3(오케스트레이터를
지워도 파이프라인이 선다)이 성립하지 않는다.** — 현행 규칙표에서는 내려갔지만(CLAUDE.md 2장)
설계 원칙으로는 살아 있다. 엔진을 지우는 순간 우리가 파는 것이 사라진다.

그래서 asset 은 **컴포넌트 단위**로 선언하고, materialization 의 metadata 에
`job_id` · 건수 · `component_version` · DB 로 가는 링크를 싣는다.
UI 에서 그래프를 보고 눌러서 DB 상세로 간다. **엔진은 창이지 금고가 아니다.**

## 무엇을 포기했는가

| 채택하지 않은 대안 | 왜 |
|---|---|
| **`run_id × partition` 을 유지하고 제출/폴링만 도입** | 파티션 축이 파일 상태와 겹쳐 「어느 것이 진짜 단위인가」가 코드마다 갈린다. 축을 둘 두면 계보 질의가 두 벌이 된다 |
| **봉투를 남기고 상태도 DB 에 둔다** | 같은 사실이 두 곳에 생긴다. 어긋나면 어느 쪽이 옳은지 실행해 봐야 안다 |
| **`job` 을 connector 가 소유** | connector 가 배포 완료 여부를 알아야 하고, 그러려면 파이프라인 전체를 알게 된다 |
| **digest 를 전부 남긴다** | 100만 건 해싱 비용을 읽는 곳 없이 계속 낸다 |
| **digest 를 전부 지운다** | 팩 봉인이 무의미해진다. 「구획 digest 로 봉인한다」가 `ardp-packager` 의 정의였다 |
| **리니지를 Dagster asset 에 둔다** | 규모가 안 맞고, 제품의 핵심 자산이 워크플로우 엔진에 묶인다 |

**잃는 것** — 「같은 파티션을 다시 처리한다」는 재처리 축. 필요해지면 Job 을 다시 만든다.

## 이 결정이 틀렸다면 무엇을 보고 아는가

- **`file_id` 가 다시 «단독» 실행 축으로 쓰이기 시작한다** — 파일이 단위가 아닌 세 컴포넌트가
  대표 파일 하나를 골라 넣고 있다는 뜻이다.
- **`run_level` 이 PK 나 조인 키로 쓰이기 시작한다** — 설명이 식별자로 승격된 것이다.
- **`job_ref` 와 `job_id` 가 같은 값으로 오간다** — 컴포넌트가 작업번호를 발급하지 않고 있다.
- **컴포넌트 응답에 산출물 «내용»이 실리기 시작한다** — 제출/폴링을 도입한 이유가
  사라진다. 대용량이 오케스트레이터 메모리를 지나간다.
- **단계가 다음 단계에 값을 넘기기 시작한다** — 봉투가 이름을 바꿔 돌아온 것이다.
- **`pipeline_file` 에 파일 내용 해시 컬럼이 다시 생긴다** — (a) 를 지운 근거를
  누군가 다시 검토했다는 뜻이므로, 그때는 이 ADR 을 고친다.
- **Dagster asset 이 파티션을 갖기 시작한다** — 창이 금고가 되려는 중이다.
- **`job` 테이블을 connector 가 읽는다** — 소유가 흐려졌다.

## 어떤 테스트가 이 결정을 집행하는가

| # | 규칙 | 테스트 | 상태 |
|---|---|---|---|
| 1 | 계약에 `partition` 축이 없고, 제출 payload 가 `component_id`·`run_id` 를 갖는다 | `tests/architecture/test_16_execution_unit.py` | **없다** |
| 2 | 오케스트레이터에 봉투·IOManager 가 없다 | `tests/architecture/test_09_orchestrator_thinness.py` 확장 | **없다** |
| 3 | 제출이 완료를 기다리지 않는다 (응답에 `job_id` 만) | `tests/unit/test_component_client.py` | **없다** |
| 4 | 전이가 `status` 조건부 UPDATE 로만 일어난다 | `tests/contract/test_state_machine.py` | **없다** |
| 5 | 계약·DB 어디에도 파일 내용 해시가 없다 | `tests/architecture/test_16_execution_unit.py` | **없다** |
| 9 | `run_level` 이 PK·FK·조인 키로 쓰이지 않는다 | `tests/architecture/test_16_execution_unit.py` | **없다** |
| 6 | 팩 manifest 는 구획 digest 를 **갖는다** | `tests/unit/test_datapack_manifest.py` | ✅ 있음 (유지) |
| 7 | Dagster asset 이 파티션을 갖지 않는다 | `tests/architecture/test_09_orchestrator_thinness.py` 확장 | **없다** |
| 8 | `job` 테이블을 오케스트레이터 밖에서 읽지 않는다 | `tests/architecture/test_06_module_independence.py` 확장 | **없다** |

**6번 하나만 있다.** 승격(1~8단계)에서 나머지를 같이 만든다.
