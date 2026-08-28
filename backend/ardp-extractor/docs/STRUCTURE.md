# 문서 구조 분석 검토 (PP-StructureV3)

> 질문: PP-StructureV3 를 쓰면 문서 내 표/이미지의 **위치 정보 + 파싱 정보**를
> 더 잘 얻을 수 있지 않을까?

**결론: 맞다.** 구조 분석은 평문 OCR 이 못 주는 "표 위치·셀 구조·그림 영역·읽기 순서"
를 주는 정확한 도구다. 다만 **풀 PP-StructureV3 는 현재 제약(재부팅 불가 / onnxruntime-only /
내부망 Linux)과 충돌**하므로, 동일 능력을 ONNX 로 얻는 우회 경로를 권장한다.

## PP-StructureV3 가 주는 것
- **레이아웃 검출**: 제목/본문/표/그림/머리말/꼬리말 등 영역 + bbox
- **표 인식**: 표 구조 복원 → HTML + 셀 박스 + 논리적 행/열 좌표
- **수식/도장/차트** 인식(옵션), **다단 읽기 순서** 복원, **Markdown/JSON** 출력

즉 "표·이미지 location + 파싱"이라는 목표에 정확히 부합.

## 제약과의 충돌
- 풀 파이프라인은 **PaddleOCR 3.x / PaddleX** 위에서 동작 → **paddlepaddle 런타임 필요**
  (우리는 추론을 onnxruntime-only 로 유지하기로 결정, [DECISIONS.md](DECISIONS.md) D4).
- 구성 모델들이 PP-OCRv5 세대 = **PIR 포맷** → Windows 자체 ONNX 변환 불가([DECISIONS.md](DECISIONS.md) D2).
- paddle 런타임은 **Linux 에는 설치 가능**하므로, "배포처에 paddle 허용" 으로 정책을 바꾸면
  풀 PP-StructureV3 도 선택지가 된다(무겁고 의존성 큼).

## 권장 경로 — ONNX 구조 모듈 추가 (현 아키텍처 유지)
우리가 OCR 에서 한 것과 같은 패턴: **사전변환 ONNX + onnxruntime**.

| 능력 | 컴포넌트 | 출력 | 비고 |
|---|---|---|---|
| 레이아웃 검출 | **RapidLayout** (PP-DocLayout/-V3 ONNX) | 영역 라벨 + bbox | 표/그림/제목/본문 위치 |
| 표 구조 인식 | **RapidTable** (SLANet/SLANeXt ONNX) | 표 HTML + 셀 박스 + 행/열 | 기존 OCR 텍스트 재사용 |
| 텍스트 | (기존) PP-OCRv5 det/rec | 라인 텍스트 + 박스 | 이미 구현됨 |

제안 통합 흐름:
```
페이지 이미지
   └► RapidLayout ──► 영역들 {label, bbox}
          ├─ table  ─► 영역 크롭 ─► RapidTable(+OCR) ─► HTML/셀
          ├─ figure ─► 영역 크롭 저장(위치 메타) + (옵션) 캡션 OCR
          └─ text/title ─► 기존 OCR 엔진 ─► 텍스트
   └► 읽기 순서 정렬 ──► 통합 JSON/Markdown (요소별 bbox 포함)
```

장점: 재부팅 불필요, onnxruntime-only 유지, 내부망 Linux 그대로 배포, paddle 의존 없음.
단점: 풀 PP-StructureV3 대비 수식/도장/차트·정교한 읽기순서는 약함(필요 시 모델 추가).

## 의사결정 필요
1. **경로 A (권장)**: RapidLayout + RapidTable ONNX 를 파이프라인에 통합 (제약 유지).
2. **경로 B**: 내부망 Linux 에 paddle 허용 → 풀 PP-StructureV3 채택 (최고 기능, 무거움).
3. **경로 C**: 현행 평문 OCR 유지, 구조는 보류.

산출물 스키마(공통 제안): 페이지별 `elements: [{type, bbox, text|html|image_path, order}]`
→ 표는 html, 그림은 잘라낸 이미지 경로 + bbox, 텍스트는 라인.

## 참고 링크
- PP-StructureV3 (PaddleX 문서): https://paddlepaddle.github.io/PaddleX/3.5/en/pipeline_usage/tutorials/ocr_pipelines/PP-StructureV3.html
- OnnxOCR (paddle 탈피, RapidTable/RapidLayout 통합): https://github.com/jingsongliujing/OnnxOCR
- RapidLayout / PP-Structure ONNX: https://huggingface.co/Desperado-JT/RapidLayout-PP-Structure
- PP-DocLayoutV3 ONNX: https://huggingface.co/AlexTransformer/PP-DocLayoutV3-onnx
