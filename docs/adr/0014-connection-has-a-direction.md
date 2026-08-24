# ADR 0014 — connection 은 방향을 갖는다: source 와 destination 은 같은 것이다

- 상태: 채택 (Accepted)
- 날짜: 2026-08-19
- 전제: ADR 0008 (DataConnector — 제어면과 데이터면) · ADR 0012 (실행 단위)

## 맥락

인큐베이터에는 바깥과 파일을 주고받는 어댑터가 **두 벌** 있었다.

```
adapters/sources.py       (114줄)  원천에서 «받는다»
adapters/destinations.py  ( 92줄)  목적지로 «보낸다»
```

그리고 `backend/ardp-connector` 에는 세 번째가 있다 —
`adapters/filesystem.py`(152줄). `docs/incubator-mapping.md` E절이 이것을
**⚡ 역할 중복**으로 표시했다.

세 벌을 합치려고 보니 더 근본적인 사실이 드러났다.

> **FTP 에서 받는 것과 FTP 로 보내는 것은 같은 드라이버의 두 방향이다.**
> 접속 정보 · 인증 · 경로 규칙 · 실패 처리가 전부 같다. 다른 것은 화살표뿐이다.

## 결정

### 1. `connection` 하나에 방향을 둔다

```
connection
  ├ direction: inbound   ← 원천 (예전의 source)
  └ direction: outbound  ← 목적지 (예전의 destination)
```

`source` 와 `destination` 이라는 **두 개의 1급 개념을 없앤다.** 맺어진 연결이 하나 있고,
그 위를 데이터가 어느 쪽으로 흐르는지가 다를 뿐이다.

드라이버도 한 벌이다 — `filesystem` · `ftp` · `s3` · `postgres` 어댑터가 각각
`read()` 와 `write()` 를 갖는다.
(`postgres` 는 2026-08-24 추가. **`write()` 의 뜻이 아직 안 정해졌다** —
`contracts/interface.md` §4 「`postgres` 에서 아직 안 정한 것」 참고. 방향 전용 드라이버를
두기로 한다면 그것은 이 절의 예외이므로 여기에 적는다.) 방향마다 클래스를 나누면 접속·인증 코드가 두 벌이 되고,
그중 한쪽만 고쳐지는 사고가 난다.

#### 합쳐지는 것은 «접속»이고, 그 위에 매다는 것은 방향마다 다르다

**`scan` · `spec` · `spec_file` 은 `inbound` 에만 매달린다.**
`outbound` connection 은 ERD 의 **잎**이다 — 자식 행이 없다.

```
connection(inbound)  ─┬─ scan ─ spec ─ spec_file      「무엇이 있고, 그중 무엇을 가져올까」
connection(outbound) ─┴─ (없음)                        「여기로 보낸다」 — 그것으로 끝
```

| 왜 | |
|---|---|
| **`scan` 이 없다** | 스캔은 「원천에 무엇이 있나」다. 목적지에 무엇이 있는지는 우리 관심이 아니다 — 우리는 거기에 **쓰는** 것이지 **고르는** 것이 아니다 |
| **`spec` 이 없다** | 「무엇을 보낼 것인가」는 **`job` 이 정한다**. 그것을 connection 밑에 또 두면 배포 대상의 정본이 둘이 되고, [ADR 0012 §4](0012-execution-unit-job-file.md) 가 오케스트레이터에 준 소유를 connector 가 되가져온다 |

**이것은 §1 의 「방향을 합친다」와 어긋나지 않는다.** 합친 것은 접속·인증·드라이버이고,
그것이 두 벌이 되는 것이 원래 문제였다. 하위 구조는 애초에 한쪽에만 있었다.

**그리고 이것은 「드라이버 밖의 `direction` 분기」도 아니다.** `outbound` 에는 스캔을
«다르게 하는» 것이 아니라 **아예 없다.** 스캔 API 가 `outbound` connection 을 받으면
분기하지 않고 **거절한다**(`422`) — 담당이 없으면 멈춘다.

### 2. **배포는 `ardp-packager` 가 아니라 `ardp-connector` 가 한다**

이것이 §1 에서 «따라 나오는» 결정이고, 앞선 계획을 실제로 바꾼 부분이다.

connection 을 connector 가 소유하는데 packager 가 거기에 쓰려면 형제의 DB 를
공유하거나 형제를 import 해야 한다. 둘 다 대전제 위반이다.

그래서 인큐베이터의 `stages/finalize.py`(201줄)가 **둘로 갈린다.**

| 무엇 | 어디 | 왜 |
|---|---|---|
| 번들 tar 만들기 · `manifest.json` 봉인 | `ardp-packager` | 봉인이 packager 의 정의다 (ADR 0012 §5(b)) |
| 목적지로 내보내기 | **`ardp-connector`** | 바깥과 파일을 주고받는 컴포넌트 |

```
packager  ──▶ s3://ardp/job/{job_id}/bundle.tar.gz     ← 만들고 놓는다
connector ──▶ outbound connection                       ← 집어서 보낸다
```

**`ardp-connector` 의 뜻이 「수집」에서 「바깥과의 접점」으로 넓어진다.**
이름이 이미 그 뜻이었다 — 좁게 쓰고 있었을 뿐이다.

### 3. 인큐베이터의 커넥터 스키마는 버린다

`docs/incubator-mapping.md` G절이 **가장 늦게 드러난 사실**로 기록한 것 —
인큐베이터는 「Data Connector 소유 테이블을 읽기만 한다」고 적었는데
**그 테이블들이 우리 커넥터에 없었다.** 두 모듈이 같은 이름의 다른 DB 를 가정하고 있었다.

| 버린다 (인큐베이터) | 남긴다 (`ardp-connector`) |
|---|---|
| `ardp.source_connection` (`connection_id bigserial`) | `connection` (`id text`) **+ `direction` 컬럼** |
| `ardp.source_scan` | `scan` |
| `ardp.source_scan_file` | `spec_file` |
| — | `spec` — 스캔과 파일 사이의 «확정된 정의». 인큐베이터에 없던 개념이고, 남긴다 |

**셋 다 `inbound` 전용이다** (§1 「합쳐지는 것은 접속이고…」). `outbound` connection 은
이 셋 중 어느 것도 갖지 않는다.

`spec_file.source_hash` 는 **삭제한다** (ADR 0012 §5(a)).

## 무엇을 포기했는가

| 채택하지 않은 대안 | 왜 |
|---|---|
| **source 와 destination 을 별개 테이블로** | 접속 정보·인증·실패 처리가 두 벌이 된다. 같은 FTP 서버를 양방향으로 쓸 때 두 번 등록해야 한다 |
| **packager 가 배포까지 한다** | connection 을 소유하지 않은 컴포넌트가 그것을 쓰려면 형제 DB 공유 또는 import — 대전제 위반 |
| **배포 전용 컴포넌트를 새로 만든다** | connector 와 하는 일이 같다. 컴포넌트가 늘면 `.env` · 담당표 · `ardp-app-api` 중계표가 다 늘어난다 |
| **인큐베이터 스키마를 채택** | `spec` 개념이 없고, 우리 커넥터가 이미 그것 위에 화면을 갖고 있다 |

**잃는 것** — connector 가 파이프라인의 처음과 끝 양쪽에 등장한다.
「수집 컴포넌트」라는 단순한 그림이 「바깥과의 접점」으로 바뀌고,
`doctor` 가 확인할 것이 늘어난다 (inbound 루트 + outbound 목적지).

## 이 결정이 틀렸다면 무엇을 보고 아는가

- **`direction` 으로 분기하는 `if` 가 드라이버 «밖»에 생긴다** — 방향을 합친 값이
  사라진다. 분기는 드라이버 안의 `read()`/`write()` 로 끝나야 한다.
- **`destination` 이라는 이름의 테이블·모델이 다시 생긴다** — 개념이 둘로 돌아갔다.
- **`outbound` connection 에 `scan` · `spec` 행이 생긴다** — 「무엇을 보낼 것인가」의 정본이
  `job` 말고 하나 더 생긴 것이다. 그 둘이 어긋나면 배포 결과를 열어 봐야 안다.
- **연결 테스트가 방향에 상관없이 «읽기»만 본다** — 읽기 전용 계정으로 등록한
  `outbound` 가 등록 시에는 초록이고 **배포 당일에 죽는다.** 조용한 실패다.
- **packager 가 목적지 접속 정보를 읽는다** — 소유가 흐려졌다.
- **connector 의 `doctor` 가 outbound 를 확인하지 않는다** — 배포 경로가
  「있다고 믿는 것」으로 남는다. 그것은 배포 당일에 드러난다.

## 어떤 테스트가 이 결정을 집행하는가

| 규칙 | 테스트 | 상태 |
|---|---|---|
| `connection` 에 `direction` 이 있고 값이 둘뿐이다 | `tests/contract/test_connection_store.py` | **없다** |
| 드라이버 하나가 `read()` 와 `write()` 를 **둘 다** 갖는다 | `tests/unit/test_connection_drivers.py` | **없다** |
| `direction` 분기가 드라이버 밖에 없다 | `tests/architecture/test_17_connection.py` | **없다** |
| `outbound` connection 에 `scan`·`spec` 행이 생기지 않는다 | `tests/contract/test_connection_store.py` | **없다** |
| 연결 테스트가 `inbound` 는 읽기, `outbound` 는 **쓰기**를 확인한다 | `tests/unit/test_connection_drivers.py` | **없다** |
| packager 가 목적지 어댑터·접속 정보를 import 하지 않는다 | `tests/architecture/test_06_module_independence.py` 확장 | **없다** |
| connector 의 `doctor` 가 inbound·outbound 를 **각각** 표시한다 | `tests/architecture/test_13_component_entrypoints.py` 확장 | **없다** |

**전부 없다.** 승격 3단계(connector)·4단계(packager)에서 같이 만든다.
