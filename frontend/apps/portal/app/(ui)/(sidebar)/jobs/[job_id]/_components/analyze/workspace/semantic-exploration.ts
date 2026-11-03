import {
  DEFAULT_NODE_LIMIT,
  GRAPH_EXPANSION_SIZE,
  MAX_GRAPH_NODES,
  relationDepth,
} from "../data/limits";

interface Browse {
  query: string;
  visibleCount: number;
  hiddenTypes: string[];
}
export type MeaningSelection = { kind: "document" | "item" | "edge"; id: string } | null;
interface ExplorationSnapshot {
  browse: Browse;
  focus: { id: string; visibleCount: number; depth: number; hiddenTypes: string[] } | null;
  selected: MeaningSelection;
  listPage: number;
}
/**
 * 의미 분석 그래프의 탐색 상태.
 *
 * @remarks
 * 요약·목록은 한 화면이고 선택한 상세만 열고 닫는다. 상세 닫기는 그래프 이력을 변경하지 않는다.
 */
export interface SemanticExplorationState extends ExplorationSnapshot {
  documentId: string | null;
  history: ExplorationSnapshot[];
}
export type ExplorationAction =
  | { type: "search"; value: string }
  | { type: "inspect"; value: MeaningSelection }
  | { type: "focus"; id: string }
  | { type: "list-page"; page: number }
  | { type: "depth"; value: number }
  | { type: "toggle"; value: string }
  | { type: "expand" | "back" | "close-detail" | "reset" };

export function initialExploration(documentId: string | null): SemanticExplorationState {
  return {
    documentId,
    focus: null,
    selected: null,
    history: [],
    listPage: 1,
    browse: {
      query: "",
      visibleCount: DEFAULT_NODE_LIMIT,
      hiddenTypes: [],
    },
  };
}

/** 그래프 범위와 목록 페이지를 분리하고 상세 확인 중에는 탐색 위치를 유지한다. */
export function explorationReducer(
  previous: SemanticExplorationState,
  event: {
    documentId: string | null;
    action: ExplorationAction;
  },
): SemanticExplorationState {
  const state =
    previous.documentId === event.documentId ? previous : initialExploration(event.documentId);
  const { action } = event;
  switch (action.type) {
    case "reset":
      return initialExploration(event.documentId);
    case "close-detail":
      return state.selected ? { ...state, selected: null } : state;
    case "back":
      return state.history.length
        ? { ...state, ...state.history.at(-1)!, history: state.history.slice(0, -1) }
        : initialExploration(event.documentId);
    case "inspect":
      return { ...state, selected: action.value };
    case "list-page":
      return { ...state, selected: null, listPage: action.page };
    case "search":
      return {
        ...state,
        focus: null,
        selected: null,
        history: [],
        listPage: 1,
        browse: {
          query: action.value,
          visibleCount: DEFAULT_NODE_LIMIT,
          hiddenTypes: [],
        },
      };
    case "focus": {
      if (state.focus?.id === action.id) return state;
      const { browse, focus, selected, listPage } = state;
      return {
        ...state,
        history: [...state.history, { browse, focus, selected, listPage }],
        selected: { kind: "item", id: action.id },
        listPage: 1,
        focus: {
          id: action.id,
          visibleCount: DEFAULT_NODE_LIMIT,
          depth: state.focus?.depth ?? 1,
          hiddenTypes: [],
        },
      };
    }
    case "expand": {
      if (!state.focus) return state;
      const visibleCount = Math.min(
        MAX_GRAPH_NODES,
        state.focus.visibleCount + GRAPH_EXPANSION_SIZE,
      );
      return { ...state, focus: { ...state.focus, visibleCount } };
    }
    case "depth":
      return state.focus
        ? {
            ...state,
            listPage: 1,
            focus: { ...state.focus, depth: relationDepth(action.value) },
          }
        : state;
    case "toggle": {
      const context = state.focus ?? state.browse;
      const hiddenTypes = context.hiddenTypes.includes(action.value)
        ? context.hiddenTypes.filter((type) => type !== action.value)
        : [...context.hiddenTypes, action.value];
      return state.focus
        ? { ...state, selected: null, listPage: 1, focus: { ...state.focus, hiddenTypes } }
        : { ...state, selected: null, listPage: 1, browse: { ...state.browse, hiddenTypes } };
    }
  }
}
