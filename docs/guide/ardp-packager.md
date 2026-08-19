# `ardp-packager` (:8104) — 개발 가이드

> 만들기 «전»에 정한 것. 사실은 [`../components/ardp-packager/`](../components/ardp-packager/),
> 차이는 [`drift.md`](../components/ardp-packager/drift.md).

## 1. 맡는 것

**AIReadyDataPack 을 봉인한다.** 번들을 오브젝트 스토리지에 놓는 데서 끝난다.

**배포는 여기가 하지 않는다** — ADR 0014 §2 로 목적지 전송이 `ardp-connector` 로
갔다. connection 을 소유하지 않은 컴포넌트가 거기 쓰려면 형제 DB 공유나 import 가
필요하고, 둘 다 대전제 위반이다.

### 경계

| 여기가 한다 | 여기가 안 한다 |
|---|---|
| 번들 tar + `manifest.json` 봉인 | 목적지 전송 (connector) |
| 구획 digest 계산 | 배리어 판정 — 「Job 이 전부 끝났나」 (orchestrator) |
| provenance · lineage · execution · governance 를 **같이** 봉인 | 파일 내용 해시 |

## 2. 규칙이 여기서 뜻하는 것

| 규칙 | 여기서는 |
|---|---|
| **2** — 설정은 `.env` 하나 | 버킷·경로는 `.env`. 위치는 **완전한 URI 로 저장**하고 설정으로 조립하지 않는다 |
| **4** — 형제 import 금지 | connector 의 목적지 어댑터를 import 하지 않는다 |
| **11** — `doctor` 진입점 | 스토리지에 실제로 쓸 수 있는지 |
| **12** — 교체해도 제품은 선다 | 무상태 · 같은 `output_uri` 에 두 번 써도 안전 |

## 3. ADR 이 요구하는 것

### ADR 0012 §5 — **(a)와 (b)를 헷갈리지 않는다**

| | 무엇 | 결정 |
|---|---|---|
| (a) | 처리 대상 **파일의 해시** | **지운다.** 100만 건 해싱 비용을 읽는 곳 없이 냈다 |
| (b) | **팩 자체의 봉인** — `DataPackManifest.sections` | **남긴다.** 팩 하나당 한 번이라 비용이 없고, 받은 쪽이 우리에게 묻지 않고 확인할 수 있어야 한다 |

**(b)가 이 컴포넌트의 정의다.** 「구획 digest 로 팩을 봉인한다」를 잃으면
이 컴포넌트가 무엇인지가 사라진다.

리니지 역추적은 digest 가 아니라 **`file_id`** 로 잇는다 (`LineageEdge` 재작성).

### ADR 0014 §2 — 배포는 넘긴다

```
packager  ──▶ s3://ardp/job/{job_id}/bundle.tar.gz     ← 만들고 놓는다. 여기까지
connector ──▶ outbound connection                       ← 집어서 보낸다
```

### ADR 0012 §4 — 배리어는 받는 쪽이다

「Job 의 파일이 전부 끝났나」는 오케스트레이터가 판정한다.
여기는 **「이 목록을 묶어라」만 받는다.**

### ADR 0013 — 판정을 받는다

봉인 전에 `POST /governance/decide`. 판정 결과가 팩의 governance 구획에 들어간다.
**나중에 붙이는 계보는 계보가 아니다** — 봉인하는 순간 같이 넣는다.

### ADR 0011 — 교체를 견딘다

무상태 · 같은 `job_id` 면 같은 자리에 덮어쓴다 (`bundle_uri` 가 결정론적) ·
`replicaCount ≥ 2`.

## 4. 만들 때 순서

1. `pyproject.toml` 에 `fastapi` · `uvicorn` + `[project.scripts]`.
2. `publish()` **제거** → connector 로 (ADR 0014 §2).
3. 계약 교체 — `ArtifactRef`·`OperationManifest` 의존을 새 계약으로.
   **`sections` 의 구획 digest 는 남긴다.**
4. `LineageEdge` 를 `file_id` 기반으로 재작성.
5. `POST /packager/pack` · `POST /jobs` · `/jobs/status` · `GET /health`.
6. `serve` 명령 + `.env.example` 에 `ARDP_PACKAGER_URL`/`_PORT`.
7. `make doctor && make check`.

## 5. 하면 안 되는 것

- **목적지 접속 정보를 읽는다** — connection 은 connector 의 것이다.
- **구획 digest 를 지운다** — (b)는 남긴다. (a)와 헷갈리지 않는다.
- **계보를 나중에 붙인다** — 봉인하는 순간 같이 넣는다.
- **부분 성공을 성공으로 보고한다** — 실패한 파일은 사유를 manifest 에 적는다.
- **응답에 데이터를 싣는다** — 주소만 돌려준다.

## 6. 완료 판정

| 무엇이 초록이면 | |
|---|---|
| `tests/unit/test_datapack_manifest.py` | **구획 digest 가 있다** (ADR 0012 §5(b)) |
| `tests/architecture/test_13_component_entrypoints.py` | 서비스로 뜬다 |
| 아키텍처 테스트 — packager 가 목적지 어댑터를 import 하지 않는다 | ADR 0014 |
| 계약·DB 어디에도 **파일 내용 해시가 없다** | ADR 0012 §5(a) |
| `python -m ardp.packager doctor` | 자기 환경에서 선다 |

> **미정 — `lineage.json` 과 팩 봉인 구조를 통일할지.** 팩이 파는 것이므로
> 봉인 구조 쪽이 유력하나, `lineage.json` 은 실측으로 검증됐다.
