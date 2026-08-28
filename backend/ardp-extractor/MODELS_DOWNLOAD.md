# 모델 다운로드 안내 (내부망 배포용)

이 패키지에는 **모델 바이너리(.onnx)가 포함되어 있지 않습니다.** 용량(특히 레이아웃
모델 125MB)과 GitHub 100MB 한도 때문에, 모델은 디렉토리 구조만 유지하고 아래 링크로
별도 내려받습니다. 인터넷 되는 PC 에서 한 번 받아 **내부망으로 복사**하면 됩니다.

## 1. 자동 다운로드 (권장)

인터넷 되는 PC 에서:

```powershell
uv sync --group convert
uv run --group convert python -m pipeline.convert.prepare_models   # 5개 모델 일괄 다운로드 + SHA256 검증
uv run --group convert python -m pipeline.convert.extract_dict      # dict 가 없을 때만
```

받은 `models/` 디렉토리 전체를 내부망의 같은 위치에 복사하세요.

## 2. 수동 다운로드 (자동이 막힐 때)

아래 파일을 받아 표의 **대상 경로**에 그대로 둡니다. 받은 뒤 SHA256 을 반드시 검증하세요.

| 모델 | 대상 경로 | 크기 | 다운로드 URL |
|---|---|---|---|
| 텍스트 검출(DB) | `models/onnx/det.onnx` | ~4.8MB | <https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.8.0/onnx/PP-OCRv5/det/ch_PP-OCRv5_det_mobile.onnx> |
| 각도(180°) 분류 | `models/onnx/cls.onnx` | ~1.0MB | <https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.8.0/onnx/PP-OCRv5/cls/ch_PP-LCNet_x0_25_textline_ori_cls_mobile.onnx> |
| 한국어 인식(CTC) | `models/onnx/rec_korean.onnx` | ~13.5MB | <https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.8.0/onnx/PP-OCRv5/rec/korean_PP-OCRv5_rec_mobile.onnx> |
| 표 인식(RapidTable) | `models/table/slanet-plus.onnx` | ~7.5MB | <https://www.modelscope.cn/models/RapidAI/RapidTable/resolve/v2.0.0/slanet-plus.onnx> |
| 레이아웃 분석(RapidLayout) | `models/layout/pp_doc_layoutv3.onnx` | **~125MB** | <https://www.modelscope.cn/models/RapidAI/RapidLayout/resolve/v1.2.0/onnx/pp_doc_layout/pp_doc_layoutv3.onnx> |

### SHA256 (무결성 검증)

```
det.onnx              4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae
cls.onnx              54379ae5174d026780215fc748a7f31910dee36818e63d49e17dc598ecc82df7
rec_korean.onnx       cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b
slanet-plus.onnx      d57a942af6a2f57d6a4a0372573c696a2379bf5857c45e2ac69993f3b334514b
pp_doc_layoutv3.onnx  250dbad1dfb9e4983fab75e1bf5085cd56ec3f41d5c7d0f8623ec74856e7aa67
```

PowerShell 검증 예:

```powershell
Get-FileHash models\layout\pp_doc_layoutv3.onnx -Algorithm SHA256
```

## 3. dict (텍스트 사전)

`dicts/korean_v5_dict.txt` (11,945자) 는 인식 모델과 짝을 이루며 **이 패키지에 포함**되어
있습니다. 별도 다운로드가 필요 없습니다. (없을 경우에만 `extract_dict` 실행)

## 4. 오프라인 동작 확인

모델을 제자리에 둔 뒤, 인터넷 없이도 동작하는지 검증:

```powershell
uv run python tests/test_offline_models.py
```

> 배경·설계: `docs/URD/URD-OFF-001-offline-models.md`
> 코드는 `config` 의 로컬 경로를 `model_dir_or_path` 로 명시하므로, 위 파일들만 제자리에
> 있으면 런타임에 외부 다운로드를 시도하지 않습니다. 표 내부 OCR 의 추가 다운로드를 막기
> 위해 내부망에서는 `rapidocr` 를 설치하지 마세요.
