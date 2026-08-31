# 로드맵 · TODO · 미구현

코드 주석·테스트에 흩어진 후속 작업을 한곳에 모은다. 우선순위 P-코드는 소스 주석/테스트의
표기(P0/P1/P7 등)를 따른다. 상태: ✅ 완료 · 🔄 진행/부분 · ⬜ 미착수

```mermaid
flowchart LR
    subgraph done["완료 (현재 베이스라인)"]
        D1["OCR 엔진"]
        D2["parse() PDF"]
        D3["XBRL 본문+fact"]
        D4["claim 추적층(Phase A)"]
    end
    subgraph next["다음 (XBRL 심화)"]
        N1["자본변동표 매트릭스"]
        N2["주석 D8 표"]
        N3["calculation linkbase 검증"]
    end
    subgraph infra["배포/품질"]
        I1["Linux 런타임 wheel 번들"]
        I2["pytest/CI"]
        I3["Office·process 계약 테스트"]
    end
    subgraph store["적재(store) 레이어 — 별도 시스템"]
        S1["claim 시간버전"]
        S2["충돌 탐지"]
        S3["topic/그래프"]
    end
    done --> next --> store
    done --> infra
```

---

## A. XBRL 심화 (소스 `xbrl.py` 로드맵 P7 / README 미구현 항목)

| 항목 | 설명 | 상태 |
|---|---|---|
| 자본변동표 구성요소 열 매트릭스 | 자본 항목(자본금/이익잉여금/…)을 열로 펼치는 매트릭스 렌더 | ⬜ |
| 주석(D8xxxxx) 표 | 현재 주석 role 은 표로 만들지 않음(fact 는 전부 보존) | ⬜ |
| calculation linkbase 검증 | 합계=구성요소 합 정합성 검증(현재 미사용) | ⬜ |
| schemaRef/import 추적 | taxonomy package/cache, 외부 스키마 해석 | ⬜ |
| iXBRL(inline) 지원 | 현재 별도 .xbrl instance 만 | ⬜ |

> 현재는 **패키지에 동봉된 linkbase 만** 사용. 외부 택소노미 네트워크 접근은 보안상 차단.

---

## B. claim/의미 레이어 (소스 `claims.py` — Phase A 까지 구현)

| 항목 | 설명 | 상태 |
|---|---|---|
| Phase A: XBRL 결정적 claim | 숫자형 canonical fact → claim/evidence/entity | ✅ |
| 비수치/텍스트 claim | nil·문자형 fact, 본문 텍스트 기반 claim 추출 | ⬜ |
| claim 시간 버전 | 같은 claim_group_key 의 시계열 정렬·최신성 | ⬜(store) |
| 충돌 탐지 | 동일 group 내 출처간 값 충돌 판정 | ⬜(store) |
| topic/엔티티 그래프 | cross-document 관계 | ⬜(store) |

> **설계 원칙**: version/conflict/topic 은 cross-document 상태이므로 **파이프라인이 만들지 않는다**.
> per-document 결정적 산출(claim/evidence/entity)만 내보내고, 시계열·충돌은 적재(store) 레이어 몫.
> claim_group_key(v1)·source_priority 가 그 인터페이스다.

---

## C. 배포 · 인프라

| 항목 | 설명 | 상태 |
|---|---|---|
| 내부망 Linux 런타임 wheel 오프라인 번들 | onnxruntime/opencv/pypdfium2/rapid-* 등 Linux wheel 사전 반입 | ⬜ ([DECISIONS.md](DECISIONS.md) 미해결) |
| 배포 절차 자동화 | models/dicts/src 복사 + `uv sync`(convert 제외) 스크립트화 | 🔄 (README 수기 절차 존재) |

---

## D. 테스트 · 품질 ([TESTING.md](TESTING.md) 공백)

| 항목 | 설명 | 상태 |
|---|---|---|
| pytest 도입 + CI | 현재 `python tests/x.py` 직접 실행 | ⬜ |
| Office 로더 계약 테스트 | docx/xlsx/pptx 자동 검증(현재 수동/프로브) | ⬜ |
| `process()` 회귀 테스트 | 평문 OCR 경로 자동 검증 | ⬜ |
| 개발 프로브 정리 | `_*.py` 정식 테스트로 승격 또는 제거 | ⬜ |

---

## E. 정확도 · 기능 개선 (아키텍처 한계)

| 항목 | 설명 | 상태 |
|---|---|---|
| 다단 읽기 순서 고도화 | 현재 y→x 단순 정렬 — 복잡 레이아웃에서 순서 오류 | ⬜ |
| 차트/초소형 텍스트 | DPI 상향·영역 크롭 외 전용 처리 없음 | ⬜ |
| 캡션↔그림 연결 | figure 와 caption 블록의 의미 결합 | ⬜ |
| 수식/도장 인식 | 풀 PP-StructureV3 대비 약함 — 필요시 모델 추가 | ⬜ ([STRUCTURE.md](STRUCTURE.md)) |

---

## 우선순위 제안 (참고)
1. **C — Linux 런타임 wheel 번들**: 실제 내부망 배포의 마지막 관문. 가장 가치 큼.
2. **D — pytest/CI**: 회귀 안전망. XBRL 심화 전에 깔아두면 안전.
3. **A — 자본변동표/주석**: 재무 커버리지 확장. 수요 확인 후.
4. **B/E**: 적재 레이어·정확도 개선은 후속 단계.

> 이 문서는 현재 코드 기준 스냅샷이다. 항목 완료 시 [FEATURES.md](FEATURES.md) 로 승격하고 여기서 제거한다.
