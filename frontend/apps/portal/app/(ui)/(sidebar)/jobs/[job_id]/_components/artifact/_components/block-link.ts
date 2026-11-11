/** 산출물 상세 모달의 보기 방식. */
export type ArtifactView = "extract" | "semantic";

/**
 * 추출 결과 영역과 그 옆 영역(의미분석 결과)이 선택을 주고받는 연결.
 *
 * @remarks
 * 추출 화면이 만들어 옆 영역에 넘김. 옆 영역은 추출 화면의 내부 상태를 직접 알지 못함.
 */
export interface BlockLink {
  /** 추출 결과에서 선택된 블록. 없으면 `null` */
  blockId: string | null;
  /** 선택된 블록이 속한 추출 섹션 ID. 없으면 `null` */
  sectionId: string | null;
  /** 블록 선택이 일어날 때마다 증가. 같은 블록을 다시 선택한 경우도 구분 */
  version: number;
  /** 옆 영역이 펼쳐져 너비가 확정된 상태. 스크롤 위치 계산은 이때만 유효 */
  active: boolean;
  /**
   * 추출 결과에서 블록을 선택하고 그 위치로 이동.
   *
   * @returns 추출 결과에 없는 블록이면 `false`
   */
  onSelectBlock: (id: string) => boolean;
}
