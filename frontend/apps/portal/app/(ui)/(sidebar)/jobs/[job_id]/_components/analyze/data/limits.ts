/** 화면별 상한. 문서 수뿐 아니라 노드·연결선 수를 함께 제한한다. */
export const DEFAULT_NODE_LIMIT = 50;
export const MANIFEST_EAGER_LIMIT = 100;
export const MAX_GRAPH_NODES = 150;
export const MAX_GRAPH_EDGES = 300;
/** 모든 노드에 라벨을 표시하는 노드 수 상한. 넘으면 일부 노드만 라벨 표시. */
export const NODE_LABEL_LIMIT = 30;
/** 말단 항목 묶음을 시작하는 항목 수. 노드 라벨을 다 표시하지 못하는 시점과 일치. */
export const RELATION_GROUP_NODE_THRESHOLD = NODE_LABEL_LIMIT;
export const RELATION_GROUP_EDGE_THRESHOLD = 45;
export const RELATION_GROUP_MIN_SIZE = 4;
export const GRAPH_EXPANSION_SIZE = 25;
export const MEANING_LIST_PAGE_SIZE = 25;
export const RELATION_DEPTHS = [1, 2, 3] as const;

export function relationDepth(value?: number) {
  return RELATION_DEPTHS.find((depth) => depth === value) ?? 1;
}
