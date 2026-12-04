/** 산출물 상세 모달의 보기 방식. */
export type ArtifactView = "extract" | "semantic";

/** 산출물 패널들이 공유하는 블록 선택. */
export interface BlockSelection {
  /** 선택된 블록. 없으면 `null` */
  blockId: string | null;
  /** 블록 선택이 일어날 때마다 1씩 증가. 같은 블록을 다시 선택한 경우도 구분 */
  version: number;
  /** 추출 결과 패널에서 선택한 블록의 위치로 이동할지 여부 */
  reveal: boolean;
}

/** 원본 · 추출 결과 · 의미분석 결과 패널의 공통 props. */
export interface ArtifactPanelProps {
  jobId: number;
  /** 패널이 표시할 산출물의 run */
  runId: string;
  selection: BlockSelection;
  /** 블록 선택. `reveal` 기본값은 `true` */
  onSelectBlock: (id: string | null, reveal?: boolean) => void;
}
