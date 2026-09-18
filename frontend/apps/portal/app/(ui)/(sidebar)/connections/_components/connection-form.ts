import type {
  ConnectionCreate,
  ConnectionDirection,
  ConnectionRow,
  ConnectionType,
  ConnectionUpdate,
} from "@/lib/api/connections";

/**
 * 등록·수정 폼이 들고 있는 값.
 *
 * @remarks
 * 커넥터의 `config` 는 유형마다 키가 다르다(postgres 는 `database`·`is_ssl`, ftp 는
 * `base_path`·`is_passive`). 폼은 공통 이름으로 들고 있다가 보낼 때 유형별 키로 옮긴다.
 * 비밀번호는 `config` 가 아니라 본문의 `secret` 으로 간다.
 */
export type ConnectionDraft = {
  name: string;
  connection_type: ConnectionType;
  direction_type: ConnectionDirection;
  host: string;
  port: string;
  username: string;
  password: string;
  /** postgres 면 데이터베이스명, ftp 면 시작 경로 */
  path: string;
  ssl: boolean;
  passive: boolean;
};

export type ConnectionDraftErrors = Partial<Record<keyof ConnectionDraft, string>>;

/** 유형별 기본 포트. 커넥터의 `config_schema` 기본값과 같다. */
const DEFAULT_PORT: Record<string, string> = { postgres: "5432", ftp: "21" };

export function createRequestGuard() {
  let generation = 0;
  return {
    begin: () => ++generation,
    invalidate: () => {
      generation += 1;
    },
    isCurrent: (requestGeneration: number) => requestGeneration === generation,
  };
}

/** Destination 지원 유형. 추가 지원 시 이 목록을 확장한다. */
export const DESTINATION_CONNECTION_TYPES: readonly string[] = ["ftp"];

export function emptyConnectionDraft(direction: ConnectionDirection = "source"): ConnectionDraft {
  return {
    name: "",
    connection_type: direction === "destination" ? "ftp" : "postgres",
    direction_type: direction,
    host: "",
    port: direction === "destination" ? DEFAULT_PORT.ftp : DEFAULT_PORT.postgres,
    username: "",
    password: "",
    path: "",
    ssl: true,
    passive: true,
  };
}

/** 저장된 행을 폼 값으로. 비밀번호는 서버가 돌려주지 않으므로 비운다. */
export function draftFromRow(row: ConnectionRow): ConnectionDraft {
  const config = row.config ?? {};
  const read = (key: string) => (config[key] === undefined ? "" : String(config[key]));
  return {
    name: row.name,
    connection_type: row.connection_type,
    direction_type: row.direction_type,
    host: read("host"),
    port: read("port"),
    username: read("username"),
    password: "",
    path: row.connection_type === "ftp" ? read("base_path") : read("database"),
    ssl: config.is_ssl !== false,
    passive: config.is_passive !== false,
  };
}

export function resetDraftForType(
  draft: ConnectionDraft,
  connectionType: ConnectionType,
): ConnectionDraft {
  return {
    ...draft,
    connection_type: connectionType,
    port: DEFAULT_PORT[connectionType] ?? "",
    path: "",
  };
}

/** 용도 전환 시 지원하지 않는 유형이면 기본 유형과 포트로 바꾼다. */
export function resetDraftForDirection(
  draft: ConnectionDraft,
  direction: ConnectionDirection,
): ConnectionDraft {
  const next = { ...draft, direction_type: direction };
  return direction === "destination" &&
    !DESTINATION_CONNECTION_TYPES.includes(draft.connection_type)
    ? resetDraftForType(next, DESTINATION_CONNECTION_TYPES[0])
    : next;
}

export function validateConnectionDraft(
  draft: ConnectionDraft,
  options: { passwordRequired?: boolean } = {},
): ConnectionDraftErrors {
  const errors: ConnectionDraftErrors = {};
  const port = Number(draft.port);
  if (
    draft.direction_type === "destination" &&
    !DESTINATION_CONNECTION_TYPES.includes(draft.connection_type)
  ) {
    errors.connection_type = "Destination에서 지원하는 유형을 선택해 주세요.";
  }
  if (!["source", "destination"].includes(draft.direction_type)) {
    errors.direction_type = "Connection 용도를 선택해 주세요.";
  }
  if (!draft.name.trim()) errors.name = "Connection 명을 입력해 주세요.";
  if (!draft.host.trim()) errors.host = "호스트를 입력해 주세요.";
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    errors.port = "포트는 1~65535 사이여야 합니다.";
  }
  if (!draft.username.trim()) errors.username = "사용자명을 입력해 주세요.";
  if ((options.passwordRequired ?? true) && !draft.password) {
    errors.password = "비밀번호를 입력해 주세요.";
  }
  if (!draft.path.trim()) {
    errors.path =
      draft.connection_type === "ftp"
        ? "시작 경로를 입력해 주세요."
        : "데이터베이스명을 입력해 주세요.";
  }
  return errors;
}

/** 폼 값을 유형별 `config` 로. */
export function configFromDraft(draft: ConnectionDraft): Record<string, unknown> {
  const common = {
    host: draft.host.trim(),
    port: Number(draft.port),
    username: draft.username.trim(),
  };
  return draft.connection_type === "ftp"
    ? { ...common, base_path: draft.path.trim(), is_passive: draft.passive }
    : { ...common, database: draft.path.trim(), is_ssl: draft.ssl };
}

/**
 * 연결 테스트를 무엇으로 할지.
 *
 * - `unsaved` — 화면에 입력된 값으로 시험
 * - `saved` — 저장된 값으로 시험
 * - `needs-password` — 접속 정보를 고쳤는데 비밀번호가 없어 고친 값을 시험할 수 없음
 */
export type TestPlan = "unsaved" | "saved" | "needs-password";

/**
 * 시험 대상 결정.
 *
 * @remarks
 * 커넥터에는 `고친 config + 저장된 secret` 경로가 없다. `/connections/test` 는 보낸 값을,
 * `/connections/{id}/test` 는 저장된 값을 시험한다. 그래서 접속 정보를 고쳤다면 비밀번호를
 * 받아야 고친 값을 시험할 수 있고, 아무것도 안 고쳤을 때만 저장분으로 물러난다.
 *
 * @param draft - 화면의 현재 값
 * @param row - 수정 중인 Connection. 신규 등록이면 `null`
 */
export function testPlanFor(draft: ConnectionDraft, row: ConnectionRow | null): TestPlan {
  if (!row) return "unsaved";
  if (draft.password) return "unsaved";
  return endpointChanged(draft, row) ? "needs-password" : "saved";
}

/** 유형이나 `config` 가 저장된 값과 다른가. 비밀번호는 보지 않는다. */
function endpointChanged(draft: ConnectionDraft, row: ConnectionRow): boolean {
  if (draft.connection_type !== row.connection_type) return true;
  if (draft.direction_type !== row.direction_type) return true;

  const next = configFromDraft(draft);
  const previous = configFromDraft(draftFromRow(row));
  return Object.keys(next).some((key) => String(next[key] ?? "") !== String(previous[key] ?? ""));
}

export function createFromDraft(draft: ConnectionDraft): ConnectionCreate {
  return {
    name: draft.name.trim(),
    connection_type: draft.connection_type,
    direction_type: draft.direction_type,
    config: configFromDraft(draft),
    description: "",
    ...(draft.password ? { secret: draft.password } : {}),
  };
}

/** 수정 본문. 비밀번호를 비워 두면 서버가 저장된 것을 유지한다. */
export function updateFromDraft(draft: ConnectionDraft, row?: ConnectionRow): ConnectionUpdate {
  return {
    name: draft.name.trim(),
    ...(!row || endpointChanged(draft, row)
      ? { config: { ...row?.config, ...configFromDraft(draft) } }
      : {}),
    ...(draft.password ? { secret: draft.password } : {}),
  };
}
