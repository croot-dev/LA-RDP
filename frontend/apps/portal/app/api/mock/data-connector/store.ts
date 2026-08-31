/**
 * Job 생성 Source 설정 단계(spec → scan → 파일 선택 → 확정)용 mock 저장소.
 *
 * @remarks
 * 상태는 `globalThis` 에 보관. Next.js 개발 서버는 API 라우트를 파일 단위로 컴파일하며,
 * 라우트마다 모듈 인스턴스가 새로 생성되면 모듈 스코프의 `let` 은 초기값으로 복귀.
 * 그 결과 A 라우트에서 생성한 데이터를 B 라우트에서 조회 불가.
 *
 * @packageDocumentation
 */

export type MockSpecState = "draft" | "applied";
export type MockScanState = "running" | "done" | "failed" | "cancelled";
export type MockCollectState = "pending" | "collected" | "failed";

export type MockSpec = {
  id: string;
  name: string;
  connection_id: string;
  options: { include_archives: boolean };
  state: MockSpecState;
  created_at: string;
};

export type MockScan = {
  id: string;
  connection_id: string;
  spec_id: string;
  state: MockScanState;
  summary: { files: number; total_bytes: number; unreadable: string[] };
  error: string;
  startedAt: number;
};

export type MockSpecFile = {
  id: string;
  spec_id: string;
  path: string;
  name: string;
  ext: string;
  size_bytes: number;
  modified_at: string;
  selected: boolean;
  excluded: boolean;
  collect_state: MockCollectState;
  object_key: string;
  source_hash: string;
};

type State = {
  specs: MockSpec[];
  scans: MockScan[];
  files: MockSpecFile[];
  specSeq: number;
  scanSeq: number;
};

const globalStore = globalThis as unknown as { __ardpJobsMock?: State };
globalStore.__ardpJobsMock ??= { specs: [], scans: [], files: [], specSeq: 0, scanSeq: 0 };

function state(): State {
  return globalStore.__ardpJobsMock!;
}

const SCAN_DURATION_MS = 1500;

const FILE_COUNT = 45;
const EXTS = ["pdf", "xlsx", "hwp", "docx", "txt"] as const;

export function createSpec(input: {
  name: string;
  connection_id: string;
  include_archives: boolean;
}): MockSpec {
  const s = state();
  s.specSeq += 1;
  const next: MockSpec = {
    id: `spec-${s.specSeq}`,
    name: input.name,
    connection_id: input.connection_id,
    options: { include_archives: input.include_archives },
    state: "draft",
    created_at: new Date().toISOString(),
  };
  s.specs = [...s.specs, next];
  return next;
}

export function findSpec(id: string): MockSpec | undefined {
  return state().specs.find((row) => row.id === id);
}

function generateFiles(specId: string): MockSpecFile[] {
  return Array.from({ length: FILE_COUNT }, (_, index) => {
    const ext = EXTS[index % EXTS.length];
    const n = index + 1;
    const label = String(n).padStart(3, "0");
    return {
      id: `${specId}-file-${n}`,
      spec_id: specId,
      path: `/data/reports/2026/${label}.${ext}`,
      name: `report-${label}.${ext}`,
      ext,
      size_bytes: 12_000 + n * 3_731,
      modified_at: new Date(Date.UTC(2026, 6, 1 + (n % 28))).toISOString(),
      selected: false,
      excluded: false,
      collect_state: "pending",
      object_key: "",
      source_hash: "",
    };
  });
}

export function startScan(specId: string): MockScan | null {
  const spec = findSpec(specId);
  if (!spec) return null;

  const s = state();
  s.scanSeq += 1;
  const scan: MockScan = {
    id: `scan-${s.scanSeq}`,
    connection_id: spec.connection_id,
    spec_id: specId,
    state: "running",
    summary: { files: 0, total_bytes: 0, unreadable: [] },
    error: "",
    startedAt: Date.now(),
  };
  s.scans = [...s.scans, scan];
  s.files = s.files.filter((row) => row.spec_id !== specId).concat(generateFiles(specId));
  return scan;
}

export function readScan(id: string): MockScan | undefined {
  const s = state();
  const found = s.scans.find((row) => row.id === id);
  if (!found || found.state !== "running") return found;
  if (Date.now() - found.startedAt < SCAN_DURATION_MS) return found;

  const specFiles = s.files.filter((row) => row.spec_id === found.spec_id);
  const done: MockScan = {
    ...found,
    state: "done",
    summary: {
      files: specFiles.length,
      total_bytes: specFiles.reduce((sum, row) => sum + row.size_bytes, 0),
      unreadable: [],
    },
  };
  s.scans = s.scans.map((row) => (row.id === id ? done : row));
  return done;
}

export function cancelScan(id: string): MockScan | null {
  const s = state();
  const found = s.scans.find((row) => row.id === id);
  if (!found) return null;
  const cancelled: MockScan = { ...found, state: "cancelled" };
  s.scans = s.scans.map((row) => (row.id === id ? cancelled : row));
  return cancelled;
}

export function queryFiles(input: {
  spec_id: string;
  query?: string;
  offset?: number;
  limit?: number;
}): { files: MockSpecFile[]; total: number } {
  const needle = (input.query ?? "").trim().toLowerCase();
  const matched = state().files.filter((row) => {
    if (row.spec_id !== input.spec_id) return false;
    if (!needle) return true;
    return row.name.toLowerCase().includes(needle) || row.path.toLowerCase().includes(needle);
  });

  const offset = input.offset ?? 0;
  const limit = input.limit ?? matched.length;
  return { files: matched.slice(offset, offset + limit), total: matched.length };
}

export function setSelected(specId: string, fileIds: string[], value: boolean): void {
  const s = state();
  const ids = new Set(fileIds);
  s.files = s.files.map((row) =>
    row.spec_id === specId && ids.has(row.id) ? { ...row, selected: value } : row,
  );
}

export function setExcluded(specId: string, fileIds: string[], value: boolean): void {
  const s = state();
  const ids = new Set(fileIds);
  s.files = s.files.map((row) =>
    row.spec_id === specId && ids.has(row.id) ? { ...row, excluded: value } : row,
  );
}

export function applySpec(specId: string): MockSpec | "not_found" | "empty" {
  const spec = findSpec(specId);
  if (!spec) return "not_found";

  const s = state();
  const picked = s.files.some((row) => row.spec_id === specId && row.selected && !row.excluded);
  if (!picked) return "empty";

  const next: MockSpec = { ...spec, state: "applied" };
  s.specs = s.specs.map((row) => (row.id === specId ? next : row));
  return next;
}
