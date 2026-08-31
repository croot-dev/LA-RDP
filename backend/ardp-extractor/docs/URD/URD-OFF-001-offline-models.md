# URD-OFF-001 — 보조 모델(레이아웃/표) 오프라인 로딩

> URD(요청·개발·테스트 관통) ID: **URD-OFF-001**
> 상태: 구현 완료 · 작성일 2026-06-26

## 1. 요청 내용 (배경)

내부망(인터넷 없음) Linux 환경에서 파이프라인을 구동하려는데, 첫 실행에서 우리
`models/onnx/*.onnx`(자체 OCR)가 아닌 **다른 모델을 다운로드하려다 실패**하는 정황이
관찰됐다.

원인: 레이아웃은 `rapid_layout`(PP-DocLayoutV3), 표는 `rapid_table`(SLANet-plus)을
사용하는데, 이 두 라이브러리는 모델 경로를 지정하지 않으면 **첫 사용 시 ModelScope
(`www.modelscope.cn`)에서 자체 .onnx 를 `site-packages` 캐시로 내려받는다.** 모델
파일은 pip wheel 에 포함되지 않으므로, 캐시가 없는 깨끗한 무인터넷 머신에서는 다운로드를
시도하다 실패한다. (자체 OCR det/cls/rec 는 `config.py` 가 레포 로컬 경로로 로드하므로
원래부터 오프라인 동작.)

→ **두 보조 모델을 레포 로컬에 두고 경로를 명시**해, 런타임 네트워크 시도 자체를 제거한다.

## 2. 완료 조건 (Acceptance Criteria)

| AC | 조건 | 개발 매핑 | 테스트 |
|---|---|---|---|
| AC1 | 보조 모델 경로/해시를 config 로 관리(레포 로컬 `models/layout`, `models/table`) | `config.py:LayoutConfig/TableConfig`, `PipelineConfig.layout/table` | T1 |
| AC2 | 레이아웃 엔진이 로컬 경로를 명시해 다운로드를 시도하지 않음 | `layout.py:LayoutAnalyzer` (`model_dir_or_path=cfg.model_path`) | T2 |
| AC3 | 표 엔진이 로컬 경로를 명시해 다운로드를 시도하지 않음 | `tables.py:TableRecognizer` (`model_dir_or_path=cfg.model_path`) | T2 |
| AC4 | 모델 부재 시 다운로드 대신 명확한 에러로 안내(prepare 안내) | `layout.py`/`tables.py` `FileNotFoundError` | 수동 |
| AC5 | 표 엔진 init 이 내부 OCR 모델을 받지 않음(rapidocr 미설치 유지, `ocr_results` 주입) | `tables.py` `use_ocr=True` + rapidocr 미설치 | T4 |
| AC6 | 스테이징된 모델의 무결성(sha256 일치) 보장 | `prepare_models.py` 검증, config sha256 | T3 |
| AC7 | 온라인 1회 준비 스크립트로 두 모델까지 재현 가능 | `convert/prepare_models.py` (layout/table 추가) | 수동 |
| AC8 | 네트워크가 차단돼도 두 엔진 생성 성공(오프라인 증명) | `layout.py`/`tables.py` | T4 |

## 3. 프로세스 (mermaid)

```mermaid
flowchart TD
    subgraph PREP["준비 (온라인 PC · 1회)"]
        D["python -m pipeline.convert.prepare_models"] --> DL["ModelScope 다운로드<br/>+ SHA256 검증"]
        DL --> S1["models/onnx/ (det·cls·rec)"]
        DL --> S2["models/layout/pp_doc_layoutv3.onnx"]
        DL --> S3["models/table/slanet-plus.onnx"]
        S1 & S2 & S3 --> COPY["내부망으로 복사"]
    end

    subgraph RUN["런타임 (내부망 · 무인터넷)"]
        CFG["PipelineConfig<br/>layout/table 경로"] --> LA{"LayoutAnalyzer<br/>모델 존재?"}
        CFG --> TR{"TableRecognizer<br/>모델 존재?"}
        LA -->|있음| LL["RapidLayout(model_dir_or_path=로컬)<br/>다운로드 시도 없음"]
        LA -->|없음| LE["FileNotFoundError<br/>(prepare 안내)"]
        TR -->|있음| TL["RapidTable(model_dir_or_path=로컬, use_ocr=True)<br/>rapidocr 미설치 → 내부 OCR 다운로드 없음"]
        TR -->|없음| TE["FileNotFoundError<br/>(prepare 안내)"]
    end

    COPY -.-> CFG
    classDef ok fill:#e3f2fd,stroke:#1565c0;
    class LL,TL ok;
```

## 4. 개발 산출물 (변경 파일)

- `src/pipeline/config.py` — `LAYOUT_DIR`/`TABLE_DIR`, `LayoutConfig`/`TableConfig`,
  `PipelineConfig.layout`/`table`
- `src/pipeline/layout.py` — `LayoutAnalyzer(config)` + `model_dir_or_path` 명시 + 부재 시 안내
- `src/pipeline/tables.py` — `TableRecognizer(ocr, config)` + `model_dir_or_path` 명시 + 부재 시 안내
- `src/pipeline/pipeline.py` — `LayoutAnalyzer(self.cfg.layout)`, `TableRecognizer(self.engine, self.cfg.table)`
- `src/pipeline/convert/prepare_models.py` — layout/table 모델 다운로드+검증 추가(타깃 디렉터리별)
- `.gitignore` — 125MB 레이아웃 모델 제외(GitHub 100MB 한도), `slanet-plus.onnx`(7.5MB)는 예외 허용
- `tests/test_offline_models.py` — T1~T4

## 5. 테스트 매핑

`uv run python tests/test_offline_models.py`

- **T1** `test_config_wiring` → AC1 (경로=레포 로컬, sha256 형식) · 상시(모델/네이티브 불필요)
- **T2** `test_source_wiring` → AC2·AC3 (소스에 `model_dir_or_path=cfg.model_path`) · 상시
- **T3** `test_staged_integrity` → AC6 (스테이징 모델 sha256 일치, 미스테이징이면 안내 후 통과)
- **T4** `test_no_network_construct` → AC5·AC8 (소켓 차단 후 엔진 생성 성공; 네이티브 휠/모델
  없으면 SKIP) · 로컬/모델 필요

검증 결과(2026-06-26): T1·T2·T3 통과, T3 는 실제 스테이징 파일
(pp_doc_layoutv3.onnx 125MB·sha 일치, slanet-plus.onnx 7.5MB·sha 일치) 대상 통과.
네이티브 휠이 설치된 대상 머신에서 T4 가 실엔진 생성으로 오프라인을 최종 증명.

## 6. 운영 메모

| 항목 | 내용 |
|---|---|
| 모델 출처 | RapidLayout v1.2.0 / RapidTable v2.0.0 (ModelScope) — `prepare_models.py` 에 URL·sha256 고정 |
| 깃 관리 | `models/layout/`(125MB)는 커밋 금지(100MB 한도). 온라인에서 prepare 후 내부망 복사. `slanet-plus.onnx`(7.5MB)는 커밋 허용 |
| 표 내부 OCR | `use_ocr=True` 지만 `rapidocr` 미설치 → 내부 엔진 초기화만 건너뜀(다운로드 없음). `ocr_results` 주입으로 표 HTML 생성. rapidocr 를 설치하면 별도 OCR 모델 다운로드가 생기므로 **내부망에서는 설치하지 않는다** |
| 캐시 우회 검증 | rapid_layout/rapid_table 는 동일 파일이 sha256 일치 시 재다운로드를 생략. 본 작업은 캐시 의존을 없애고 경로를 명시해 이식성을 확보 |
