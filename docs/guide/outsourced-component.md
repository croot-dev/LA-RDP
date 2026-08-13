# 외주 컴포넌트 계약

> 파싱 · 청크 · 임베딩 · 도메인 분석은 **외주 업체가 만들고 도커 이미지로 받는다.**
> 우리 리포 안에 있을 코드가 아니다. — ADR 0004

이 문서는 그 컨테이너를 만드는 쪽이 읽는다. 우리가 요구하는 것과, 그것을 왜 요구하는지 적는다.

## 1. 맡는 단계

| 단계 | 입력 | 출력 | 무엇을 하나 |
|---|---|---|---|
| `parse` | `documents` | `parsed` | 원본(PDF·XLSX·HWP…) → 구조. 내용은 아직 보존된다 |
| `chunk` | `parsed` | `chunks` | 검색·임베딩 단위로 자른다 |
| `embed` | `chunks` | `embeddings` | 벡터화 |
| `analyze_semantics` | `chunks` | `semantics` | 엔티티·의미 |
| `analyze_relations` | `chunks` + `semantics` | `relations` | 관계 |

의미와 관계가 나뉜 이유는 **재시도 단위**다. 관계 분석만 실패했을 때 의미 분석을
다시 돌리지 않는다.

## 2. 붙는 방식

우리 오케스트레이터가 **HTTP 로** 단계를 보낸다.

```
Dagster op ──▶ StepDispatcher ──POST──▶ 당신의 컨테이너
                                          요청: StepRequest
                                          응답: StepManifest
```

주소는 `.env` 한 줄이다 (`ARDP_PARSER_URL` 등). **컴포넌트를 «교체»한다는 것은 그 한 줄을
바꾸는 것**이고, 그래서 우리 코드는 어느 업체인지 모른다.

> 계약의 방향(당신이 우리 모양을 구현할지, 우리가 당신 API 를 번역할지)은 **아직 정해지지
> 않았다.** 아래 3~5의 «내용»은 어느 쪽이든 같으므로 먼저 읽어도 된다.

## 3. 요청 — `StepRequest`

```json
{
  "run_id": "run-834aa30a",
  "step": "parse",
  "partition": "2026-08-13|spec-7851bda38b90",
  "inputs": [
    {
      "kind": "documents",
      "uri": "s3://ardp/runs/run-834aa30a/2026-08-13/spec-…/collect/documents.jsonl",
      "digest": "sha256:4b93e0…",
      "record_count": 237,
      "produced_by": "collect"
    }
  ],
  "operation_version": "1",
  "parameters": {}
}
```

**`inputs` 에 적힌 것만 읽는다.** 저장소를 뒤져 「그럴듯한 이전 결과」를 찾지 않는다.
탐색이 들어오면 같은 파티션을 두 번 돌렸을 때 어느 산출물이 어느 실행의 것인지 말할 수
없고, 계보가 사후 추정이 된다.

`digest` 를 **검증하고** 읽기를 권한다. 참조가 가리키는 것과 저장소에 있는 것이 다르면
그것은 다른 실행의 산출물이다.

## 4. 응답 — `StepManifest`

```json
{
  "external_id": "run-834aa30a:parse",
  "run_id": "run-834aa30a",
  "step": "parse",
  "status": "succeeded",
  "partition": "2026-08-13|spec-…",
  "outputs": [
    {
      "kind": "parsed",
      "uri": "s3://ardp/runs/run-834aa30a/2026-08-13/spec-…/parse/parsed.jsonl",
      "digest": "sha256:…",
      "record_count": 237,
      "produced_by": "parse"
    }
  ],
  "operation": {
    "operation_id": "op-…",
    "step": "parse",
    "operation_version": "2.1.0",
    "engine_digest": "sha256:<이미지 digest>",
    "started_at": "…", "ended_at": "…",
    "inputs": [ … ], "outputs": [ … ],
    "model_version": "layoutlm-v3.2",
    "prompt_version": null
  }
}
```

**데이터를 돌려주지 않는다.** 산출물은 오브젝트 스토리지에 쓰고 그 주소만 돌려준다.
응답에 실으면 대용량이 오케스트레이터 메모리를 지나간다.

## 5. 우리가 요구하는 세 가지

### ① 계보 필드를 응답에 실어라

`operation_version` · `engine_digest` · `model_version` · `prompt_version`.

**이것이 협상 조건이다.** 없으면 DataPack 의 execution 구획이 비고 「어떤 코드가 · 어떤
모델이 이 결과를 만들었나」에 답할 수 없다. 그 답이 이 제품이 파는 것이다.

- `operation_version` — 처리 로직의 버전. 같은 입력에 다른 결과가 나올 수 있는 변경이면 올린다
- `engine_digest` — 이미지 digest. 「어떤 코드였어?」의 답
- `model_version` · `prompt_version` — 모델을 쓰는 단계라면 필수

### ② 임베딩 계약을 값으로 노출하라 (`embed` 담당만)

```json
{ "model": "bge-m3", "dimension": 1024, "normalization": "l2", "provider": "…" }
```

차원이 어긋난 채 색인되면 **증상이 「검색 품질이 좀 나쁘다」로만 나타난다.** 값으로
노출해야 선언과 실제를 대조할 수 있다.

### ③ 산출물은 JSONL 로 쓰라

한 줄이 한 레코드다. 대용량을 스트리밍으로 읽기 위해서다. 레코드 모양은
`ardp.core.domain` 의 dataclass 를 따른다 — `ParsedDocument` · `Chunk` · `Embedding` ·
`Entity` · `Relation`.

## 6. 결정성

**같은 입력 → 같은 출력.** 파싱·청킹·임베딩은 결정적이어야 한다. 우리 수직 슬라이스
테스트가 첫 실행의 산출물을 그대로 두 번째 실행의 입력으로 넘겨 digest 가 같은지 본다.

수집(`collect`)만 예외다 — `collected_at` 은 파이프라인이 만든 값이 아니라 「그때 받았다」는
사실이므로, 같은 파일을 두 번 수집하면 digest 가 달라지는 것이 **정상이다.**

## 7. 실패

- 처리 실패는 **HTTP 4xx/5xx** 로 낸다. 본문에 `{"detail": "…"}` 로 사유를 적는다.
  우리 디스패처가 그 메시지를 그대로 올린다 — 다시 쓰지 않는다.
- **부분 성공을 «성공»으로 보고하지 말 것.** 237건 중 200건만 처리하고 succeeded 를
  돌려주면, 그 사실은 팩을 열어 봐야 안다. 그럴 때는 실패로 내거나
  `status: "failed"` + `message` 로 명시한다.
- 재시도는 **우리가** 건다 (op 의 `retry_policy`). 같은 요청이 두 번 오는 것은 정상이므로
  **멱등이어야 한다** — 같은 `run_id`+`step`+`partition` 이면 같은 자리에 덮어쓴다.

## 8. 컨테이너에 요구하는 것

| | |
|---|---|
| `GET /health` | 200 이면 살아 있다 |
| `doctor` 류 명령 | 배포 전에 의존(모델 파일·GPU·저장소)에 닿는지 확인할 수단. 나가는 코드 0 = 설 수 있다 |
| 설정 | **환경변수로만** 받는다. 이미지 안에 설정 파일을 굽지 않는다 |
| 로그 | stdout. 우리가 수집한다 |
| 이미지 태그 | 불변. `latest` 를 덮어쓰지 않는다 — `engine_digest` 가 그것을 가리킨다 |

## 9. 우리 쪽에서 확인하는 방법

붙이고 나면 이렇게 확인된다.

```bash
# 담당표에 당신의 컴포넌트를 등록한 뒤
make doctor        # ardp-app-orchestrator 의 «담당 없음» 목록에서 빠진다
uv run pytest tests/e2e/test_vertical_slice.py -q
```

수직 슬라이스가 초록이면 다음이 동시에 참이다 — 계보가 뿌리에서 시작하고, 단계마다
아티팩트가 내려앉았고, 팩이 구획 digest 로 봉인됐고, **출력에서 원본까지 접힌다.**

## 관련

- [architecture.md](architecture.md) — 전체 그림
- [ADR 0004](../adr/0004-structure-reduction.md) — 왜 외주로 나갔는가
- [ADR 0005](../adr/0005-component-dispatch.md) — 담당 컴포넌트에 보내는 구조
