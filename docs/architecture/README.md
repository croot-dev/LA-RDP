# docs/architecture — 아키텍처를 읽는 법

그림을 손으로 그리지 않는다. 여기 `.c4` 파일이 모델이고 그림은 모델에서 뽑는다.
그리고 **모델의 사실은 코드에서 나온다.** 컴포넌트 · 포트 · API · 관계 · 배포는
`tools/arch_from_code.py` 가 코드와 설정을 읽어 `generated/` 에 쓰고, 사람은 «뜻»
(이 컴포넌트가 무엇을 위해 있나 · 누구 것인가)만 `meaning.toml` 에 적는다.
코드가 바뀌었는데 생성물을 다시 안 만들면 `make check` 가 그 파일 이름을 대며 깨진다.

```
코드 · 설정  ──(tools/arch_from_code.py)──▶  generated/*.c4 · api.md  ──┐
meaning.toml  뜻(설명 · 소유)  ──────────────────────────────────────────┼──▶  LikeC4  ──▶  그림 · 사이트
model.c4 · relations.c4  코드에 없는 것(사람 · 해석이 필요한 관계)  ────┘
```

## 5분 안에 읽기

| 알고 싶은 것 | 볼 곳 |
|---|---|
| 선 · 상자의 뜻 | view **legend** — 파랑 실선 gateway · 초록 실선 execute · 초록 점선 callback · 회색 점선 reads · 회색 점점선 owns · 주황 점선 decision |
| 전체가 어떻게 생겼나 | `make arch-dev` → view **index**, **containers** |
| 화면이 어느 백엔드를 어떻게 부르나 | view **containers** 의 파란 화살표 (`gateway`) · `generated/gateway.c4` |
| 실행이 어느 순서로 어느 컴포넌트를 지나나 | view **orchestrator** 의 초록 화살표 (`execute` · `callback`) · `generated/pipeline.c4` |
| 어떤 HTTP API 가 «지금» 있나 | [`generated/api.md`](generated/api.md) |
| 어느 표가 누구 것인가 | `generated/ownership.c4` |
| 개발서버에 무엇이 떠 있고 무엇이 예정인가 | deployment view **dev** · `generated/deployment.c4` |
| 판정(거버넌스)은 어디로 흐르나 | view **governance** |
| 이 컴포넌트는 왜 있나, 누구 것인가 | `meaning.toml` |

## 상자의 뜻 — 색은 «소유», 테두리 · 흐림은 «현실»

헷갈리기 쉬운 곳이라 따로 적는다. 상자 하나에 두 축이 겹친다. view **legend** 가 이것을 그림으로 보인다.

| 축 | 상태 | 그림 | 생성기가 보는 사실 | 뜻 |
|---|---|---|---|---|
| 소유 | `#ours` | 파란 상자 | `meaning.toml` 의 owner | 우리 코드 |
| 소유 | `#outsourced` | 청록 상자 | 〃 | 외주 — 코드를 우리가 안 고친다. 계약(`contracts/interface.md`)으로만 만난다 |
| 현실 | (없음) | 실선 테두리 · 제 색 | compose 에 서비스가 있고 `.env` 의 URL 이 그것을 가리킨다 | **떠 있고 진짜가 받는다** |
| 현실 | `#notRunning` | 점선 테두리 | 라우트는 있는데 compose 에 없다 | **코드는 있는데 안 떠 있다** — 부를 수는 있지만 프로세스가 없다 |
| 현실 | `#stubbed` | 주황 상자 | `.env` 의 `ARDP_<이름>_URL` 이 `[stub].ports`(fake_processor :9101)를 가리킨다 | **대역이 받는다** — 호출은 가는데 «진짜»가 받지 않는다. 안 떠 있음과 겹칠 수 있다 |
| 현실 | `#missing` | 회색 · 테두리 없음 · 흐림 | 라우트 0 · compose 없음 | **HTTP 표면이 없다** — 라이브러리거나 계약만. 「연결이 안 됐다」가 아니라 「부를 것이 없다」 |

「떠 있는데 연결이 안 됐다」는 위 넷 중 어디에도 없다 — 그것은 상자가 아니라 **선**의 문제다.
governance 가 그 예다: 떠 있고(실선 · 파랑) app-api 가 중계도 하지만(파랑 실선), 판정을 보내야 할
넷이 아직 아무도 안 보낸다 — 그래서 `decision` 이 주황 **점선**이다. 선이 점선이면 「계약은 있는데
코드가 아직 안 부른다」이고, 상자가 흐리면 「부를 표면 자체가 없다」다.

지금(2026-09-14) 개발서버의 현실은 이렇다 — extractor 는 «안 떠 있음 + 대역», domain-agent 와
packager 는 «표면 없음 + 대역». 셋 다 `.env` 가 `:9101` 의 fake_processor 를 가리키고, 진짜가 서면
`.env` 한 줄이 바뀌면서 주황이 사라진다.

화살표의 종류가 곧 계약의 종류다.

| 관계 | 뜻 | 원천 |
|---|---|---|
| `gateway` | app-api 가 중계한다. `.env` 의 `ARDP_<이름>_URL` 한 줄이 교체 지점 | `gateway/config.py` 라우팅표 |
| `execute` | 오케스트레이터가 `POST /{module}/execute` 로 일을 보내고 202 에 끊는다 | `stages/table.py` 의 `PIPELINE` |
| `callback` | 컨테이너가 `POST /callback/{run_id}?a=&t=` 로 끝을 알린다 | 같은 표 |
| `reads` | HTTP 나 SQL 로 «읽기만» 한다 | health 는 표에서, 등록 조인은 사람이 |
| `owns` | 이 접두사의 표는 내 것이다 | `backend/*/schema` 의 CREATE TABLE |
| `decision` | 판정 요청 — 일의 «조건»이지 단계가 아니다 | 사람 (`relations.c4`) |

## 파일 — 무엇이 생성되고 무엇을 손으로 쓰나

| 파일 | 누가 쓰나 | 무엇 |
|---|---|---|
| `spec.c4` | 사람 | 어휘 — 요소 종류 · 태그 · 관계 종류. 새 종류의 화살표가 필요할 때만 |
| `meaning.toml` | **사람** | 컴포넌트의 설명 · 소유 · 모델 id · 표 접두사 · 프로세스 · compose 예외. **사실은 여기 적지 않는다** |
| `model.c4` | 사람 | 코드에 없는 요소 — 사용자 |
| `relations.c4` | 사람 | 코드를 «해석»해야 보이는 관계 — 오케스트레이터 두 프로세스의 DB 결합 · 스토리지 사용 · 거버넌스 방향 |
| `views.c4` | 사람 | 그림 — 무엇을 «골라» 보일지만. group 이 자리를 잡는다(화면 경로 → 실행 → 우리 → 외주 → 상태). 요소를 다시 적지 않는다 |
| `legend.c4` | 사람 | 범례 — 선의 색 · 모양과 상자의 뜻을 view **legend** 한 장으로. 관계에 kind 를 붙이지 않는다(test_20 이 kind 로 센다) |
| `generated/components.c4` | 생성 | 요소 · 기술 · 포트 · 태그 · 메타데이터(원천 경로 · 설정 키 · 라우트 수 · compose 서비스) |
| `generated/gateway.c4` | 생성 | 화면 경로 — 라우팅표 × `ARDP_*_PREFIX` |
| `generated/pipeline.c4` | 생성 | 실행 경로 — `execute` · `callback` · `health` |
| `generated/ownership.c4` | 생성 | 표 소유 — DDL 의 CREATE TABLE 수 |
| `generated/deployment.c4` | 생성 | 개발서버 — compose 서비스 = 인스턴스, `.env` 만 가리키는 것 = 예정 |
| `generated/api.md` | 생성 | HTTP 표면 목차 — 라우트 데코레이터를 센 것 |

`generated/` 는 **커밋한다.** 생성물이지만 코드 리뷰에서 「이 변경이 그림을 어떻게 바꾸나」가
diff 로 보여야 하고, Node 없는 곳에서도 검사가 돌아야 한다. `.export/`(JSON · 사이트 · PNG)만
커밋하지 않는다.

## 무엇을 바꿨을 때 무엇을 하나

| 바꾼 것 | 할 일 |
|---|---|
| 컴포넌트를 늘렸다 (`COMPONENT_NAMES` · `backend/<이름>/`) | `meaning.toml` 에 `[elements."<이름>"]` 을 적는다 (id · owner · description). 없으면 생성기가 멈춘다 |
| 라우트를 열거나 닫았다 | 아무것도. `make arch-gen` 이 `api.md` 와 태그를 다시 쓴다 |
| 파이프라인 표를 바꿨다 | 아무것도. `generated/pipeline.c4` 가 따라온다 |
| compose 에 서비스를 넣고 뺐다 | 아무것도. 서비스 이름이 「컴포넌트 이름 - `ardp-`」와 다르면 `meaning.toml` 의 `[compose.services]` 에 짝을 적는다 |
| `.env.example` 의 주소 · 프리픽스를 바꿨다 | 아무것도 |
| 표(DDL)를 늘렸다 | 아무것도. `owns` 의 수가 바뀐다 |
| 코드에 없는 관계를 알게 됐다 (예: S3 를 쓰기 시작) | `relations.c4` 에 적는다. 생성기에 «해석»을 넣지 않는다 |
| 어떤 것이든 | `make arch-gen` 을 돌리고 `generated/` 의 diff 를 «읽고» 커밋한다 |

## 명령

```bash
make arch-gen     # 코드 → generated/  (표준 라이브러리만. 1초)
make arch-check   # 생성물이 코드와 같은가 — CI 와 test_20 이 이것을 본다
make arch-model   # 생성 → LikeC4 검증 → .export/model.json (Node 필요)
make arch-dev     # http://<서버>:5173 — 저장하면 바로 바뀐다
make arch-site    # 정적 사이트 → .export/site
make arch-png     # PNG → .export/png (한 번: pnpm dlx playwright@1.60.0 install chromium)
```

VS Code 라면 확장 `likec4.likec4-vscode` 로 `.c4` 옆에 그림이 뜬다.

## 검사 — `tests/architecture/test_20_architecture_model.py`

| # | 무엇을 | Node |
|---|---|---|
| ⓪ | `generated/` 가 지금 코드로 다시 생성한 것과 같은가 | 불필요 |
| ① | 라우팅표 ↔ `gateway` 관계 | `.export/model.json` 필요 (없으면 skip) |
| ② | 파이프라인 표 ↔ `execute` 관계, `execute` 를 받는 것은 `callback` 을 낸다 | 〃 |
| ③ | compose 서비스 ↔ 배포 인스턴스, `#missing` 이 떠 있다고 그려져 있지 않은가 | 〃 |

①~③ 은 생성기가 «틀렸을 때» 잡는 그물이다. 생성기가 표를 잘못 읽으면 ⓪ 은 초록이고
①~③ 이 빨갛다.

## 생성기의 가정 — 틀리면 그림이 자신 있게 틀린다

`tools/arch_from_code.py` 머리에 전부 적혀 있다. 요지는 넷이다.

- HTTP 표면은 `@app.get(…)` · `@router.post(…)` 데코레이터로 센다. 같은 파일의 `APIRouter(prefix=)` 만 앞에 붙인다.
- 「표면이 없다」= 데코레이터 0개이고 compose 에도 없다. 「안 떠 있다」= 표면은 있는데 compose 에 없다.
- compose 서비스 이름은 「컴포넌트 이름에서 `ardp-` 를 뗀 것」이다. 예외는 `meaning.toml` 이 말한다.
- 표 소유는 `CREATE TABLE ardp.<이름>` 을 센다. 접두사(`orc_` 등)는 `meaning.toml` 이 말한다.

## 남은 결정

- `pnpm dlx likec4@1.59.3` 로 고정해 부른다. 락파일이 없다. 자주 쓰게 되면 한 곳에 넣는다.
- 시퀀스 · 상태 기계는 여기 없다. `docs/architecture.md` 의 mermaid 로 남는다 — LikeC4 는 구조, mermaid 는 흐름.
- Gitea 는 `.c4` 를 그리지 못한다. PNG 를 커밋할지 사이트를 띄울지 **미정**.
- CI 에 Node 를 넣을지 **미정** — 넣기 전까지 ①~③ 은 로컬에서만 돈다. ⓪ 은 어디서나 돈다.
