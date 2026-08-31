"""파이프라인 설정 — 모델/사전 경로 및 OCR 하이퍼파라미터.

배포(내부망 Linux)에서도 동일하게 동작하도록 경로는 프로젝트 루트 기준 상대경로.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = ROOT / "models" / "onnx"
LAYOUT_DIR = ROOT / "models" / "layout"   # rapid_layout 모델(레포 로컬, 오프라인)
TABLE_DIR = ROOT / "models" / "table"     # rapid_table 모델(레포 로컬, 오프라인)
DICTS_DIR = ROOT / "dicts"


@dataclass
class DetConfig:
    model_path: Path = MODELS_DIR / "det.onnx"
    limit_side_len: int = 960          # 긴 변 기준 리사이즈 상한
    limit_type: str = "max"            # 'max' | 'min'
    thresh: float = 0.3                # 확률맵 이진화 임계값
    box_thresh: float = 0.6            # 박스 채택 점수 임계값
    unclip_ratio: float = 1.5          # 박스 팽창 비율
    max_candidates: int = 1000
    min_size: int = 3
    mean: tuple[float, float, float] = (0.485, 0.456, 0.406)
    std: tuple[float, float, float] = (0.229, 0.224, 0.225)


@dataclass
class ClsConfig:
    model_path: Path = MODELS_DIR / "cls.onnx"
    image_shape: tuple[int, int, int] = (3, 80, 160)  # 모델 고정 입력 (C,H,W)
    batch_num: int = 6
    thresh: float = 0.9                # 180도 판정 신뢰도 임계값
    label_list: tuple[str, str] = ("0", "180")


@dataclass
class RecConfig:
    model_path: Path = MODELS_DIR / "rec_korean.onnx"
    dict_path: Path = DICTS_DIR / "korean_v5_dict.txt"
    image_shape: tuple[int, int, int] = (3, 48, 320)  # (C,H,W) — W 는 동적
    batch_num: int = 6
    use_space_char: bool = True        # 모델 출력 클래스 = blank + dict + space
    drop_score: float = 0.5            # 이 점수 미만 결과는 버림


# ── 보조 모델: 레이아웃/표 (URD-OFF-001 오프라인) ──
# rapid_layout / rapid_table 은 기본적으로 첫 실행 시 ModelScope 에서 자체 .onnx 를
# site-packages 캐시로 내려받는다. 내부망(무인터넷) 배포에서 다운로드 시도 자체를
# 없애기 위해 모델을 레포 로컬(models/layout, models/table)에 두고 경로를 명시한다.
@dataclass
class LayoutConfig:
    # PP-DocLayoutV3 — RapidLayout 모델 (약 125MB)
    model_path: Path = LAYOUT_DIR / "pp_doc_layoutv3.onnx"
    sha256: str = "250dbad1dfb9e4983fab75e1bf5085cd56ec3f41d5c7d0f8623ec74856e7aa67"


@dataclass
class TableConfig:
    # SLANet-plus — RapidTable 모델 (약 7.5MB)
    model_path: Path = TABLE_DIR / "slanet-plus.onnx"
    sha256: str = "d57a942af6a2f57d6a4a0372573c696a2379bf5857c45e2ac69993f3b334514b"


@dataclass
class PipelineConfig:
    det: DetConfig = field(default_factory=DetConfig)
    cls: ClsConfig = field(default_factory=ClsConfig)
    rec: RecConfig = field(default_factory=RecConfig)
    layout: LayoutConfig = field(default_factory=LayoutConfig)
    table: TableConfig = field(default_factory=TableConfig)
    use_cls: bool = True               # 각도(180도) 보정 사용
    pdf_render_dpi: int = 200          # 스캔 PDF 렌더 해상도
    num_threads: int = 0               # onnxruntime intra-op 스레드 (0=자동)

    # ── 텍스트 레이어 fast-path (URD-OCR-001) ──
    # 'auto'  : 페이지에 정상 텍스트 레이어가 있으면 본문은 그대로 사용(OCR 생략),
    #           표·그림은 레이아웃 경로 유지, 추출이 깨지면 해당 단위만 OCR 폴백
    # 'force' : 항상 OCR (텍스트 레이어 무시) — 스캔본/검증용
    # 'off'   : 항상 텍스트 레이어만 사용(OCR 안 함) — 최고속, 위험(이미지 속 글자 누락)
    ocr_mode: str = "auto"
    text_layer_min_chars: int = 20       # 페이지 단위 텍스트레이어 채택 최소 글자수
    text_layer_max_garbage: float = 0.1  # 치환문자/제어문자 비율 상한(초과 시 깨짐 판정)
