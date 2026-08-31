# 로컬 실행 가이드 (Windows 개발 PC)

이 문서는 통합된 `cleansor` 파이프라인을 로컬에서 실행하기 위한 절차다.
샌드박스(Linux)에서 런타임 설치 + OCR + XBRL parse 까지 엔드투엔드 동작을 검증했다.

## 1. 사전 준비물 (직접 설치 2개)

| 항목 | 버전 | 설치 |
|---|---|---|
| Python | **3.11 고정** | <https://www.python.org/downloads/> (또는 uv 가 자동 설치) |
| uv | 최신 | PowerShell: `irm https://astral.sh/uv/install.ps1 \| iex` |

나머지 라이브러리는 `uv sync` 가 `uv.lock` 기준으로 자동 설치한다.

## 2. 의존성 설치 (런타임만 — paddle 불필요)

```powershell
cd C:\Users\seungsub\Claude\Projects\cleansor
uv sync
```

- 설치되는 것: `onnxruntime, numpy, opencv-python-headless, pillow, pypdfium2,
  pyclipper, shapely, python-docx, openpyxl, python-pptx, rapid-layout, rapid-table, lxml`
- 별도 시스템 패키지(poppler 등) 불필요 — PDF 는 pypdfium2 가 순수 파이썬으로 렌더.

## 3. 모델 / 사전 확인

| 파일 | 용도 | 깃 포함 |
|---|---|---|
| `models/onnx/det.onnx` | 텍스트 검출(DB) | ○ |
| `models/onnx/cls.onnx` | 각도(180°) 분류 | ○ |
| `models/onnx/rec_korean.onnx` | 한국어 인식(CTC) | ○ |
| `dicts/korean_v5_dict.txt` | 인식 dict (11,945자) | ○ |
| `models/table/slanet-plus.onnx` | 표 인식(RapidTable, 7.5MB) | ○ |
| `models/layout/pp_doc_layoutv3.onnx` | 레이아웃 분석(RapidLayout, **125MB**) | ✗ (prepare 필요) |

> OCR·표 모델과 dict 는 저장소에 포함된다. 단 **레이아웃 모델(125MB)은 GitHub 100MB
> 한도 때문에 커밋하지 않으므로**, `parse` 모드를 쓰기 전 인터넷 되는 PC 에서 한 번 받아
> 내부망으로 복사해야 한다(자세한 배경: `docs/URD/URD-OFF-001-offline-models.md`).
>
> ```powershell
> uv sync --group convert
> uv run --group convert python -m pipeline.convert.prepare_models  # OCR + layout + table 일괄
> uv run --group convert python -m pipeline.convert.extract_dict
> ```
>
> **오프라인(내부망) 주의:** `rapid_layout`/`rapid_table` 은 경로를 지정하지 않으면 첫
> 실행 때 ModelScope 에서 자체 모델을 받으려 한다. 본 프로젝트는 `config` 의 로컬 경로를
> 명시(`model_dir_or_path`)해 다운로드 시도를 제거했으므로, 위 파일들만 제자리에 있으면
> 인터넷 없이 동작한다. 표 내부 OCR 다운로드를 막기 위해 내부망에서는 `rapidocr` 를
> **설치하지 않는다.** 검증: `uv run python tests/test_offline_models.py`.

## 4. 실행

입력은 `data/input/`, 결과는 `data/output/` (둘 다 .gitignore 처리됨).

```powershell
# (1) 평문 OCR — 스캔 PDF / 이미지 / Office 문서
uv run python -m pipeline.cli data\input\sample.pdf --out data\output --json

# (2) 구조화 파싱 — 레이아웃 인식 → document.json/md + chunks + 표/그림
uv run python -m pipeline.cli parse data\input\sample.pdf -o data\output

# (3) XBRL — DART IFRS 패키지(.xbrl / 디렉터리 / zip) → 재무제표 + fact/claim
uv run python -m pipeline.cli parse "data\input\<회사>_원문XBRL" -o data\output
```

옵션: `--dpi 200`(PDF 렌더 해상도), `--no-cls`(각도분류 끔), `--threads N`, `--quiet`.

### OCR 모드 (속도/품질 — URD-OCR-001)
born-digital PDF(워드·PPT를 PDF로 변환한 문서 포함)는 텍스트 레이어를 그대로 써서 **수십 배 빠르고
정확**하다. 기본값은 `auto` 라 따로 줄 필요 없다.

```powershell
# auto(기본): 텍스트 레이어 우선, 깨지거나 스캔본이면 OCR 폴백
uv run python -m pipeline.cli parse data\input\sk_hynix_2026Q1.pdf -o data\output
# force: 항상 OCR (스캔본 강제/검증)
uv run python -m pipeline.cli parse data\input\scan.pdf -o data\output --ocr-mode force
# off: 텍스트 레이어만(최고속, 이미지 속 글자는 누락될 수 있음)
uv run python -m pipeline.cli data\input\born.pdf --out data\output --ocr-mode off
```

## 5. 동작 확인 (스모크 테스트)

저장소에 포함된 XBRL 픽스처로 빠르게 검증할 수 있다(폰트/이미지 불필요):

```powershell
uv run python -m pipeline.cli parse tests\fixtures\xbrl_minimal -o data\output
# 기대: facts 10 / claims 8 / chunks 2, data\output\xbrl-minimal-... 생성
```

단위 테스트:

```powershell
uv run python -m pytest tests -q
```

## 6. 환경변수

현재 추론 파이프라인은 환경변수가 **필요 없다.** 향후 외부데이터 수집(DART, Supabase 등)
단계에서 쓰며, 그때는 `.env.example` 을 복사해 `.env` 로 만든다:

```powershell
Copy-Item .env.example .env
```

`.env` 는 `.gitignore` 로 커밋이 차단되어 있다(프로젝트 규칙 #3).

## 7. 자주 만나는 문제

- **`tests/make_sample_pdf.py` 가 폰트 오류** — 이 스크립트는 `C:\Windows\Fonts\malgun.ttf`
  를 쓴다. Windows 에선 정상 동작, 다른 OS 에선 폰트 경로를 바꿔야 한다.
- **`uv sync` 가 hardlink 경고** — 캐시와 프로젝트가 다른 드라이브일 때 발생.
  `set UV_LINK_MODE=copy` 후 재시도하면 된다(동작에는 영향 없음).
- **Python 버전 오류** — 3.11 이외 버전은 거부된다(`requires-python = "==3.11.*"`).
  uv 가 3.11 을 자동으로 받아 쓰므로 보통 신경 쓸 필요 없다.
