import {
  type ConnectionInput,
  type ConnectionRow,
  type ConnectionType,
} from "@/lib/api/connections";

export type ConnectionDraft = {
  connection_name: string;
  connection_type: ConnectionType;
  host: string;
  port: string;
  username: string;
  password: string;
  default_path: string;
  ssl: boolean;
  passive: boolean;
};

export type ConnectionDraftErrors = Partial<Record<keyof ConnectionDraft, string>>;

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

export function emptyConnectionDraft(): ConnectionDraft {
  return {
    connection_name: "",
    connection_type: "postgresql",
    host: "",
    port: "5432",
    username: "",
    password: "",
    default_path: "",
    ssl: true,
    passive: true,
  };
}

export function draftFromRow(row: ConnectionRow): ConnectionDraft {
  return {
    connection_name: row.connection_name,
    connection_type: row.connection_type,
    host: row.host,
    port: row.port === null ? "" : String(row.port),
    username: row.username,
    password: "",
    default_path: row.default_path,
    ssl: row.config.sslmode !== "disable",
    passive: row.config.passive !== false,
  };
}

export function resetDraftForType(
  draft: ConnectionDraft,
  connectionType: ConnectionType,
): ConnectionDraft {
  return {
    ...draft,
    connection_type: connectionType,
    port: connectionType === "postgresql" ? "5432" : "21",
    default_path: "",
  };
}

export function validateConnectionDraft(
  draft: ConnectionDraft,
  options: { passwordRequired?: boolean } = {},
): ConnectionDraftErrors {
  const errors: ConnectionDraftErrors = {};
  const port = Number(draft.port);
  if (!draft.connection_name.trim()) errors.connection_name = "Connection 명을 입력해 주세요.";
  if (!draft.host.trim()) errors.host = "호스트를 입력해 주세요.";
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    errors.port = "포트는 1~65535 사이여야 합니다.";
  }
  if (!draft.username.trim()) errors.username = "사용자명을 입력해 주세요.";
  if ((options.passwordRequired ?? true) && !draft.password) {
    errors.password = "비밀번호를 입력해 주세요.";
  }
  if (draft.connection_type === "postgresql" && !draft.default_path.trim()) {
    errors.default_path = "데이터베이스명을 입력해 주세요.";
  }
  return errors;
}

export function inputFromDraft(draft: ConnectionDraft): ConnectionInput {
  return {
    connection_name: draft.connection_name.trim(),
    connection_type: draft.connection_type,
    host: draft.host.trim(),
    port: Number(draft.port),
    username: draft.username.trim(),
    password: draft.password || undefined,
    default_path: draft.default_path.trim(),
    config:
      draft.connection_type === "postgresql"
        ? { sslmode: draft.ssl ? "require" : "disable" }
        : { passive: draft.passive },
  };
}
