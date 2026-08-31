# pipeline — 내부망 문서 OCR 파이프라인 (PP-OCRv5 → ONNX, ko+en, CPU)

스캔/이미지 PDF 및 Office 문서(.docx/.xlsx/.pptx)에서 텍스트를 추출하는 OCR 파이프라인.

- **추론(내부망, Linux, CPU)**: `onnxruntime` + `.onnx` + dict 만 사용 (**paddlepaddle 불필요**)
- **모델**: PP-OCRv5 (검출/방향분류/한국어 인식). 한국어 dict 가 한글+영문+숫자 커버

## 왜 이 구조인가 (의사결정 기록)
- Python 3.11 + uv 환경. 배포처는 내부망 **Linux**, 변환/준비는 인터넷 되는 개발 PC.
- PP-OCRv5 는 PIR(`inference.json`) 포맷이라 Windows 용 `paddle2onnx 1.3.1` 로 변환 불가
  (`paddle2onnx 2.x` 는 Windows wheel 없음, WSL/Docker 는 재부팅 필요로 제외).
  → **RapidOCR 가 공식 배포하는 사전변환 PP-OCRv5 ONNX**(동일 모델) 사용.
- dict 는 PaddleX 가 받은 동일 모델 `inference.yml` 에서 추출 → 모델과 100% 일치 (11,945자).
- 모델 출력 클래스 11947 = `blank(1) + dict(11945) + space(1)`, CTC greedy 디코딩.

## 구조
```
models/onnx/      det.onnx / cls.onnx / rec_korean.onnx  (PP-OCRv5)
dicts/            korean_v5_dict.txt  (11,945자, ko+en+숫자+기호)
data/input/       입력 문서
data/output/      결과 (.txt, --json 시 .json)
src/pipeline/
  config.py       모델 경로 + OCR 하이퍼파라미터
  ocr/            onnxruntime 추론: detector(DB) / classifier / recognizer(CTC) / engine
  docs/           문서 로더: pdf(pypdfium2), office(docx/xlsx/pptx)
  pipeline.py     로더 + 엔진 결합
  cli.py          진입점
  convert/        (개발 PC 전용) 모델 준비 스크립트
    prepare_models.py  PP-OCRv5 ONNX 다운로드 + SHA256 검증
    extract_dict.py    inference.yml -> korean_v5_dict.txt
```

## 사용

### 1) 모델 준비 (개발 PC, 인터넷 필요, 1회)
```powershell
uv sync --group convert
# (a) PP-OCRv5 한국어 모델을 받아 dict 추출용 inference.yml 확보
uv run --group convert python -c "from paddleocr import PaddleOCR; PaddleOCR(lang='korean')"
# (b) ONNX 3종 다운로드 + 검증
uv run --group convert python -m pipeline.convert.prepare_models
# (c) dict 추출
uv run --group convert python -m pipeline.convert.extract_dict
```

### 2) OCR 실행 (런타임만, paddle 불필요)
```powershell
uv run python -m pipeline.cli data\input\sample.pdf --json
# 여러 파일 / 형식
uv run python -m pipeline.cli "data\input\*.pdf" "data\input\*.docx" --out data\output
```
옵션: `--dpi 200`(PDF 렌더 해상도), `--no-cls`(각도분류 끔), `--threads N`, `--quiet`.

### 3) 구조화 파싱 (`parse`) — document.json/md + chunks + 표/그림 + XBRL
레이아웃 인식 기반으로 문서를 구조화해 RAG/검색용 산출물을 만든다.
```powershell
# PDF: 렌더 → 레이아웃 검출 → 영역별 [텍스트=OCR, 표=RapidTable, 그림=크롭]
uv run python -m pipeline.cli parse data\input\sample.pdf -o outputs

# XBRL: DART IFRS 패키지(.xbrl 파일 / 디렉터리 / zip) → 재무제표 본문 표 + 원천 fact
uv run python -m pipeline.cli parse "data\input\<회사>_원문XBRL" -o outputs
```
산출물 `outputs/<document_id>/`:
- `document.json` — DocumentResult 원본(페이지/블록/표/semantic unit)
- `document.md` — 사람이 보는 Markdown(섹션/표/그림)
- `chunks.jsonl` — semantic 청크(추적 메타 포함)
- `validation.json` — 검증 리포트/메트릭
- `assets/` — 표·그림 크롭 PNG (PDF 경로)
- `xbrl_facts.jsonl` — **(XBRL 전용) 원천 fact 단위 구조화 데이터**

> **XBRL 은 문서가 아니라 데이터다.** 표(Markdown/HTML)는 사람이 보는 파생 산출물이고,
> 원천은 fact 단위(`concept/context/dimension/unit/decimals/nil/value`)로 `xbrl_facts.jsonl`
> 에 보존된다. fact↔linkbase 매칭은 expanded QName(`{namespace}local`) 기준. 본문 표는
> 재무제표 role(D[2-6]xxxxx)만 statement type(instant/duration)·C/S축 규칙으로 렌더링하며,
> 자체 lxml 로 보안 옵션(외부 entity/네트워크 차단)을 적용해 파싱한다(arelle 불필요).
> 미구현(후속): 자본변동표 구성요소 열 매트릭스, 주석(D8xxxxx) 표, calculation linkbase 검증.

## 내부망(Linux) 배포
1. `models/`, `dicts/`, `src/`, `pyproject.toml`, `uv.lock` 복사
2. 런타임 wheel 을 Linux 용으로 미리 받아 함께 반입 (아래)
3. 내부망에서 `uv sync`(convert 그룹 제외) 후 `uv run python -m pipeline.cli ...`

런타임은 `onnxruntime, numpy>=2, opencv-python-headless, pillow, pypdfium2,
pyclipper, shapely, python-docx, openpyxl, python-pptx, rapid-layout, rapid-table,
lxml`(=`[project].dependencies`) 만 필요.
paddlepaddle/paddleocr/paddle2onnx 는 **준비 단계 전용**이라 배포에 불필요.
