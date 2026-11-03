import type { LineageDocument, LineageRun } from "@/lib/api/lineage";

export const ITEM_RELATION_LABELS: Record<string, string> = {
  repeats: "반복",
  supports: "지지",
  refutes: "반박",
  qualifies: "조건·한정",
  contradicts: "상충",
  same_as: "동일",
  about: "관련",
  asserted_by: "주장 주체",
  answers: "응답",
};
/** 의미 항목 유형의 이름과 색. 키 순서가 유형 정렬 순서. */
const ITEM_TYPES: Record<string, { label: string; color: string }> = {
  claim: { label: "주장", color: "#A78BFA" },
  evidence: { label: "근거", color: "#F59E0B" },
  term: { label: "용어", color: "#6366F1" },
  entity: { label: "개체", color: "#06B6D4" },
  field: { label: "필드", color: "#34B399" },
  brief: { label: "요약", color: "#94A3B8" },
};
/** 유형 정렬 순서. 여기에 없는 유형은 맨 뒤로 정렬. */
export const ITEM_TYPE_ORDER = Object.keys(ITEM_TYPES);
export const itemTypeLabel = (type: string) => ITEM_TYPES[type]?.label ?? type;
export const itemTypeColor = (type: string) => ITEM_TYPES[type]?.color ?? "#94A3B8";
/** 요약(`brief`)이 아닌 의미 항목 여부. 요약은 그래프·목록 대상이 아니기 때문. */
export const isMeaning = (item: { type: string }) => item.type !== "brief";

const ITEM_NODE_PREFIX = "item:";
/** 의미 항목의 그래프 노드 ID. 문서 노드 ID와 겹침 방지. */
export const itemNodeId = (id: string) => `${ITEM_NODE_PREFIX}${id}`;
export const itemIdOf = (nodeId: string) => nodeId.slice(ITEM_NODE_PREFIX.length);
export const DOMAIN_LABELS: Record<string, string> = {
  technology: "기술",
  industry: "산업",
  business_function: "업무",
};
export interface Domain {
  id: string;
  axis: string;
  code: string;
  name: string;
}
export interface MeaningItem {
  id: string;
  docId: string;
  section: string | null;
  type: string;
  text: string;
  description: string | null;
  domains: Domain[];
  relations: { predicate: string; targetType: string; targetId: string }[];
  sources: { id: string; type: string; page: number | null }[];
}
export interface Manifest {
  docId: string;
  status: string;
  sectionIds: string[];
  itemCount: number;
  startedAt: string | null;
  endedAt: string | null;
  model: string | null;
}
export interface AnalysisDocument {
  id: string;
  name: string;
  lineage: LineageDocument;
  semanticRun: LineageRun | null;
  manifest: Manifest | null;
  /** 실행 계보가 제공하는 의미 문서 ID. 상세 manifest는 선택 시 조회할 수 있다. */
  docId?: string | null;
  error: string | null;
}
export interface AnalysisData {
  documents: AnalysisDocument[];
  warnings: string[];
  total: number;
}
export interface Validation {
  status: string;
  invalid: number | null;
  valid: number | null;
  issues: { itemId: string | null; reason: string; code: string }[];
}
export interface GraphNode {
  id: string;
  label: string;
  kind: "document" | "item";
  itemType?: string;
  depth?: number;
}
export interface MeaningGroup {
  type: string;
  label: string;
  total: number;
  nodeIds: string[];
}
export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  label: string;
  kind: "contains" | "meaning";
  directed: boolean;
  predicate?: string;
}
export interface RelationGroup {
  id: string;
  label: string;
  anchorId: string;
  predicate: string;
  incoming: boolean;
  nodeIds: string[];
  edgeIds: string[];
}
export interface AnalysisGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
  itemGroups?: MeaningGroup[];
  relationGroups?: RelationGroup[];
  omittedNodes?: number;
  omittedEdges?: number;
  exploration?: MeaningExploration;
}

export interface MeaningExploration {
  mode: "overview" | "items" | "type" | "search" | "item";
  type: string | null;
  query: string;
  itemId: string | null;
  depth: number;
  documentTotal: number;
  unconnected: number;
  total: number;
  shown: number;
  canExpand: boolean;
}
