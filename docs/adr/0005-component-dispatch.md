# ADR 0005 — 단계는 «담당 컴포넌트»가 실행한다

- 상태: **대체됨 (Superseded by [ADR 0012](0012-execution-unit-job-file.md), 2026-08-19)**
  — `StepDispatcherPort.submit()` 동기 호출이 HTTP 제출/폴링으로 바뀌었다.
  「단계는 담당 컴포넌트가 실행한다」는 §1 의 결정 자체는 0012 가 그대로 이어받는다.
- 날짜: 2026-08-13
- 메우는 것: ADR 0004 의 「옛 규칙 3 이 비는 문제」
- 대체하는 것: `JobRunnerPort` (`backend/ardp-runner`)

## 맥락

ADR 0004 로 `ardp-runner` 를 지우면서 「오케스트레이터를 지워도 파이프라인이 돈다」를
**무엇이 보장하는지**가 비었다. ADR 0004 자신이 그것을 적어 두고 별도 문서로 미뤘다.

`JobRunnerPort` 가 감추던 것은 **「단계를 어디서 돌릴 것인가」**였다.

    inprocess   같은 프로세스에서 엔진 코드를 호출        로컬 개발
    k8s         ardp-engine 바이너리를 Job 으로 띄운다     운영

그런데 ADR 0004 로 실행 단위가 **컨테이너**가 되면서 그 질문이 사라졌다. 파싱·임베딩은
외주 컨테이너가 하고, 수집은 DataConnector 가 한다. 남은 질문은 「어디서」가 아니라
**「누가 담당하는가」**다.

실제 증상도 있었다. 러너를 지운 뒤 오케스트레이터의 op·센서·자산 체크가 전부 없는
포트를 부르고 있었고, 모듈 전체가 실행 불가 상태였다.

## 결정

### 1. `StepDispatcherPort` 가 `JobRunnerPort` 를 대체한다

```python
class StepDispatcherPort(Protocol):
    name: str
    def submit(self, request: StepRequest) -> StepManifest: ...
```

`submit(StepRequest) -> StepManifest` 라는 모양은 그대로다. 그래서 **`ops.py` 는 한 줄만
바뀌었다.** 자산·잡·스케줄은 손대지 않았다 — 포트를 둔 값이 그것이다.

### 2. 포트가 사는 곳이 core 에서 **오케스트레이터**로 옮긴다

`ardp.core.ports` 는 «파이프라인이 부르는 것»이다. 「누가 담당하는가」를 묻는 것은
파이프라인이 아니라 오케스트레이터이므로 계약도 그쪽에 있다
(`ardp.app.orchestrator.ports`).

**포트는 «누가 필요로 하는가»의 자리다.** 아무도 부르지 않는 계약을 core 에 남기면
「구현이 어딘가 있겠지」로 읽히고, 실제로는 없다.

### 3. 담당표를 **선언**으로 둔다

```python
COMPONENT_OF = {StepName.COLLECT: "connector", StepName.PARSE: "", ...}
ENDPOINT_OF  = {"connector": ("connector_url", "/data-connector/step")}
```

`if step == COLLECT: … elif …` 로 쓰면 담당이 코드 흐름에 숨는다. 표로 두면
「이 단계는 누가 하나」가 한 화면에서 읽히고, **아직 담당이 없는 자리도 같이 보인다.**

### 4. 담당이 없으면 «조용히» 넘어가지 않는다

`StepNotDispatchable` 로 멈춘다. 빈 결과를 돌려주면 자산이 «성공한 채로» 아무것도 하지
않고 끝나고, 그 사실은 산출물이 빈 것을 누가 볼 때까지 드러나지 않는다.

### 5. 구현은 HTTP 클라이언트다 — 그래서 오케스트레이터 안에 있어도 된다

`httpx` 만 쓴다. `ardp.core.pipeline` 도 형제 컴포넌트도 import 하지 않으므로
컴파일되지 않은 오케스트레이터 이미지로 엔진 소스가 새지 않는다.

예전 `ardp-runner` 는 그럴 수 없었다 — `inprocess` 구현이 파이프라인을 직접 불렀고,
그래서 «엔진 쪽» 컴포넌트여야 했다. 담당을 «찾아 보내는» 일만 남으면 그 제약이 없다.

## 무엇을 포기했는가

| 채택하지 않은 대안 | 왜 |
|---|---|
| **러너를 되살려 오케스트레이터 안에 둔다** | `inprocess` 가 `ardp.core.pipeline` 을 import 하므로 파이프라인 소스가 컴파일되지 않은 이미지로 따라 들어간다. `test_09` 가 막는 바로 그것이다 |
| **모든 실행 요청이 `ardp-app-api` 를 지난다** | 인증·관측이 한 곳에 모이지만 `ardp-app-api` 가 실행 경로에 들어와 「`ardp-app-api` 는 프록시다」(ADR 0009)와 부딪힌다 |
| **오케스트레이터가 컴포넌트를 직접 import** | 컨테이너 단위 교체가 깨진다. 모듈별 런타임 환경(ADR 0006)에서는 애초에 import 가 불가능하다 |

**잃는 것** — 컨테이너 없이 로컬 한 프로세스에서 파이프라인 전체를 돌리는 능력.
지금은 담당 컴포넌트를 띄워야 한다.

## 이 결정이 틀렸다면 무엇을 보고 아는가

- **담당표가 `if` 문으로 바뀌기 시작한다** — 「이 단계는 조건에 따라 A 또는 B」가 생기면
  라우팅이 아니라 로직이다. 그 분기는 뒤쪽 컴포넌트의 일이다.
- **디스패처가 요청/응답을 «해석»하기 시작한다** — 필드를 꺼내 보거나 변환하면
  계약이 오케스트레이터로 새는 것이다.
- **컴포넌트를 띄우지 않고는 아무 검사도 못 하게 된다** — 지금은 담당이 빈 것을
  `StepNotDispatchable` 로 즉시 알 수 있다. 그 진단이 흐려지면 결합이 늘어난 것이다.

## 어떤 테스트가 이 결정을 집행하는가

| 규칙 | 테스트 |
|---|---|
| 오케스트레이터가 파이프라인·컴포넌트를 import 하지 않는다 | `tests/architecture/test_09_orchestrator_thinness.py` |
| 모든 단계가 담당표에 있다 (빠진 단계는 «잊힌» 단계) | `tests/unit/test_step_dispatcher.py` |
| 담당 없는 단계는 시끄럽게 멈춘다 | 〃 |
| 요청·응답이 계약(`ardp.core.contract`) 모양 그대로 오간다 | 〃 |
| 컴포넌트의 오류 메시지가 그대로 올라온다 | 〃 |
| 오케스트레이터는 원천을 «탐색»하지 않고 묻는다 | `tests/unit/test_component_query.py` |
