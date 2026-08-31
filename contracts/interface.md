# ARDP 인터페이스 지침
- 관리 ID 는 `job_id` · `component_id` · `module_id` · `run_id`

## 인터페이스 전제
- FrontOffice(FO)와의 통신 **`ardp-app-api` 컴포넌트에서 담당 함** 
- BackOffice(BO)중 오케스트레이터(파이프라인관리 담당) 컴포넌트는 **`ardp-app-orchestrator`임**
- FrontOffice에서 등록된 작업은 `ardp-app-api` -> `ardp-app-orchestrator` -> BO 


## 0. 컴포넌트 담당별 문서 읽는 관점 

| 담당 | 관점 |
|---|---|
| 프론트엔드 | `ardp-app-api` 가 여는 경로와 응답 모양. 타입은 `contracts/openapi.json` 에서 생성 |
| 백엔드-orchestrator | 등록된 job에 해당하는 컴포넌트별 모듈별 상태 (등록/요청/완료) 관리 |
| 백엔드-그외 | 외부 컴포넌트와의 협의(요구사항, 인터페이스규격)된 내용에 대한 api 개발 담당 |

---

## 1. 인터페이스 전제
**컴포넌트는 각자 독립적으로 가동. 컴포넌트간 통신은 HTTPx**

```
브라우저 ──▶ ardp-app-api(:8000) ─▶ 오케스트레이터──▶ 각 컴포넌트
```
| 컴포넌트 | 주소 변수 | 기본 포트 | 소유 |
|---|---|---|---|
| `ardp-app-orchestrator` | — (프론트가 부르지 않는다) | 3070 | LIG |
| `ardp-app-api` | `ARDP_APP_API_URL` (브라우저: `NEXT_PUBLIC_ARDP_APP_API_URL`) | 8000 | LIG |
| `ardp-connector` | `ARDP_CONNECTOR_URL` | 8100 | LIG |
| `ardp-extractor` | `ARDP_EXTRACTOR_URL` | 8101 | 로렌 |
| `ardp-domain-agent` | `ARDP_DOMAIN_AGENT_URL` | 8102 | 로렌 |
| `ardp-governance` | `ARDP_GOVERNANCE_URL` | 8103 | LIG |
| `ardp-packager` | `ARDP_PACKAGER_URL` | 8104 | LIG |


### 핵심 관리 ID 

| 항목 | 내용 |
|---|---|
| `job_id` | 사용자가 UI 의 등록한 job 구분 |
| `component_id` | 백엔드 컴포넌트 구분 |
| `module_id` | 한 컨테이너(=컴포넌트)에서 api로 수행되는 모듈| 
| `run_id` |  실행 구분 ID |
| `run_type` | 실행에 필요한 파일 구분 (1-file, n-file, api, block, section 등..)| 

`run_type = (1-file, n-file, api, block, section, chunk..) 등 다양한 값을 가질 수 있다.`
값을 **늘리는 방법은 `ardp.run_type` 에 INSERT**

---

## 2. 인터페이스 계약 — 헬스 체크 & 작업 등록 및 콜백
```
오케스트레이터                                        백엔드 컨테이너
     │                                                      │
     │  ①  GET /health                                      │  "지금 일 받을 수 있나?"
     │ ────────────────────────────────────────────────────▶│
     │ ◀────────────────────────────────────────────────────│  200 "받을 수 있다"
     │                                                      │
     │  ②  POST /main/execute                               │  "작업수행 요청.
     │     { input_uri, output_uri, callback_url }          │   callback_url 안내"
     │ ────────────────────────────────────────────────────▶│
     │ ◀────────────────────────────────────────────────────│  202 "OK" 
     │                                                      │
     │        ▓▓▓  여기서 HTTP 연결이 끊긴다  ▓▓▓              │ 
     │                                                      │
     │        (오케스트레이터는 다음 건을 보낸다)            │  ▓▓▓ 모듈작업 수행 ▓▓▓
     │                                                      │
     │  ③  POST {callback_url}                              │  "작업했다. 결과 안내"
     │     { status, status_msg,                            |
     |        output_uri, component_version }                │
     │ ◀────────────────────────────────────────────────────│  ← **결과확인 해라**
     │ ────────────────────────────────────────────────────▶│  결과 "확인"
```

### 2.1 `GET /health`
컴포넌트는 독립적으로 실행가능. 내부 health 만 체크.
| 코드 | 뜻 | 오케스트레이터가 하는 일 |
|---|---|---|
| **200** | 서비스가 떠잇다 + 작업 요청을 받을 수 있다 | orchestrator가 컴포넌트에 작업 보냄 |

응답 본문 (모든 컴포넌트 공통, status, component, component_version):

```json
{ "status": "ok", "component": "ardp-connector", "component_version": "0.4.1" }
```

### 2.2 작업 등록 및 콜백 
```
① 작업등록   POST /module_id(전체작업(main), 개별작업1(main에 포함한 개별실행모듈), 개별작업2,...)/execute
           { "input_uri": "http:/.../{job_id}/{component_id}/{module_id}/{run_id}/2146252.pdf", 또는 "http:/.../{job_id}/{component_id}/{module_id}/{run_id}/"
             "output_uri": "http:/.../{job_id}/{component_id}/{module_id}/{run_id}/result_2146252.pdf", 또는 "http:/.../{job_id}/{component_id}/{run_id}/"
             "callback_url": "http://orchestrator:3071/callback/{run_id}?t={token}",
             "parameters": {run 실행시 필요한 옵션 조정} }
        →  202 Accepted   { "accepted": true, "component_version": "0.1.0" }
```
```
② 콜백   POST {callback_url}          ← 작업이 «끝났을 때» 컨테이너가 부른다
           { "status": (COMPLETED, FAILED),
             "status_msg": {LINEAGE_INFO, FAILED_MSG}
             "output_uri": "http:/.../{job_id}/{component_id}/{run_id}/result_2146252.pdf", 또는 "http:/.../{job_id}/{component_id}/{run_id}/",
             "component_version": "0.1.0"
            }
        →  200   { "ok": true }                    
```
콜백URL 예시:
  http://orchestrator:3071/callback/018f-b7c2-...?t=9c1e4a...

### 3. 인터페이스 목록 (예시)

| ModuleID | ModuleNM | ComponentNM | Purpose | Protocol | Method | DESC |
|---|---|---|---|---|---|---|
| `CN-IF-001` | 커넥션 목록 조회 | `ardp-connector` | **연결 테스트** | HTTP | POST/GET | **상세설명** |
| `OR-IF-001` | 작업 완료 콜백 | `ardp-app-orchestrator` | 컨테이너가 「끝났다」를 알리는 자리 | HTTP | POST | `POST /callback/{run_id}?t={token}` (:3071). §2.2 참조. 이미 끝난 run 도 **200** |
| `OR-IF-002` | 헬스 체크 | `ardp-app-orchestrator` | 자기 자신만 말한다 | HTTP | GET | `GET /health` (:3071). 뒤쪽 컴포넌트의 건강을 모아 보여주지 않는다 |
| `OR-IF-003` | Job 생성 | `ardp-app-orchestrator` | 배포 지시서 등록 (`DRAFT`) | HTTP | POST | `POST /jobs`. 대상(`files[]`)을 같이 받아 1단계 run 을 `REGISTERED` 로 등록한다 — 그 행들이 대상 목록이다. 신원 재료는 `source_uri` (`run_id = uuid5(job:module:input_uri)`) |
| `OR-IF-004` | Job 시작 | `ardp-app-orchestrator` | `DRAFT` → `RUNNING` | HTTP | POST | `POST /jobs/{job_id}/start`. 상태만 옮긴다. run 생성은 센서가 한다 |
| `OR-IF-005` | Job 진행 조회 | `ardp-app-orchestrator` | Job 1건 + **5단계 진행** · run 목록 | HTTP | GET | `GET /jobs/{job_id}` · `GET /jobs/{job_id}/runs`. 진행은 **저장하지 않고 조회 때 만든다** — 표 × run 집계 |
| `OR-IF-006` | run 계보 조회 | `ardp-app-orchestrator` | run 1건 + 시도 이력 | HTTP | GET | `GET /runs/{run_id}`. 계보 정본은 `ardp.run` 의 시도 행 자체 — 재시도가 «새 행»이라(`attempt_seq`) 별도 이력 테이블이 없다 |


---

### 4. 인터페이스 명세 (예시) (예시 아래 목록 input parameter)

### `CN-IF-001` — 연결 테스트  request

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `conn_type` | `enum` | ✅ | `filesystem` · `ftp` · `s3` · **`postgres`** |
| `direction` | `enum` | ✅ | `inbound` · `outbound` |
| `config` | `object` | ✅ | 드라이버별 접속 정보. `conn_type` 마다 모양이 다르다 |
| `config.root_path` | `string` | `filesystem` 일 때 ✅ | 허용 루트 검사 대상 |
| `config.host` · `port` · `username` | — | `ftp`·`s3`·`postgres` 일 때 ✅ | `postgres` 기본 포트 5432 |
| `config.database` | `string` | `postgres` 일 때 ✅ | 접속할 데이터베이스 이름 |
| `config.schema` | `string` | | `postgres`. 없으면 `public` |
| `config.sslmode` | `enum` | | `postgres`. `disable`·`require`·`verify-full`. 없으면 `require` |
| `config.secret` | `string` | 조건부 | 비밀번호·액세스 키. **응답에 절대 되돌려주지 않는다** |