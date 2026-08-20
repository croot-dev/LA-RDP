# `ardp-core` — 가이드와 달라진 것

> **비교 대상** — [`docs/guide/ardp-core.md`](../../guide/ardp-core.md) (개발 «전» 가이드).
> 그 문서의 어느 절과 어긋났는지를 각 항목의 「가이드는」 칸에 적는다.

**정한 것과 실제가 어긋난 자리.** 여기 쌓이는 것이 회의 안건이고, 결론은 ADR 로 간다.
적는 법과 이 파일이 따로 있는 이유는 [`../README.md`](../README.md).

> **core 는 어긋남의 값이 가장 비싸다.** 여기서 한 번 틀리면 그것을 import 하는
> 모든 곳에서 틀린다. 그리고 **무중단 교체가 불가능한 유일한 자리**이기도 하다
> (ADR 0011 §2) — 고치려면 여섯을 같이 올려야 한다.

> **2026-08-20 — core 가 1,614줄에서 203줄이 됐다.** 아래 닫힌 항목 여덟 개가
> 한 번에 닫힌 결과다. 남은 것은 `cli.py`(doctor/demo 뼈대)와 `log.py`(로깅 형식)
> 둘뿐이고, 그 둘이 **§1 기준(둘 이상이 같은 파이썬 객체를 «실제로» 쓰는가)을
> 통과하는 전부**다.

---

## 열린 항목

### C-7. `contracts/interface.md` 와 `ardp.core` 중 무엇이 정본인가

| | |
|---|---|
| **가이드는** | CLAUDE.md — 명세가 정본이고 `ardp.core` 가 그것을 따른다 |
| **실제는** | 명세가 **초안**이다. 외주와 합의된 적이 없다. 그리고 core 에는 이제 계약이 «없다» — 계약의 파이썬 표현은 각 컴포넌트가 소유한다 (C-8) |
| **왜 갈렸나** | 명세를 우리가 먼저 썼고 외주 합의가 아직이다. 합의 전에는 「정본」이라는 말이 실체가 없다 |
| **어느 쪽이 옳은가** | **미정 — 합의 전까지는 어느 쪽도 정본이 아니다** |
| **결론** | 미정. 외주 합의 후 확정. 그때까지 둘이 달라도 «틀렸다»고 하지 않는다 |

---

## 닫힌 항목

### C-1 · C-2 · C-4 · C-5. 옛 실행 계약과 인프로세스 파이프라인 (2026-08-20 닫힘)

넷은 **한 덩어리**였다 — `run_id × partition` 모델. 따로 못 지웠으므로 같이 적는다.

| | |
|---|---|
| **가이드는** | ADR 0012 — 실행 단위는 `job_id × file_id`, 단계 호출은 비동기 제출/폴링. ADR 0011 §2 — 모르는 enum 값에 죽지 않는다. ADR 0012 §5(a) — 파일 내용 해시는 지운다 |
| **실제는** | `contract/`(artifact·step·codec·datapack) 와 `pipeline/`(651줄) 이 그대로 있었고, `StepName.parse()` 는 모르는 값에 `ValueError` 를 던졌고, `ArtifactRef.digest` · `ProvenanceRecord.source_hash` 가 남아 있었다 |
| **왜 갈렸나** | ADR 0004 이전에는 extractor 가 파이썬 모듈이었다. **컨테이너가 되면서 이 코드의 전제가 사라졌는데 코드는 남았다** — `step_parse` 는 `ctx.get("extractor")` 로 같은 프로세스 안의 객체를 찾으므로, extractor 가 `:8101` 인 이상 `ComponentMissing` 으로만 끝나는 «영원히 못 도는» 코드였다 |
| **어느 쪽이 옳은가** | **가이드** |
| **결론** | **닫힘.** `contract/` · `pipeline/` · `context.py` 제거. 규칙 3 을 이 모듈로 검사하던 `test_03` 은 **질문을 옮겨 다시 썼다** — 「엔진이 없는 인터프리터에서 `core.pipeline` 이 서는가」 → **「`dagster` 를 import 하는 곳이 `definitions.py` 하나인가」**. 파이프라인을 관장하는 것은 core 가 아니라 오케스트레이터다 |

### C-6. `core/observability.py` → 로깅으로 (2026-08-20 닫힘)

| | |
|---|---|
| **가이드는** | 규칙 9 — 관측 SDK 는 조립하는 곳에만 |
| **실제는** | 프로덕션 import **0곳**. `core/pipeline/` 안에서만 쓰였다. 그리고 **서비스들은 로깅을 아예 안 했다** — `print()` 는 전부 `doctor`/`demo` 의 CLI 출력이다 |
| **왜 갈렸나** | 분산 추적을 먼저 깔았는데 **정작 「무엇이 돌고 있나」를 말하는 것이 없었다.** 세 기능 중 둘(`record_manifest`·`request_attributes`)은 옛 계약을 펼치는 함수라 그 계약과 함께 죽었다 |
| **어느 쪽이 옳은가** | **구현.** 지금 필요한 것은 「무엇이 돌고 무엇이 실패했는가」이고 그건 로그 한 줄이면 된다 |
| **결론** | **닫힘.** `observability.py` 제거, `ardp.core.log` 신설 — 여섯이 같은 형식으로 찍고 **레벨은 컴포넌트가 `.env` 에서 읽어 넘긴다**(core 는 설정을 읽지 않는다). `test_11` 도 같이 바뀌었다: 「스팬을 남기는가」 → **「여섯이 같은 모양으로 찍을 수단이 있는가 · 모르는 레벨에 죽지 않는가」** |

### C-10. `ARDP_LOG_LEVEL` 을 아무도 안 읽던 것 (2026-08-20 닫힘)

| | |
|---|---|
| **가이드는** | 규칙 2 — **사용하지 않는 설정값은 존재해선 안 된다** |
| **실제는** | `.env.example` 에 있는데 읽는 코드가 **0곳**이었다 |
| **왜 갈렸나** | `test_02` 는 «코드가 읽는데 예시에 없는 키»만 본다. **반대 방향은 아무도 안 잡는다** — CLAUDE.md §5 가 그 사실을 적어 두고 「손으로 확인한다」로 두었는데, 손으로도 안 했다 |
| **어느 쪽이 옳은가** | **가이드** |
| **결론** | **닫힘.** `ConnectorSettings` · `ApiSettings` 가 읽어 `ardp.core.log.configure()` 에 넘긴다. 나머지 컴포넌트는 서비스 전환 때 같이 붙인다 |

### C-11. 팩 봉인이 core 에 있던 것 (2026-08-20 닫힘)

| | |
|---|---|
| **가이드는** | 「구획 digest 로 팩을 봉인한다」는 **`ardp-packager` 의 정의**다 |
| **실제는** | `contract/datapack.py`(140) 와 `digest_of` 가 core 에 있었고, **packager 만** 썼다 |
| **왜 갈렸나** | 「계약이니까 core」로 읽었다. 팩을 «만드는» 것도 «봉인하는» 것도 packager 하나인데 |
| **어느 쪽이 옳은가** | **가이드** |
| **결론** | **닫힘.** → `packager/contract.py`. `digest_of` 도 같이 갔고, docstring 에 **(a)와 (b)를 헷갈리지 말 것**을 적었다 — 파일 내용 해시는 지웠고(§5(a)) 구획 digest 는 남긴다(§5(b)). `DataPackManifest.artifacts`(옛 `ArtifactRef` 목록)는 제거했다 |

### C-12. `codec` — 공유의 근거가 옛 모델이었다 (2026-08-20 닫힘)

| | |
|---|---|
| **실제는** | `to_dict`/`from_dict` 를 넷이 썼다 — orchestrator · connector · core · packager. §1 기준을 «그때는» 통과했다 |
| **왜 갈렸나** | 앞의 셋이 쓰는 이유가 **옛 실행 모델**(`StepRequest`/`StepManifest` 직렬화)이었다. **공유의 근거가 모델에 묶여 있었다** — 모델이 사라지면 근거도 사라진다 |
| **어느 쪽이 옳은가** | **구현** |
| **결론** | **닫힘.** C-1 이 닫히자 쓰는 곳이 packager 하나만 남았고, 예고한 대로 `packager/codec.py` 로 옮겼다. **한 번 미뤘던 판단이 옳았다** — 옛 모델이 살아 있을 때 옮겼으면 세 모듈이 packager 를 import 하게 됐을 것이다 |

### C-9. `core/domain/` 을 아무도 안 쓰던 것 (2026-08-20 닫힘)

| | |
|---|---|
| **실제는** | `SourceDocument` 는 connector 만, `Decision` 은 governance 만, 나머지 넷(`ParsedDocument`·`Chunk`·`Embedding`·`Entity`·`Relation`)은 **0곳** — core 안에서조차 안 썼다 |
| **왜 갈렸나** | 넷은 **외주가 만들 JSONL 의 모양**이었다. 외주는 우리 파이썬을 import 할 수 없으므로 애초에 계약일 수 없었는데, 파이썬으로 적어 두고 계약이라 불렀다 |
| **결론** | **닫힘.** `SourceDocument` → `connector/domain.py`, `Decision` → `governance/contract.py`(구현이 실제로 내는 모양과 합침). 나머지 넷은 **지우기 전에 `contracts/interface.md` 로 옮겼다** — 쓰는 코드가 없어도 「외주가 무엇을 내야 하는가」는 값이 있다. 지우기만 했으면 그 정보가 사라졌다 |

### C-3. `core/ports/` 를 아무도 부르지 않던 것 (2026-08-20 닫힘)

| | |
|---|---|
| **결론** | **닫힘.** `ports/` 제거. 「만들지 «않은» 이유」는 `core/non_ports.yaml` 로 옮겨 남겼다 — 근거가 사라지면 다음 사람이 언젠가 다시 만든다. `test_11` 이 그 파일을 계속 읽는다 |

### C-8. 새 계약을 core 에 두었던 것 (2026-08-20 닫힘)

| | |
|---|---|
| **가이드는** | 「둘 이상이 같은 값을 주고받으면 core」 |
| **실제는** | 실측하니 새 계약 전부가 **한 모듈만** import 했다 — `Status`·`Step`·`PipelineFile`·`FileEvent`·`JobSubmission` 은 오케스트레이터만, `Decision` 은 governance 만. `Connection`·`Job`·`JobFile`·`Direction`·`Verdict`·`PolicyBundle` 은 **0곳** (connector 는 자기 `Connection` 을 쓴다) |
| **왜 갈렸나** | ADR 0012 로 **컴포넌트끼리 HTTP+JSON 으로만 만나기로** 한 순간 기준의 답이 바뀌었다. JSON 을 주고받는 것이지 파이썬 객체를 주고받는 게 아니다 — 받는 쪽(외주)은 애초에 파이썬이 아니다 |
| **어느 쪽이 옳은가** | **구현.** 「공유」의 정의를 잘못 적용했다 |
| **결론** | **닫힘.** `contract/pipeline.py` → `orchestrator/state.py`, `contract/component.py` → `orchestrator/adapters/protocol.py`, `uri.py` → `orchestrator/uri.py`, `contract/governance.py` → `governance/contract.py`. `parse_or_none` 은 다섯 줄이라 **복사했다** — 그것을 공유하려고 여섯 모듈의 공통 의존을 만드는 값이 더 비싸다. **§1 의 기준 문장 자체가 이 항목에서 바뀌었다**: 「둘 이상이 같은 값을 주고받는가」 → **「둘 이상이 같은 파이썬 객체를 «실제로» 쓰는가」** |
