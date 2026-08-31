# 의사결정 기록 (ADR 요약)

설정 과정에서 막힌 길과 그 우회 결정을 기록한다. 동일 환경에서 재현 시 참고.

## 환경 제약 (전제)
- 개발 PC = **Windows**(PC방, Ghost 복원 환경 → **재부팅 금지**). 배포처 = 내부망 **Linux**.
- **Python 3.11** 고정, **uv** 로 관리.
- 추론 HW = **CPU 만**. 입력 = 스캔/이미지 PDF + Office(docx/xlsx/pptx). 언어 = 한국어 + 영어.

## D1. paddleocr 버전: 2.0.0 요청 → **2.10.0 채택**
- `paddleocr==2.0.0` 은 PyPI 에 존재하지 않음(최초 릴리스 2.0.1).
- `paddleocr==2.0.1` 은 `opencv-python==4.2.0.32` 하드핀 → cp311 wheel 없음 → py3.11 설치 불가.
  추가로 paddle.fluid(구 API) 의존 → paddle 3.x 와 비호환, 구 paddle 도 py3.11 wheel 없음.
- → **2.x 마지막 버전 `paddleocr==2.10.0`** 채택: py3.11 + paddlepaddle 3.x 호환, 구포맷 모델 지원.
- 주의: 설치 해석 과정에서 `setuptools` 가 제거되어 paddle import 실패 → convert 그룹에 `setuptools` 명시.

## D2. PP-OCRv5 ONNX 변환: Windows 불가 → **사전변환 ONNX 다운로드**
- PP-OCRv5 모델은 PaddleOCR 3.x/PaddleX 에서 **PIR(`inference.json`)** 포맷으로 배포.
- `paddle2onnx 1.3.1`(Windows 에서 설치 가능한 마지막) 은 PIR 파싱 실패(테스트로 확인).
- `paddle2onnx 2.x` 는 PIR 지원하나 **Windows wheel 없음**(Linux/macOS 만).
- WSL/Docker 로 Linux paddle2onnx 2.x 를 쓰는 길 → 둘 다 Windows 기능 활성화 + **재부팅** 필요 → PC방 환경상 불가.
- → RapidOCR v3.8.0 가 공식 배포하는 **사전변환 PP-OCRv5 ONNX**(동일 모델) 다운로드 + SHA256 검증 사용.
  `src/pipeline/convert/prepare_models.py` 로 재현. (PP-OCRv4 로 자체변환하는 길도 있었으나 v5 정확도 우선)

## D3. dictionary: **inference.yml 에서 추출**
- 인식 모델과 dict 가 어긋나면 글자가 전부 밀린다.
- PaddleX 가 받은 동일 모델 `korean_PP-OCRv5_mobile_rec/inference.yml` 의 `PostProcess.character_dict`
  를 추출 → 모델과 100% 일치 보장(11,945자). `src/pipeline/convert/extract_dict.py`.
- 모델 출력 11947 클래스로 역산: blank(1)+dict(11945)+space(1) → `use_space_char=True` 확정.

## D4. 추론 런타임: **onnxruntime 만, paddle 제외**
- 내부망 배포 경량화 + 변환/추론 분리. 추론 코드(`ocr/`,`docs/`)는 paddle 을 import 하지 않음.
- paddlepaddle/paddleocr/paddle2onnx 는 `convert` 의존성 그룹(준비 전용)으로 격리.

## D5. PDF 렌더: **pypdfium2**
- poppler 외부 바이너리 불필요(순수 wheel) → 오프라인/내부망 친화적. `pdf2image`(poppler 의존) 대신 채택.

## 검증 결과
- 합성 한글/영문 이미지 4줄 100% 정확(신뢰도 0.96~0.99).
- 실제 증권 리서치 리포트 PDF: 7페이지 / 1231줄, 본문·영문·금액·이메일 정확.
- docx/xlsx/pptx: 네이티브 텍스트 + 박힌 이미지 OCR 동시 동작 확인.

## 미해결 / 후속
- 내부망 Linux 용 **런타임 wheel 오프라인 번들** 작성(미작업).
- **문서 구조 분석**(표/그림 위치 + 표 구조 파싱) 검토 → [STRUCTURE.md](STRUCTURE.md).
