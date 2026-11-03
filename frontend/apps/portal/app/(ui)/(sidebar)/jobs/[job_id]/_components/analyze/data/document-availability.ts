import { semanticId } from "./documents";
import type { AnalysisDocument } from "./types";

const STATES = {
  ready: {
    label: "조회 가능",
    tone: "success",
    available: true,
  },
  pending: {
    label: "분석 대기",
    tone: "waiting",
    available: false,
  },
  running: {
    label: "분석 중",
    tone: "running",
    available: false,
  },
  failed: {
    label: "분석 실패",
    tone: "error",
    available: false,
  },
  aborted: {
    label: "분석 중지",
    tone: "waiting",
    available: false,
  },
  notAnalyzed: {
    label: "미분석",
    tone: "waiting",
    available: false,
  },
  empty: {
    label: "항목 없음",
    tone: "waiting",
    available: false,
  },
  error: {
    label: "조회 오류",
    tone: "error",
    available: null,
  },
  unknown: {
    label: "확인 필요",
    tone: "review",
    available: null,
  },
} as const;

/** 목록 조회 시 받은 최신 실행 정보만 사용한다. 확인 전인 산출물을 미분석으로 단정하지 않는다. */
export function documentAnalysisAvailability(document: AnalysisDocument) {
  const run = document.semanticRun;
  if (!run)
    return document.lineage.lineage_coverage === "EXPLICIT"
      ? STATES.notAnalyzed
      : { ...STATES.unknown };

  // 이전 manifest가 남아 있더라도 최신 실행 상태를 우선한다.
  switch (run.status) {
    case "REGISTERED":
    case "REQUESTED":
    case "STANDBY":
      return STATES.pending;
    case "RUNNING":
      return STATES.running;
    case "FAILED":
      return STATES.failed;
    case "ABORTED":
      return STATES.aborted;
    case "COMPLETED":
      if (document.error) return STATES.error;
      if (document.manifest && document.manifest.status !== "COMPLETED") return STATES.unknown;
      if (!semanticId(document)) return STATES.unknown;
      if (document.manifest?.itemCount === 0) return STATES.empty;
      return STATES.ready;
    default:
      return STATES.unknown;
  }
}
