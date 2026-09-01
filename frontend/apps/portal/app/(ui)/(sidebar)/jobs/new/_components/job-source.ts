import type { ConnectionRow } from "@/lib/api/connections";
import type { Scan } from "@/lib/api/scans";

/** Job 생성 화면이 다루는 Source 하나. 스캔 하나에 대응한다. */
export type JobSource = {
  /** 화면에서만 쓰는 식별자. */
  key: string;
  connection: ConnectionRow;
  /** 수집을 시작할 경로. */
  path: string;
  scan: Scan | null;
};

/** Source 행에 표시할 상태. */
export type SourceState = "pending" | "scanning" | "done" | "failed" | "cancelled";

/** 스캔이 끝나 항목을 고를 수 있는 Source. */
export type ScannedSource = JobSource & { scan: Scan };

// status 는 자유 문자열이라 같은 뜻의 표기를 함께 받는다.
const DONE = new Set(["done", "succeeded", "success", "completed"]);
const FAILED = new Set(["failed", "error"]);
const CANCELLED = new Set(["cancelled", "canceled"]);

/** 스캔 status 를 화면 상태로. 모르는 값은 진행 중으로 본다. */
export function sourceState({ scan }: JobSource): SourceState {
  if (!scan) return "pending";

  const status = scan.status.toLowerCase();
  if (DONE.has(status)) return "done";
  if (FAILED.has(status)) return "failed";
  if (CANCELLED.has(status)) return "cancelled";
  return "scanning";
}

/** 폴링을 멈출 수 있는 상태인지. */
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

/** 상태 배지에 쓸 한국어 이름. */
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

  const state = sourceState(source);
  if (state === "scanning") return "스캔 진행중";
  if (state === "failed") return scan.error || "스캔 실패";
  if (state === "cancelled") return "취소됨";
  return `${scan.item_count}개 항목 (${formatSize(scan.total_bytes)})`;
}

/** 스캔이 끝난 Source 만 추린다. */
export function scannedSources(sources: JobSource[]): ScannedSource[] {
  return sources.filter(
    (source): source is ScannedSource => source.scan !== null && sourceState(source) === "done",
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

/** 유형별 경로 기본값. FTP 는 디렉터리, PostgreSQL 은 스키마 이름을 넣는 자리다. */
const DEFAULT_PATHS: Record<string, string> = {
  ftp: "/",
  sftp: "/",
  postgres: "public",
  postgresql: "public",
};

/** 그 유형의 시작 경로 기본값. 모르는 유형이면 빈 문자열. */
export function defaultPathFor(connectionType: string) {
  return DEFAULT_PATHS[connectionType.toLowerCase()] ?? "";
}

/** 경로 자리에 스키마 이름을 넣는 유형인가. */
export function usesSchemaPath(connectionType: string) {
  return connectionType.toLowerCase().startsWith("postgres");
}

/** 그 Connection 의 경로 접두사(`base_path`). 없거나 루트면 빈 문자열. */
export function pathPrefixOf(connection: ConnectionRow): string {
  if (usesSchemaPath(connection.connection_type)) return "";

  const config = connection.config ?? {};
  const base = typeof config.base_path === "string" ? config.base_path.trim() : "";
  if (!base || base === "/") return "";
  return base.replace(/\/+$/, "");
}

/** 접두사와 입력한 경로를 잇는다. 서버로 가는 값. */
export function joinPath(prefix: string, path: string) {
  const tail = path.trim().replace(/^\/+/, "");
  if (!prefix) return path.trim();
  return tail ? `${prefix}/${tail}` : prefix;
}

/** 경로 비교용으로 다듬는다. 끝의 `/` 를 떼고 빈 값은 `/`. */
export function normalizePath(path: string) {
  const trimmed = path.trim();
  if (!trimmed) return "/";
  return trimmed.length > 1 ? trimmed.replace(/\/+$/, "") : trimmed;
}

/** 스캔 중인 Source 가 하나라도 있는지. */
export function isScanning(sources: JobSource[]) {
  return sources.some((source) => sourceState(source) === "scanning");
}

/** 다음 단계로 갈 수 있는지. 실패한 Source 가 섞여 있어도 무방하다. */
export function canProceed(sources: JobSource[], jobName: string, selectedCount: number) {
  if (!jobName.trim()) return false;
  if (isScanning(sources)) return false;
  if (scannedSources(sources).length === 0) return false;
  return selectedCount > 0;
}
