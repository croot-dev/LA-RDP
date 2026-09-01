import type { ConnectionRow } from "@/lib/api/connections";
import type { Scan } from "@/lib/api/scans";

/** Job 생성 화면의 Source 하나. 스캔 하나에 대응. */
export type JobSource = {
  /** 화면 전용 식별자. */
  key: string;
  connection: ConnectionRow;
  /** 수집 시작 경로. */
  path: string;
  scan: Scan | null;
};

/** Source 행의 표시 상태. */
export type SourceState = "pending" | "scanning" | "done" | "failed" | "cancelled";

/** 스캔 완료로 항목 선택이 가능한 Source. */
export type ScannedSource = JobSource & { scan: Scan };

// status 는 자유 문자열. 동일 의미의 표기를 함께 수용.
const DONE = new Set(["done", "succeeded", "success", "completed"]);
const FAILED = new Set(["failed", "error"]);
const CANCELLED = new Set(["cancelled", "canceled"]);

/** 스캔 status 를 화면 상태로 변환. 모르는 값은 진행 중으로 간주. */
export function sourceState({ scan }: JobSource): SourceState {
  if (!scan) return "pending";

  const status = scan.status.toLowerCase();
  if (DONE.has(status)) return "done";
  if (FAILED.has(status)) return "failed";
  if (CANCELLED.has(status)) return "cancelled";
  return "scanning";
}

/** 폴링 종료 가능 상태 여부. */
export function isSettled(source: JobSource) {
  const state = sourceState(source);
  return state === "done" || state === "failed" || state === "cancelled";
}

const STATE_LABELS: Record<SourceState, string> = {
  pending: "대기",
  scanning: "스캔중",
  done: "완료",
  failed: "실패",
  cancelled: "취소됨",
};

/** 상태 배지 표기. */
export function sourceStateLabel(state: SourceState) {
  return STATE_LABELS[state];
}

/**
 * 요약 열에 표시할 문구.
 *
 * @param formatSize - 바이트를 표시용 문자열로 변환하는 함수.
 */
export function sourceSummary(source: JobSource, formatSize: (bytes: number) => string) {
  const scan = source.scan;
  if (!scan) return "-";

  const state = sourceState(source);
  if (state === "scanning") return "스캔 진행중";
  if (state === "failed") return scan.error || "스캔 실패";
  if (state === "cancelled") return "취소됨";
  return `${scan.item_count}개 항목 (${formatSize(scan.total_bytes)})`;
}

/** 스캔 완료된 Source 만 추출. */
export function scannedSources(sources: JobSource[]): ScannedSource[] {
  return sources.filter(
    (source): source is ScannedSource => source.scan !== null && sourceState(source) === "done",
  );
}

/** 동일 Connection·경로의 중복 여부. */
export function isDuplicateSource(sources: JobSource[], connectionId: string, path: string) {
  const needle = normalizePath(path);
  return sources.some(
    (source) =>
      String(source.connection.connection_id) === connectionId &&
      normalizePath(source.path) === needle,
  );
}

/** 유형별 경로 기본값. FTP 는 디렉터리, PostgreSQL 은 스키마 이름. */
const DEFAULT_PATHS: Record<string, string> = {
  ftp: "/",
  sftp: "/",
  postgres: "public",
  postgresql: "public",
};

/** 유형별 시작 경로 기본값. 미등록 유형은 빈 문자열. */
export function defaultPathFor(connectionType: string) {
  return DEFAULT_PATHS[connectionType.toLowerCase()] ?? "";
}

/** 경로 자리에 스키마 이름을 받는 유형 여부. */
export function usesSchemaPath(connectionType: string) {
  return connectionType.toLowerCase().startsWith("postgres");
}

/** Connection 의 경로 접두사(`base_path`). 미설정이거나 루트면 빈 문자열. */
export function pathPrefixOf(connection: ConnectionRow): string {
  if (usesSchemaPath(connection.connection_type)) return "";

  const config = connection.config ?? {};
  const base = typeof config.base_path === "string" ? config.base_path.trim() : "";
  if (!base || base === "/") return "";
  return base.replace(/\/+$/, "");
}

/** 접두사와 입력 경로의 결합. 서버 전송값. */
export function joinPath(prefix: string, path: string) {
  const tail = path.trim().replace(/^\/+/, "");
  if (!prefix) return path.trim();
  return tail ? `${prefix}/${tail}` : prefix;
}

/** 경로 비교용 정규화. 끝의 `/` 제거, 빈 값은 `/`. */
export function normalizePath(path: string) {
  const trimmed = path.trim();
  if (!trimmed) return "/";
  return trimmed.length > 1 ? trimmed.replace(/\/+$/, "") : trimmed;
}

/** 스캔 중인 Source 존재 여부. */
export function isScanning(sources: JobSource[]) {
  return sources.some((source) => sourceState(source) === "scanning");
}

/** 다음 단계 진행 가능 여부. 실패한 Source 혼재는 무방. */
export function canProceed(sources: JobSource[], jobName: string, selectedCount: number) {
  if (!jobName.trim()) return false;
  if (isScanning(sources)) return false;
  if (scannedSources(sources).length === 0) return false;
  return selectedCount > 0;
}
