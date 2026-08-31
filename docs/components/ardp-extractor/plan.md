# `ardp-extractor` (:8101) — 작업계획서

> **작업지시서** — [`docs/guide/ardp-extractor.md`](../../guide/ardp-extractor.md)
> **계약** — [`contracts/interface.md`](../../../contracts/interface.md) §2.2 · §6 (`EX-IF-001` · `EX-IF-002`)
> **근거** — ADR 0015(폐기됨)
> **결과** — [`result.md`](result.md)

**이 컴포넌트에 계획서가 생긴 것은 이번이 처음이다.** 지금까지 없었던 이유는
[`result.md`](result.md) 의 E-1 이 말한 대로 **컨테이너가 존재하지 않아서**였다.
2026-08-25 에 그것이 바뀌었다 — 파이프라인 본체가 `backend/ardp-extractor/` 로 들어왔다.

---

## 지금 서 있는 자리

| | 있는 것 | 없는 것 |
|---|---|---|
| 파이프라인 | `src/pipeline/**` 2,461줄 — PDF·Office·XBRL 파싱, PP-OCRv5 ONNX, 레이아웃·표 인식, 청킹 | **벡터(임베딩)** |
| 진입점 | `python -m pipeline.cli parse …` — **CLI 뿐** | **HTTP 표면** · `doctor` · `demo` |
| 산출물 | `document.json` · `document.md` · `chunks.jsonl` · `validation.json` · `assets/*` — 로컬 디렉터리에 | 스토리지에 쓰는 길 |
| 패키징 | 자기 `pyproject.toml` · 자기 `uv.lock` · 모델 파일 동봉 | `Dockerfile` · compose 자리 |

**손으로 돌리면 이미 동작한다** — `data/output/2146252-113062ebe8b5/` 가 그 증거다.
**없는 것은 「남이 시킬 수 있는 길」뿐이다.**

---

## 무엇을 만들고 무엇을 안 만드나 — **경계가 이 계획의 전부다**

```
backend/ardp-extractor/
├── src/pipeline/**          ← 받은 것. «한 줄도 고치지 않는다»
│   └── service/             ← 우리가 만드는 것. 이 폴더가 전부다
├── pyproject.toml           ← 의존성 넷을 «더하기만» 한다
└── Dockerfile               ← 새로
```

| 정한 것 | 왜 |
|---|---|
| **본체를 고치지 않는다** | 받은 것이다. 고치면 다음 판을 받을 때 병합이 된다. 고쳐야 할 것이 보이면 어댑터에서 감싸거나 `result.md` 에 적는다 |
| **워크스페이스 밖에 둔다** | `onnxruntime` · `opencv` · `rapid-*` 가 루트 `.venv` 로 새면 검사용 환경이 500MB 는다. `uv.lock` 이 따로인 것도 그래서 유지한다 (규칙과 어긋나는 지점 — `result.md` 에 적는다) |
| **`ardp.*` 를 import 하지 않는다** | `ardp.core` 도 아니다. 이 컨테이너는 워크스페이스 밖이라 그것을 설치할 수 없고, **설치할 수 있어야 할 이유도 없다** |
| **테스트는 이 폴더의 `tests/` 에** | 루트 `tests/unit/` 에 두면 루트 `.venv` 가 이 의존성을 갖게 된다 |

---

## 순서

```
EXTR-01  service/app.py · settings.py · version.py    /health · /execute → 202
EXTR-02  service/runner.py                            큐 · 워커 · 429
EXTR-03  service/storage.py                           GET 받아오기 · PUT 올리기
EXTR-04  service/callback.py                          결과 알리기 · 재시도
EXTR-05  Dockerfile · compose · __main__ (doctor/demo)
```

**`EXTR-01`~`04` 는 오케스트레이터와 독립이다.** 계약(interface.md 0.5)만 있으면
그쪽이 하나도 안 되어 있어도 `tools/fake_callback.py` 로 끝까지 확인할 수 있다.

---

## EXTR-01 · `pipeline/service/` — 표면 · `EX-IF-001` · `EX-IF-002`

| | |
|---|---|
| `app.py` | FastAPI 앱. `GET /health` · `POST /execute` **둘뿐** |
| `settings.py` | `pydantic-settings`, `env_prefix="ARDP_"`, 루트 `.env`. 읽는 키는 **`ARDP_EXTRACTOR_PORT` · `ARDP_EXTRACTOR_CONCURRENCY` · `ARDP_LOG_LEVEL` 셋** |
| `version.py` | `component_version` 의 출처. `importlib.metadata` 로 패키지 버전을 읽고, 모델 판(`PP-OCRv5-ko`)은 상수 |

**`POST /execute` 는 세 가지만 한다** — 본문 검증 · 큐에 넣기 · 202 돌려주기.
**처리를 기다리지 않는다.** 그것이 이 계약의 전부다.

| 정한 것 | 왜 |
|---|---|
| **스토리지 설정을 «읽지 않는다»** | `input_uri`·`output_uri` 가 완전한 HTTP URL 로 오기 때문이다. 엔드포인트를 설정에서 조립하면 「우리가 준 자리」와 「컨테이너가 계산한 자리」가 갈릴 수 있다 |
| 본문 검증에서 **`http(s)` 아닌 스킴은 400** | `s3://` 를 받기 시작하면 그때부터 SDK 와 자격증명이 필요해진다. 계약이 조용히 넓어지는 것을 여기서 막는다 |
| `output_uri` 가 **슬래시로 안 끝나면 400** | 프리픽스여야 한다. 파일 하나로 오해하면 산출물이 한 장만 남는다 |

## EXTR-02 · `service/runner.py` — 큐와 백프레셔

- `asyncio.Queue(maxsize=…)` + 워커 N (기본 **1**). OCR 은 CPU 를 포화시키므로
  한 컨테이너 안에서 늘리는 것보다 **레플리카를 늘리는 것**이 맞다.
- **큐가 차면 429 + `Retry-After`.** 우리 오케스트레이터의 `budget()` 계산이 틀렸을 때의 안전망이다.
- 실제 파싱은 **스레드풀에서** 돈다 — `DocumentPipeline` 은 동기 CPU 작업이라
  이벤트 루프에서 직접 돌리면 그 사이 `/health` 도 안 나간다.

## EXTR-03 · `service/storage.py` — `httpx` 뿐

```python
fetch(url) -> Path          # GET, 임시 디렉터리에 저장
put(prefix, local_dir)      # 디렉터리를 통째로 프리픽스 밑에 (상대경로 유지)
```

| 정한 것 | 왜 |
|---|---|
| **boto3 를 쓰지 않는다** | 자격증명이 없다. 있을 이유도 없다 (지시서 §5) |
| 임시 디렉터리는 **작업이 끝나면 지운다** | 안 지우면 컨테이너 디스크가 조용히 찬다 |
| `assets/page_0001_img_001.png` 의 **상대경로를 유지**한다 | `document.json` 이 그 경로로 자기 그림을 가리킨다. 평평하게 올리면 링크가 끊긴다 |
| **filer 가 `PUT` 을 받는지 3.68 에서 확인한다** | 안 되면 multipart `POST` 로 내리고, **어느 쪽인지 계약(`interface.md` §6)에 적는다.** 추측해서 한쪽만 적어 두면 다음 사람이 그것을 사실로 읽는다 |

## EXTR-04 · `service/callback.py` — 알리기

```python
POST {callback_url}
{ "success": bool, "output_uri": "{프리픽스}document.json",
  "component_version": "…", "model_version": "PP-OCRv5-ko", "error": null }
```

| 정한 것 | 왜 |
|---|---|
| **4xx 면 즉시 포기** | 우리가 그 run 을 이미 닫았다는 뜻이다. 계속 두드리면 로그만 는다 |
| **5xx·무응답은 3회** (1s · 5s · 25s) | 「잠깐 끊겼다」를 위한 것이다. 「오케스트레이터가 오래 죽어 있었다」는 그쪽 스윕이 처리한다 |
| **부분 성공은 `success: false`** | `validation.json` 이 실패 장수를 안다. 그것을 보고 판정한다 |
| 예외도 **콜백으로 알린다** | 조용히 죽으면 그 run 은 타임아웃(120분)까지 매달려 있다 |

## EXTR-05 · 컨테이너와 진입점

- `Dockerfile` — 모델 파일(`models/**` · `dicts/**`)을 **이미지에 넣는다.** 내부망에서
  런타임 다운로드는 불가능하다 (`MODELS_DOWNLOAD.md` 가 그 전제를 적어 두었다).
- `infra/compose/docker-compose.yml` 에 `extractor` 추가 — 로컬에서 오케스트레이터와
  서로를 **호스트명으로** 부를 수 있어야 한다.
- `python -m pipeline.service doctor` — 모델 파일 여섯 · 사전 · 큐 · 포트를 **개별로** 표시.
  `demo` — 동봉된 `data/input/2146252.pdf` 한 건을 파싱해 결과 요약 한 줄.

> **`ardp.core.cli` 를 쓰지 않는다** — 이 컨테이너는 그것을 설치할 수 없다.
> 이름(`doctor`·`demo`)만 맞추고 구현은 30줄짜리 자체 구현이다.

---

## 무엇이 있으면 「됐다」인가

| 확인 | 방법 |
|---|---|
| 표면이 계약대로다 | `POST /execute` 가 **즉시** 202 · 큐를 채우면 429 |
| 한 건이 실제로 돈다 | filer 에 올린 `2146252.pdf` 를 넣고, 잠시 뒤 `…/tmp/4021/document.json` 이 **브라우저에서 보인다** |
| 콜백이 온다 | `tools/fake_callback.py` 에 `success`·`output_uri`·`component_version` 이 찍힌다 |
| 실패도 알린다 | 깨진 PDF 를 넣으면 `success: false` 와 `error` 가 온다 |
| 자기 환경에서 선다 | `python -m pipeline.service doctor` 가 초록 |
| 계약이 잊히지 않았다 | `tests/test_service_contract.py` 에 `ex_if_001` · `ex_if_002` 를 이름에 담은 테스트 |

---

## 회의 안건

| | 무엇 | 왜 지금 못 정하나 |
|---|---|---|
| ① | **임베딩** — 지도는 「파싱·청크·임베딩 셋」인데 산출물에 벡터가 없다. `GET /embedding-contract`(result.md E-3)도 같이 열려 있다 | 벡터 저장소가 없어 「어디에 쓸 것인가」부터 안 정해졌다 |
| ② | **이 폴더의 다음 판을 어떻게 받나** — 지금은 워크스페이스 밖 벤더링이다. 외주 이미지로 갈아타면 `service/` 도 그쪽으로 넘기나, 우리가 사이드카로 남기나 | 외주 계약의 형태가 안 정해졌다 |
| ③ | **`uv.lock` 이 둘이다** — 규칙(「락파일은 하나」)과 어긋난다. 무거운 네이티브 의존성을 루트로 끌어오지 않으려는 의도적 선택이지만, **의도적이라는 사실이 규칙에 안 적혀 있다** | 규칙을 고칠지 예외를 적을지는 회의 |
| ④ | `parameters` 의 키 — DPI · OCR 모드 · 청크 크기가 후보 | 화면에서 무엇을 조절하게 할지가 안 정해졌다 |

---

# 개정 r2 — 실행 요청이 «모듈»로 간다 (2026-08-26)

> **근거** — `contracts/interface.md` §2.2 가 `POST /execute` → **`POST /{run}/execute`** 로
> 바뀌었다. `run` 은 「개별 백엔드 컴포넌트 내에서 외부 호출로 제공되기 위한 독립된 모듈」.
> **`EXTR-01`~`05` 는 지우지 않는다.**

## 무엇이 뒤집혔나

| | r1 | **r2** |
|---|---|---|
| 실행 요청 | `POST /execute` | **`POST /{run}/execute`** — 모르는 모듈은 404 |
| `/health` 본문 | `status·component·component_version·queue_depth` | **`+ runs`** — 여는 모듈 목록 |
| 콜백 주소 | `/callback/{run_id}/{token}` | `/callback/{run_id}` (부르는 쪽이 바꿈. 우리는 받은 문자열을 그대로 POST) |
| 콜백 본문 | `success·output_uri·component_version·model_version·error` | **`+ note`** (선택) |

## EX-06 · `service/app.py` — 경로가 모듈을 정한다

| 정한 것 | 왜 |
|---|---|
| `MODULES` 레지스트리를 **`runner.py` 에** 둔다 | 표면(`app.py`)은 라우팅만 한다. 「무엇을 돌리는가」는 워커의 사정 |
| 등록 안 된 이름은 **404 + `runs` 목록** | 조용히 `main` 으로 돌려 주면 부르는 쪽은 「됐다」를 받고 엉뚱한 산출물을 다음 단계 입력으로 쓴다. 여는 목록을 같이 주지 않으면 고칠 수가 없다 |
| `/health` 에 `runs` 를 싣는다 | **계약에 없는 선택 필드다.** 부르는 쪽이 「내 표가 가리키는 모듈을 이 컴포넌트가 실제로 여는가」를 배포 «전»에 확인하는 유일한 수단 |
| **`main` 하나만 연다** | 파이프라인 본체에 모듈별 진입점이 없다. 본체는 받은 것이라 한 줄도 안 고친다 |

## EX-07 · `service/runner.py` — `Job.run`

- `Job` 에 `run` 이 는다. 워커까지 「어느 모듈로 온 요청인가」가 전달돼야 한다
- `Runner._module(run)` 이 이름 → 함수를 찾는다. **`app.py` 가 이미 걸렀지만 여기서 한 번 더 본다** —
  워커가 모르는 이름을 받아 조용히 `main` 을 돌리면 그것이 가장 나쁜 실패다

## EX-08 · `tests/test_service_contract.py`

- `/main/execute` 로 전부 옮긴다
- **더한 것 셋** — `/health` 의 `runs` · 모르는 모듈은 404 · **옛 `POST /execute` 는 라우트가 아니다**
- 마지막 것이 중요하다. 남겨 두면 두 주소가 다 돌고, 어느 쪽이 계약인지 실행해 봐야 안다
