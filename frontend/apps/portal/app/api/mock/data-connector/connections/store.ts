// 개발용 목 데이터. 백엔드가 아직 이 목록 API 를 열지 않아서 화면 개발을 막고 있다.
//
// 프로세스 메모리에 둔다 — dev 서버가 다시 뜨거나 파일이 바뀌면 처음 상태로 돌아간다.
// 목이 데이터를 «보존»하기 시작하면 진짜 저장소처럼 취급되고, 그때부터 목을 지우는 것이
// 기능을 지우는 일이 된다.
//
// 상태는 `globalThis` 에 보관. Next.js 개발 서버는 API 라우트를 파일 단위로 컴파일하며,
// 라우트마다 모듈 인스턴스가 새로 생성되면 모듈 스코프의 `let` 은 초기값으로 복귀.

export type MockConnectionType = "postgres" | "ftp";
export type MockConnectionStatus = "ok" | "error" | "unchecked";

/** connection 테이블 한 행. 컬럼 이름을 그대로 쓴다. */
export type MockConnection = {
  connection_id: string;
  connection_name: string;
  connection_type: MockConnectionType;
  host: string;
  /** 포트를 쓰지 않는 원천이면 `null`. */
  port: number | null;
  username: string;
  /** DB 면 데이터베이스·스키마, FTP 면 시작 경로. */
  default_path: string;
  /** 유형마다 다른 접속 옵션. 화면은 내용을 해석하지 않는다. */
  config: Record<string, unknown>;
  status: MockConnectionStatus;
  /** `status` 가 error 일 때 «왜»를 담는다. 「안 된다」만 보여주면 할 수 있는 일이 없다. */
  status_message: string;
  /** 마지막으로 연결을 확인한 시각. 아직 확인 전이면 빈 문자열. */
  checked_at: string;
  created_at: string;
  updated_at: string;
};

const SEED: MockConnection[] = [
  {
    connection_id: "conn-02",
    connection_name: "감사 보고서 FTP",
    connection_type: "ftp",
    host: "nas-01.internal",
    port: 21,
    username: "auditor",
    default_path: "/audit/2026",
    config: { passive: true },
    status: "error",
    status_message: "경로에 접근할 수 없다 (권한 거부)",
    checked_at: "2026-08-20T22:05:00Z",
    created_at: "2026-06-11T04:30:00Z",
    updated_at: "2026-08-20T22:05:00Z",
  },
  {
    connection_id: "conn-03",
    connection_name: "영업 실적 DW",
    connection_type: "postgres",
    host: "dw-prod.internal",
    port: 5432,
    username: "ardp_reader",
    default_path: "sales",
    config: { sslmode: "require" },
    status: "ok",
    status_message: "",
    checked_at: "2026-08-19T02:18:00Z",
    created_at: "2026-06-15T08:00:00Z",
    updated_at: "2026-08-19T02:18:00Z",
  },
  {
    connection_id: "conn-06",
    connection_name: "기술 표준 문서함",
    connection_type: "ftp",
    host: "docs.internal",
    port: 21,
    username: "docbot",
    default_path: "/standards",
    config: {},
    status: "ok",
    status_message: "",
    checked_at: "2026-08-11T06:33:00Z",
    created_at: "2026-07-20T10:15:00Z",
    updated_at: "2026-08-11T06:33:00Z",
  },
  {
    connection_id: "conn-07",
    connection_name: "품질 지표 DB",
    connection_type: "postgres",
    host: "quality.internal",
    port: 5432,
    username: "ardp_reader",
    default_path: "metrics",
    config: {},
    status: "error",
    status_message: "연결 시간 초과 (30s)",
    checked_at: "2026-08-20T11:51:00Z",
    created_at: "2026-08-03T02:27:00Z",
    updated_at: "2026-08-20T11:51:00Z",
  },
];

const globalStore = globalThis as unknown as {
  __ardpConnectionsMock?: MockConnection[];
  __ardpConnectionPasswordsMock?: Map<string, string>;
};
globalStore.__ardpConnectionsMock ??= SEED;
globalStore.__ardpConnectionPasswordsMock ??= new Map(
  SEED.map((row) => [row.connection_id, "mock-secret"]),
);

function getRows(): MockConnection[] {
  return globalStore.__ardpConnectionsMock!;
}

function setRows(next: MockConnection[]): void {
  globalStore.__ardpConnectionsMock = next;
}

/**
 * 이름·호스트·경로의 부분 일치와 유형으로 거른다.
 *
 * 화면이 아니라 여기서 거르는 이유 — 진짜 API 도 질의 문자열을 받는다. 화면이 전체를
 * 받아 자바스크립트로 거르면, 백엔드가 붙는 날 화면 코드를 다시 써야 한다.
 */
export function queryConnections(options: {
  q?: string;
  type?: string;
  page?: number;
  size?: number;
}): { items: MockConnection[]; total: number } {
  const needle = (options.q ?? "").trim().toLowerCase();
  const type = options.type ?? "";

  const matched = getRows().filter((row) => {
    if (type && type !== "all" && row.connection_type !== type) return false;
    if (!needle) return true;
    return [row.connection_name, row.host, row.default_path].some((value) =>
      value.toLowerCase().includes(needle),
    );
  });

  const page = Math.max(0, options.page ?? 0);
  const size = options.size && options.size > 0 ? options.size : matched.length;
  const start = page * size;
  return { items: matched.slice(start, start + size), total: matched.length };
}

/** 고칠 수 있는 컬럼. `status` 계열과 시각은 서버가 정한다. */
export type MockConnectionPatch = Partial<
  Pick<
    MockConnection,
    "connection_name" | "connection_type" | "host" | "port" | "username" | "default_path" | "config"
  >
>;

export type MockConnectionInput = Omit<MockConnectionPatch, "connection_type"> & {
  connection_name: string;
  connection_type: MockConnectionType;
  host: string;
  password: string;
};

export function addConnection(input: MockConnectionInput): MockConnection {
  const now = new Date().toISOString();
  const row: MockConnection = {
    connection_id: `conn-${crypto.randomUUID()}`,
    connection_name: input.connection_name,
    connection_type: input.connection_type,
    host: input.host,
    port: input.port ?? null,
    username: input.username ?? "",
    default_path: input.default_path ?? "",
    config: input.config ?? {},
    status: "unchecked",
    status_message: "",
    checked_at: "",
    created_at: now,
    updated_at: now,
  };
  setRows([row, ...getRows()]);
  globalStore.__ardpConnectionPasswordsMock!.set(row.connection_id, input.password);
  return row;
}

export function hasConnectionPassword(id: string): boolean {
  return globalStore.__ardpConnectionPasswordsMock!.has(id);
}

/** 고친 행. 없는 id 면 null — 화면이 404 를 구분할 수 있어야 한다. */
export function patchConnection(
  id: string,
  patch: MockConnectionPatch,
  password?: string,
): MockConnection | null {
  const found = getRows().find((row) => row.connection_id === id);
  if (!found) return null;

  // 접속 지점이 바뀌면 이전 확인 결과는 더 이상 그 주소에 대한 것이 아니다.
  const endpointChanged = (
    ["connection_type", "host", "port", "username", "default_path"] as const
  ).some((key) => patch[key] !== undefined && patch[key] !== found[key]);
  const configChanged =
    patch.config !== undefined && JSON.stringify(patch.config) !== JSON.stringify(found.config);
  const connectionChanged = endpointChanged || configChanged || Boolean(password);

  // 필드마다 «넘어왔는가»를 본다. `...patch` 로 펼치면 값이 없는 키가 undefined 로
  // 덮어써서, 이름만 고쳤는데 나머지가 사라진다.
  const next: MockConnection = {
    ...found,
    connection_name: patch.connection_name ?? found.connection_name,
    connection_type: patch.connection_type ?? found.connection_type,
    host: patch.host ?? found.host,
    port: patch.port === undefined ? found.port : patch.port,
    username: patch.username ?? found.username,
    default_path: patch.default_path ?? found.default_path,
    config: patch.config ?? found.config,
    status: connectionChanged ? "unchecked" : found.status,
    status_message: connectionChanged ? "" : found.status_message,
    checked_at: connectionChanged ? "" : found.checked_at,
    updated_at: new Date().toISOString(),
  };

  setRows(getRows().map((row) => (row.connection_id === id ? next : row)));
  if (password) globalStore.__ardpConnectionPasswordsMock!.set(id, password);
  return next;
}

/** 지웠으면 true. 없는 id 였으면 false — 화면이 404 를 구분할 수 있어야 한다. */
export function removeConnection(id: string): boolean {
  const before = getRows().length;
  const next = getRows().filter((row) => row.connection_id !== id);
  setRows(next);
  globalStore.__ardpConnectionPasswordsMock!.delete(id);
  return next.length < before;
}
