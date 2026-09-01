import type { ConnectionRow } from "@/lib/api/connections";
import type { Scan, Spec } from "@/lib/api/jobs.schema";

/**
 * Job 생성 화면이 다루는 Source 하나. spec 하나에 대응한다.
 *
 * @remarks
 * 계약(`spec.connection_id`)이 Connection 을 하나만 받아 Source 마다 spec 을 만든다.
 */
export type JobSource = {
  /** 화면에서만 쓰는 식별자. spec 생성 전에도 행을 그린다. */
  key: string;
  connection: ConnectionRow;
  /** 수집을 시작할 경로. 비어 있으면 원천의 기본 경로. */
  path: string;
  spec: Spec | null;
  scan: Scan | null;
};

/** Source 행에 표시할 상태. */
export type SourceState = "pending" | "scanning" | "done" | "failed" | "cancelled";

/** 스캔이 끝나 파일을 고를 수 있는 Source. */
export type ScannedSource = JobSource & { spec: Spec };

export function sourceState({ scan }: JobSource): SourceState {
  if (!scan) return "pending";
  if (scan.state === "running") return "scanning";
  return scan.state;
}

const STATE_LABELS: Record<SourceState, string> = {
  pending: "대기",
  scanning: "스캔중",
  done: "완료",
  failed: "실패",
  cancelled: "취소됨",
};

export function sourceStateLabel(state: SourceState) {
  return STATE_LABELS[state];
}

/**
 * 요약 열에 표시할 문구.
 *
 * @param formatSize - 바이트를 읽을 수 있는 문자열로 바꾸는 함수.
 */
export function sourceSummary(source: JobSource, formatSize: (bytes: number) => string) {
  const scan = source.scan;
  if (!scan) return "-";
  if (scan.state === "running") return "스캔 진행중";
  if (scan.state === "failed") return scan.error || "스캔 실패";
  if (scan.state === "cancelled") return "취소됨";
  return `${scan.summary.files}개 파일 (${formatSize(scan.summary.total_bytes)})`;
}

/** 스캔이 끝난 Source 만 추린다. */
export function scannedSources(sources: JobSource[]): ScannedSource[] {
  return sources.filter(
    (source): source is ScannedSource => source.spec !== null && source.scan?.state === "done",
  );
}

/** 같은 Connection 의 같은 경로가 이미 있는지. */
export function isDuplicateSource(sources: JobSource[], connectionId: string, path: string) {
  const needle = normalizePath(path);
  return sources.some(
    (source) =>
      String(source.connection.connection_id) === connectionId &&
      normalizePath(source.path) === needle,
  );
}

/** 경로 비교용으로 다듬는다. 끝의 `/` 를 떼고, 빈 값은 `/` 로 본다. */
export function normalizePath(path: string) {
  const trimmed = path.trim();
  if (!trimmed) return "/";
  return trimmed.length > 1 ? trimmed.replace(/\/+$/, "") : trimmed;
}

/** 스캔 중인 Source 가 하나라도 있는지. */
export function isScanning(sources: JobSource[]) {
  return sources.some((source) => source.scan?.state === "running");
}

/**
 * 다음 단계로 갈 수 있는지.
 *
 * @remarks
 * 실패한 Source 가 섞여 있어도 스캔이 끝난 Source 가 있으면 진행할 수 있다.
 */
export function canProceed(sources: JobSource[], jobName: string, selectedCount: number) {
  if (!jobName.trim()) return false;
  if (isScanning(sources)) return false;
  if (scannedSources(sources).length === 0) return false;
  return selectedCount > 0;
}
