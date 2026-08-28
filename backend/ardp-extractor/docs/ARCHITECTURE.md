# 아키텍처

내부망(Linux, CPU) 문서 OCR·구조화 파이프라인. **PP-OCRv5/RapidLayout/RapidTable 을 ONNX 로
추론**하며, 추론 단계는 `onnxruntime` 만 사용한다(paddlepaddle 불필요). XBRL 경로는 OCR/레이아웃
모델조차 불필요하며 자체 `lxml` 파서로 동작한다.

> 다이어그램은 [mermaid.js](https://mermaid.js.org) 로 작성. GitHub/VS Code(Markdown Preview Mermaid
> Support)/Obsidian 등에서 바로 렌더된다.

---

## 1. 컴포넌트 맵

```mermaid
flowchart TB
    CLI["cli.py<br/>(process / parse)"]

    subgraph core["오케스트레이션"]
        PIPE["pipeline.py<br/>DocumentPipeline"]
        CFG["config.py<br/>Det/Cls/Rec/PipelineConfig"]
        DM["docmodel.py<br/>DocumentResult·PageResult·PdfBlock·TableData·SemanticUnit"]
    end

    subgraph loaders["문서 로더 (docs/)"]
        LD["loader.py<br/>load_document 디스패처"]
        PDF["pdf.py<br/>render_pdf (pypdfium2)"]
        OFF["office.py<br/>docx/xlsx/pptx + 박힌 이미지"]
    end

    subgraph ocr["OCR 엔진 (ocr/)"]
        ENG["engine.py<br/>OcrEngine"]
        DET["detector.py (DB)"]
        CLS["classifier.py (180°)"]
        REC["recognizer.py (CTC)"]
    end

    subgraph structure["구조 분석"]
        LAY["layout.py<br/>RapidLayout"]
        TAB["tables.py<br/>RapidTable + OCR 주입"]
    end

    subgraph xbrl["XBRL (lxml)"]
        XB["xbrl.py<br/>XbrlStatements"]
        CLM["claims.py<br/>claim/evidence/entity"]
    end

    subgraph emit["구조화·산출"]
        SEM["semantic.py<br/>build_semantic_units"]
        CHK["chunker.py<br/>chunk_document"]
        VAL["validator.py"]
        EXP["export.py<br/>json/md/jsonl"]
        AST["assets.py<br/>save_crop (PNG)"]
    end

    CLI --> PIPE
    PIPE --> CFG & DM & LD
    LD --> PDF & OFF
    PIPE --> ENG
    ENG --> DET --> CLS --> REC
    PIPE --> LAY & TAB
    TAB --> ENG
    PIPE --> XB --> CLM
    PIPE --> SEM --> CHK --> VAL --> EXP
    PIPE --> AST

    classDef onnx fill:#fff3e0,stroke:#e65100;
    classDef nodep fill:#e8f5e9,stroke:#2e7d32;
    class ENG,DET,CLS,REC,LAY,TAB onnx;
    class XB,CLM nodep;
```

- **주황 = onnxruntime 모델** 사용. **녹색 = 모델 불필요(순수 lxml)**.
- `OcrEngine`/`LayoutAnalyzer`/`TableRecognizer` 는 **lazy 초기화** — XBRL 전용 실행에서는 생성조차
  되지 않는다(무거운 모델·import 회피). `pipeline.py` 의 `engine` property 참조.

---

## 2. 경로 A — `process()` 평문 OCR (하위호환)

페이지 전체를 OCR 해 라인 텍스트만 뽑는 경량 경로. PDF/이미지/Office 모두 지원.

```mermaid
flowchart LR
    F["입력 파일"] --> LOAD["load_document"]
    LOAD --> P{"page.image<br/>있나?"}
    P -->|"없음 (Office 네이티브)"| N["native_text 그대로"]
    P -->|"있음"| E["OcrEngine.run"]
    N --> OUT["DocumentOutput<br/>(.txt / --json 시 .json)"]
    E --> OUT
```

---

## 3. 경로 B — `parse()` 레이아웃 인식 파싱 (PDF)

```mermaid
flowchart TB
    PDF["PDF"] --> RENDER["render_pdf<br/>(pypdfium2, dpi=200)"]
    RENDER --> PAGE["페이지 이미지(BGR)"]
    PAGE --> LAYOUT["LayoutAnalyzer.analyze<br/>(RapidLayout)"]
    LAYOUT --> SORT["영역 정렬<br/>(읽기 순서: y→x)"]
    SORT --> TYPE{"region.block_type"}

    TYPE -->|table| TCROP["크롭 → RapidTable+OCR<br/>→ HTML/cells"] --> TASSET["save_crop (asset PNG)"]
    TYPE -->|figure| FASSET["save_crop (asset PNG)<br/>+ bbox 메타"]
    TYPE -->|"heading / paragraph"| OCRC["크롭 → OcrEngine.run<br/>→ text + spans"]

    TCROP --> BLK["PdfBlock[]"]
    TASSET --> BLK
    FASSET --> BLK
    OCRC --> BLK

    BLK --> PR["PageResult<br/>(page_type, extractors, diagnostics)"]
    PR --> SEM["build_semantic_units<br/>(heading→section_path, paragraph 병합)"]
    SEM --> CHK["chunk_document<br/>(슬라이딩, 추적메타 보존)"]
    CHK --> VAL["validate_document"]
    VAL --> EXP["export_document"]
    EXP --> ART["document.json/md<br/>chunks.jsonl<br/>validation.json<br/>assets/"]

    classDef art fill:#e3f2fd,stroke:#1565c0;
    class ART art;
```

레이아웃이 하나도 검출되지 않으면 페이지 전체를 한 단락으로 OCR(폴백). 영역 정렬은
`(round(y/10), x)` 키로 다단 읽기 순서를 근사한다.

---

## 4. 경로 C — `parse()` XBRL 재무제표 (lxml)

```mermaid
flowchart TB
    IN["XBRL 입력<br/>.xbrl / dir / zip"] --> MAT["materialize_package<br/>(zip 안전추출: zip-slip·zip-bomb 방지)"]
    MAT --> FIND["find_instance (.xbrl)"]
    FIND --> LOAD["XbrlStatements (eager load)"]

    subgraph parse["lxml 파싱 (보안 XMLParser)"]
        LOAD --> NS["prefix→namespace 통합맵<br/>(instance+xsd+linkbase)"]
        NS --> U["units"]
        NS --> C["contexts (기간·entity·차원)"]
        NS --> FA["facts (expanded QName 인덱스 + 중복분석)"]
        NS --> LB["labels ko/en"]
        NS --> RD["role defs"]
        NS --> PRES["presentation linkbase"]
    end

    PRES --> ROLE["primary_roles()<br/>(D[2-6]xxxxx 본문)"]
    ROLE --> COL["_columns(): statement type별<br/>context 선택 + 진단"]
    COL --> RENDER["render_role()<br/>presentation 트리 walk → TableData"]
    RENDER --> DOC["to_document → DocumentResult"]

    FA --> FACTS["emit_facts → xbrl_facts.jsonl"]
    C --> CTXS["emit_contexts → xbrl_contexts.jsonl"]
    FACTS --> CLAIMS["build_claims<br/>(숫자형 canonical fact)"]
    CLAIMS --> CL["claims.jsonl / evidence_links.jsonl"]
    FA --> ENT["build_entities → entities.jsonl"]

    DOC --> COMMON["semantic→chunk→validate→export<br/>(+ xbrl_report)"]
    COMMON --> ART2["document.json/md · chunks · validation"]
    CL --> ART2b["claims/evidence/entities · manifest · source_meta.normalized"]

    classDef art fill:#e3f2fd,stroke:#1565c0;
    class ART2,ART2b,FACTS,CTXS,CL art;
```

핵심 규칙:
- **fact↔linkbase 매칭은 prefix 가 아니라 expanded QName `{namespace}local` 기준** (prefix 충돌 회피).
- **statement type 별 컬럼 선택**: 한 role 안에서 지배적 기간 종류(instant=재무상태표 / duration=손익·현금흐름)만
  컬럼으로 남기고, 나머지·저(低)채움 컨텍스트는 진단정보(`dropped_contexts`)로 탈락 기록.
- **연결/별도**는 context 의 C/S 축 멤버로 판정(문자열은 폴백).
- **중복 fact**: `(concept, context, unit)` 그룹으로 count·값충돌·canonical 1개 지정.

---

## 5. OCR 엔진 3단계 (시퀀스)

```mermaid
sequenceDiagram
    participant Img as 이미지(BGR)
    participant Det as TextDetector (det.onnx)
    participant Cls as TextClassifier (cls.onnx)
    participant Rec as TextRecognizer (rec_korean.onnx)
    participant Out as OcrResult

    Img->>Det: detect()
    Note over Det: 정규화→DB 확률맵→이진화→윤곽→<br/>minAreaRect→unclip(pyclipper)→박스
    Det-->>Img: boxes (정렬: sort_boxes)
    Img->>Cls: 회전 크롭 (get_rotate_crop_image)
    Note over Cls: 신뢰도≥0.9 면 180° 회전 보정
    Cls->>Rec: 정렬된 크롭
    Note over Rec: CTC greedy 디코딩<br/>argmax→중복제거→blank제거→문자매핑
    Rec-->>Out: (text, score) per box
    Note over Out: score < drop_score(0.5) 라인 제거
```

| 단계 | 모델 | 입력 | 출력 | 핵심 처리 |
|---|---|---|---|---|
| 검출 | `det.onnx` (PP-OCRv5 DB) | [N,3,H,W] (H,W=32배수, 긴변≤960) | 확률맵 [N,1,H,W] | 이진화→윤곽→minAreaRect→unclip→박스 |
| 방향분류 | `cls.onnx` | [N,3,80,160] | [N,2] (0°/180°) | 신뢰도≥0.9 면 180° 회전 |
| 인식 | `rec_korean.onnx` (CRNN/CTC) | [N,3,48,W] | [N,T,11947] | CTC greedy 디코딩 |

### 정규화 파라미터
- **검출**: `(img/255 − mean)/std`, mean=`(0.485,0.456,0.406)`, std=`(0.229,0.224,0.225)`, BGR, HWC→CHW
- **분류/인식**: `(img/255 − 0.5)/0.5`, 높이 고정(분류 80 / 인식 48), 너비 비율 유지 후 패딩

### CTC 문자 매핑 (중요)
모델 출력 클래스 수 **11947 = blank(1) + dict(11945) + space(1)**.
- index 0 = `blank` (CTC)
- index 1..11945 = `dicts/korean_v5_dict.txt` 의 문자
- index 11946 = `' '` (공백, `use_space_char=True`)

디코딩: argmax → 연속 중복 제거 → blank 제거 → 문자 매핑, 신뢰도 = 선택 토큰 확률 평균.

---

## 6. 데이터 모델 (산출물 스키마)

```mermaid
classDiagram
    class DocumentResult {
        schema_version
        document_id
        source / preflight / quality / metadata
    }
    class PageResult {
        page_no, width, height
        page_type
        selected_extractors
        diagnostics, warnings
    }
    class PdfBlock {
        block_id, page_no, block_type
        text, bbox, source, confidence
        asset_path, metadata
    }
    class TextSpan { text, bbox, score }
    class TableData { columns, rows, cells, html, fallback_text }
    class SemanticUnit {
        unit_id, unit_type, text
        pages, block_ids, bbox_refs
        section_path, metadata
    }

    DocumentResult "1" --> "*" PageResult
    DocumentResult "1" --> "*" SemanticUnit
    PageResult "1" --> "*" PdfBlock
    PdfBlock "1" --> "*" TextSpan
    PdfBlock "1" --> "0..1" TableData
```

- `block_type`: `heading | paragraph | table | figure | caption | list`
- `page_type`: `text | table | figure | mixed | scanned`
- `source`: `ocr | layout_table | layout_figure | native | xbrl | xbrl_table`
- `docmodel.py` 는 참조 앱(pdfCleansor)의 출력 계약과 키 호환을 유지하되, TextSpan 은 폰트
  대신 **OCR 점수**를, TableData 는 **RapidTable HTML** 을 추가로 보존한다.

### 산출 파일

```mermaid
flowchart LR
    subgraph 공통["모든 parse() 경로"]
        D1["document.json — DocumentResult 원본"]
        D2["document.md — 사람용 Markdown"]
        D3["chunks.jsonl — 검색 청크(+추적메타)"]
        D4["validation.json — 검증·메트릭"]
    end
    subgraph PDF["PDF 전용"]
        D5["assets/*.png — 표·그림 크롭"]
    end
    subgraph XBRL["XBRL 전용"]
        X1["xbrl_facts.jsonl — 원천 fact"]
        X2["xbrl_contexts.jsonl — 컨텍스트"]
        X3["claims.jsonl / evidence_links.jsonl / entities.jsonl"]
        X4["manifest.json / source_meta.normalized.json"]
    end
```

---

## 7. 모듈 맵

```
src/pipeline/
  config.py            Det/Cls/Rec/PipelineConfig (경로·하이퍼파라미터)
  docmodel.py          DocumentResult/PageResult/PdfBlock/TableData/SemanticUnit
  pipeline.py          DocumentPipeline (process / parse / _parse_xbrl), 산출 조립
  cli.py               명령행 진입점 (기본 / parse 서브커맨드)
  ocr/
    detector.py        TextDetector  — DB 검출 + 후처리
    classifier.py      TextClassifier — 180° 방향 보정
    recognizer.py      TextRecognizer — CTC 인식
    engine.py          OcrEngine — 오케스트레이션, OcrResult/OcrLine
    utils.py           세션 생성, 회전 크롭, 박스 정렬
  docs/
    pdf.py             render_pdf (pypdfium2)
    office.py          load_docx/load_xlsx/load_pptx (텍스트 + 박힌 이미지)
    loader.py          load_document 디스패처, DocPage
  layout.py            LayoutAnalyzer — RapidLayout(PP-DocLayoutV3) 래핑 + 클래스 매핑
  tables.py            TableRecognizer — RapidTable + 자체 OCR 주입, HTML 파싱
  assets.py            save_crop — 비ASCII 경로 안전 PNG 저장
  semantic.py          build_semantic_units — block→unit(section_path, 병합)
  chunker.py           chunk_document — 슬라이딩 청크(추적메타)
  validator.py         validate_document — 검증·메트릭
  export.py            document.json/md, chunks.jsonl, validation.json
  xbrl.py              XbrlStatements — DART IFRS XBRL 파서/렌더 (lxml)
  claims.py            claim/evidence/entity 빌더 + claim_group_key
  convert/             (개발 PC 전용) prepare_models / extract_dict / probe_models
```

---

## 8. 성능/튜닝 포인트
- `pdf_render_dpi`(기본 200): 작은 글자/차트 라벨 정확도와 속도 트레이드오프. 250~300 으로 올리면 미세글자 개선.
- `det.box_thresh`/`unclip_ratio`: 박스 누락/병합 조정.
- `rec.drop_score`(기본 0.5): 저신뢰 결과 필터.
- `num_threads`: CPU 코어 수에 맞춰 onnxruntime intra-op 스레드.

## 9. 알려진 한계
- 차트 내부 초소형/회전 텍스트는 일부 오인식(검출 해상도 한계). DPI 상향 또는 영역 크롭으로 완화.
- 레이아웃 정렬은 단순 y→x 근사 — 복잡한 다단/플로팅 요소의 읽기 순서는 불완전.
- XBRL: 자본변동표 구성요소 열 매트릭스, 주석(D8xxxxx) 표, calculation linkbase 검증 미구현.
  상세 로드맵 → [ROADMAP.md](ROADMAP.md).
