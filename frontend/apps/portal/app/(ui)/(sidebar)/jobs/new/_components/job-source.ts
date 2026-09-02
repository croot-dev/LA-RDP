import type { ConnectionRow } from "@/lib/api/connections";
import type { Scan } from "@/lib/api/scans";

/**
 * Job 생성 화면의 Source 하나. 스캔 하나에 대응.
 *
 * @remarks
 * 스캔 상태는 미포함. 정본이 서버라 React Query 캐시가 보유하고, 이 타입은 대상
 * 스캔을 가리키는 신원만 유지.
 */
export type JobSource = {
  /** 화면 전용 식별자. */
  key: string;
  connection: ConnectionRow;
  /** 수집 시작 경로. 접두사 제외 — 서버가 부착. */
  path: string;
  /** 접수된 스캔. 접수 전이면 `undefined`. */
  scanId?: number;
};

/** Source 행의 표시 상태. */
export type SourceState = "pending" | "scanning" | "done" | "failed" | "cancelled";

// status 는 자유 문자열. 동일 의미의 표기를 함께 수용.
const DONE = new Set(["done", "succeeded", "success", "completed"]);
const FAILED = new Set(["failed", "error"]);
const CANCELLED = new Set(["cancelled", "canceled"]);

/**
 * 스캔 status 를 화면 상태로 변환.
 *
 * @param scan - 조회된 스캔. 접수 전이거나 아직 못 받았으면 `undefined`
 * @returns 모르는 status 는 진행 중으로 간주
 */
export function sourceState(scan: Scan | undefined): SourceState {
  if (!scan) return "pending";

  const status = scan.status.toLowerCase();
  if (DONE.has(status)) return "done";
  if (FAILED.has(status)) return "failed";
  if (CANCELLED.has(status)) return "cancelled";
  return "scanning";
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
 * @param scan - 조회된 스캔
 * @param formatSize - 바이트를 표시용 문자열로 변환하는 함수
 */
export function sourceSummary(
  scan: Scan | undefined,
  formatSize: (bytes: number) => string,
): string {
  if (!scan) return "-";

  const state = sourceState(scan);
  if (state === "scanning") return "스캔 진행중";
  if (state === "failed") return scan.error || "스캔 실패";
  if (state === "cancelled") return "취소됨";
  return `${scan.item_count}개 항목 (${formatSize(scan.total_bytes)})`;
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

/**
 * Source 목록에 표시할 경로.
 *
 * @remarks
 * `path` 는 사용자가 입력한 하위 경로뿐이고 접두사는 서버가 부착. 입력값만 표시하면
 * 서로 다른 Connection 의 같은 하위 경로가 동일하게 보인다.
 *
 * 표시 전용. 서버 전송값은 `path` 그대로.
 *
 * @returns `{base_path}/{path}` 형식. 접두사와 입력이 모두 없으면 `/`
 */
export function displayPathOf({ connection, path }: JobSource): string {
  const prefix = pathPrefixOf(connection);
  const tail = path.trim().replace(/^\/+/, "");
  if (!prefix) return path.trim() || "/";
  return tail ? `${prefix}/${tail}` : prefix;
}

/** 경로 비교용 정규화. 끝의 `/` 제거, 빈 값은 `/`. */
export function normalizePath(path: string) {
  const trimmed = path.trim();
  if (!trimmed) return "/";
  return trimmed.length > 1 ? trimmed.replace(/\/+$/, "") : trimmed;
}

/** 스캔 중인 Source 존재 여부. */
export function isScanning(states: SourceState[]) {
  return states.includes("scanning");
}

/**
 * 다음 단계 진행 가능 여부. 실패한 Source 혼재는 무방.
 *
 * @param states - Source 마다의 현재 상태
 */
export function canProceed(states: SourceState[], jobName: string, selectedCount: number) {
  if (!jobName.trim()) return false;
  if (isScanning(states)) return false;
  if (!states.includes("done")) return false;
  return selectedCount > 0;
}
