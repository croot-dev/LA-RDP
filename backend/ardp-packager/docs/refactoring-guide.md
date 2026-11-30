# Claude 작업 지침서 · ardp-packager 리팩터링

이 문서를 받은 Claude는 아래 순서로 구현하고 검증한다. 작업 범위는 `backend/ardp-packager`의 내부 구조, 이름, 주석, 관련 테스트와 아키텍처 문서다. 목표는 처음 보는 개발자가 HTTP 요청 한 건을 받아 봉인 또는 발행을 수행하고 결과를 보고하는 경로를 코드에서 따라갈 수 있게 하는 것이다.

## 착수 기준

저장소 루트의 `CLAUDE.md`, `contracts/interface.md`, `contracts/component-surface.md`, 패키저의 `docs/architecture.md`를 먼저 읽는다. 루트에서 `git diff -- backend/ardp-packager`로 선행 변경을 확인한다. 이미 적용한 지역 변수명 정리를 이어받는다. 당시 패키저 단위 테스트 101개가 통과했다. 착수 시점의 테스트 결과를 다시 기록한다.

현재 봉인은 `service.create_app → bundling → _bundle → _seal_and_call_back → pack.seal`, 발행은 `service.create_app → publishing → _publish → publish.publish`를 따라간다. 두 경로 모두 `service._callback`으로 결과를 보낸다.

## 보존할 계약

| 경계 | 검토할 동작 |
|---|---|
| HTTP | `GET /health`, 두 `POST /*/execute`의 정확한 경로, 요청 모델, 응답 필드·타입·상태 코드와 버전을 유지한다. 수락은 202이며 실제 작업은 응답 뒤에 실행한다. 잘못된 봉인 출력 경로는 기존 422 본문을 반환한다. |
| 콜백 | 성공과 실패의 `status`, `output_uri`, `component_version`, JSON 문자열인 `status_msg`와 기존 오류 코드를 보존한다. 전송 시도는 최대 3회이며 기존 타임아웃과 대기 간격, 4xx·5xx·잘못된 URL 처리 방식을 유지한다. |
| 봉인 | 첫 요청 시각으로 결정하는 팩 이름, 문서 선택, 불리언 true에서만 원본 포함, tar 내부 경로와 manifest·lineage·quality·체크섬 형식을 유지한다. 스트리밍, multipart 완료·중단 순서, 동일 run 재요청 시 이전 시도의 취소 확인과 콜백 억제 지점을 보존한다. 이전 시도의 정리가 새 시도의 취소 신호를 지우면 안 된다. |
| 발행 | FTP 목적지와 파일명, 기존 .sha256 제거 → 팩 전송 → 새 .sha256 전송 → published.json 저장 순서를 유지한다. 실패 콜백에 접속 비밀이 포함되지 않는지 검증한다. |
| 실행·설정 | 기존 환경변수, `src.service:main`, 모듈 실행의 doctor·demo·serve, `create_app`의 의존성 주입과 실제 호출자가 쓰는 import·키워드 인자를 보존한다. |

## 목표 폴더 구조

아래는 구현 후의 소스 배치다. 각 Python 파일 옆 설명은 그 파일을 열었을 때 찾을 수 있어야 하는 책임이다.

```text
backend/ardp-packager/
├── pyproject.toml
├── .env.test
├── docs/
│   ├── architecture.md          # 구현 후 호출 흐름과 운영 구조
│   └── refactoring-guide.md     # 이번 작업의 지침
├── tests/
│   ├── conftest.py              # ardp_packager 테스트 import 별칭
│   ├── unit/                    # HTTP 계약, 업무 규칙, 실패 경로
│   └── integration/             # DB 조회, S3 multipart, FTP 전송
└── src/
    ├── __init__.py
    ├── __main__.py              # doctor, demo, serve 진입점
    ├── console.py               # CLI 명령 처리
    ├── service.py               # 앱 생성, 라우트, 백그라운드 작업 연결
    ├── callbacks.py             # 결과 HTTP 전송, 타임아웃, 재시도
    ├── bundling/
    │   ├── __init__.py
    │   ├── workflow.py          # seal(), 파일 기록 순서, 업로드 완료·중단
    │   ├── contents.py          # run 색인과 봉인 대상 문서 선택
    │   ├── metadata.py          # job.json, manifest.json, checksums.txt 구성
    │   └── integrity.py         # 기대 해시·크기와 실제 값 비교, 품질 집계
    ├── publishing/
    │   ├── __init__.py
    │   ├── workflow.py          # publish(), 팩·체크섬 전송, 발행 결과 기록
    │   ├── destination.py       # 접속 설정을 FTP 목적지로 해석
    │   └── ftp.py               # FTP 세션과 원격 파일 조작
    ├── archive.py               # tar 작성, multipart 업로드, 공유 해시 함수
    ├── db.py                    # 봉인 대상과 발행 접속 정보 조회
    ├── storage.py               # 스토리지 인터페이스와 S3·메모리 구현
    └── settings.py              # 환경 설정
```

### 기존 코드 이동표

| 현재 위치 | 구현 후 위치 | 이동할 때 확인할 점 |
|---|---|---|
| `pack.py` | `bundling/workflow.py`, `bundling/metadata.py` | 먼저 메타데이터 생성 함수 세 개를 분리한다. `seal()`에서 스트림과 업로드 수명을 한눈에 볼 수 있게 한다. |
| `contents.py`, `integrity.py` | `bundling/` 아래 같은 이름 | 문서 선택과 검증 규칙을 기존 단위 테스트로 확인한다. |
| `publish.py` | `publishing/workflow.py` | 체크섬 생성 시점과 발행 결과 저장 순서를 확인한다. |
| `destination.py`, `ftp.py` | `publishing/` 아래 같은 이름 | 목적지 해석과 FTP 전송이 각각 독립적으로 테스트되는지 확인한다. |
| `service.py`의 `_callback()` | `callbacks.py` | 재시도 루프와 그 전송 테스트를 함께 옮긴다. HTTP 요청을 완료 콜백까지 추적하는 테스트는 서비스 경계에 둔다. |

트리는 실제 구현을 찾아갈 경로를 나타낸다. 예를 들어 저장소의 호출자가 기존 `ardp_packager.pack.seal`을 사용 중이고 그 경로를 보존해야 한다면, `src/pack.py`에는 새 구현을 다시 내보내는 코드만 둔다. 실행 로직은 `bundling/workflow.py` 한 곳에서 관리한다. 두 업무가 함께 사용하는 `archive.py`는 `src/` 바로 아래에 두어 발행이 봉인의 내부 모듈을 거쳐야 하는 의존성을 피한다.

## 구현 순서

1. **호출자와 테스트를 확인한다.** 저장소 전체에서 `rg -n 'ardp_packager|src\.service:main|ardp-packager'`로 테스트 별칭, 배포 설정, CLI 진입점을 찾는다. `tests/unit/test_service_surface.py`와 업무별 테스트를 위 계약에 대응시킨다. 빠진 동작에 대해서만 변경 전 결과를 고정하는 테스트를 추가한다.
2. **봉인 메타데이터부터 분리한다.** `pack.py`의 `build_job`, `build_manifest`, `checksums_text`를 `src/bundling/metadata.py`로 옮긴다. 파일 이동과 출력 포맷 변경을 섞지 않는다. 타입을 가져오려다 순환 import가 생기면 양쪽에서 실제 쓰는 봉인 타입만 별도 모듈에 둔다. 봉인·아카이브 테스트로 확인한다.
3. **업무 흐름을 폴더로 모은다.** 봉인은 `bundling/workflow.py`의 `seal()`, 발행은 `publishing/workflow.py`의 `publish()`에서 읽기 시작하도록 한다. `contents`, `integrity`는 봉인 쪽에, `destination`, `ftp`는 발행 쪽에 배치한다. `publish.py`가 `archive.digest_of`도 참조하므로 두 업무가 쓰는 아카이브 기능은 우선 기존 위치에 둔다. DB·스토리지·설정도 컴포넌트 루트에 둔다. 새 패키지에 `__init__.py`를 포함하고 내부에서는 상대 import를 쓴다. 기존 외부 호출 경로가 확인된 심벌은 옛 모듈에서 같은 구현을 다시 내보낸다.
4. **서비스 경계를 정리한다.** `service.py`에는 앱 생성, 요청 검증, 백그라운드 작업 등록이 드러나게 한다. 콜백 HTTP 전송과 재시도는 `callbacks.py`로 옮긴다. 업무별 오류 매핑과 중단 판단은 각각의 작업 결과를 아는 쪽에 둔다. 테스트가 `_callback`, `_sleep`, `_connect`, `_running`을 교체하는 위치를 확인한다. 구현을 옮겼으면 실제 호출 위치에 테스트 대역을 연결하고 기존 응답·재시도·중단 단언을 유지한다.
5. **코드 읽기 지도를 갱신한다.** 기존 `docs/architecture.md`에 봉인·발행 각각의 진입점, 주요 함수와 실패 콜백 위치를 실제 구현 경로로 적는다. 각 단계가 끝날 때 관련 테스트를 실행해 어느 이동에서 회귀가 발생했는지 식별할 수 있게 한다.

## 이름과 주석

- 역할이나 처리 전후 상태가 달라 혼동되는 이름부터 바꾼다. 기존 `indexed_runs → runs_to_archive → selected_run_ids`는 조회한 목록, 선택한 객체, 선택한 ID를 구분한다. 발행에서는 `pack_stream`, `hashing_reader`, `checksum_line`, `delivered_at`을 기준으로 삼는다.
- 함수에는 수행하는 동작을 쓴다. 예를 들어 콜백 전송은 `send_callback`, 취소 여부를 확인해 예외를 내는 함수는 `raise_if_cancelled`가 알맞다. HTTP 필드명, 오류 코드, 산출물의 키, 기존 공개 시그니처는 호출자의 용어를 유지한다.
- 한국어 주석은 구현을 바꾸면 깨지는 이유를 설명한다. FTP 체크섬이 전송 완료 신호여서 먼저 지우는 이유, 이전 봉인 시도가 새 시도의 상태를 삭제하면 안 되는 이유가 좋은 예다. 업무 진입점의 docstring에는 입력, 산출물, 중요한 실패 조건을 적고 단순 대입이나 반복문 설명은 생략한다.

## 검증과 완료 보고

저장소 루트에서 PowerShell로 실행한다. 패키저 하위 가상환경에는 pytest가 없을 수 있으므로 기존 검증에 사용한 루트 가상환경을 쓴다.

```powershell
.\.venv\Scripts\python.exe -m pytest backend/ardp-packager/tests/unit -q
.\.venv\Scripts\python.exe -m pytest tests/architecture -q
.\.venv\Scripts\python.exe -m pytest backend/ardp-packager/tests/integration -q -rs
git diff --check
```

패키저 디렉터리에서 루트 가상환경의 Python으로 `-m src demo`를 실행해 모듈 진입점과 팩 생성을 확인한다. 통합 테스트는 로컬 테스트 설정을 사용하고 건너뛴 항목과 사유를 기록한다. 마지막으로 새 봉인·발행 경로, 보존한 호출 경로, 테스트별 통과·실패·건너뜀 결과를 보고한다. 기존 실패가 있었다면 착수 시점 결과와 비교한다.
