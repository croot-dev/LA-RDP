import type {
  ConnectionCreate,
  ConnectionDirection,
  ConnectionType,
} from "@/lib/api/connections";

/**
 * 생성 폼이 들고 있는 값.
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
  schema_name: string;
  ssl: boolean;
  passive: boolean;
  /** jira 의 컨텍스트 경로. 브라우저 주소가 `…/jira/secure/…` 면 `/jira` */
  context_path: string;
  /** jira 의 서버 인증서 검증 여부. {@link ConnectionDraft.ssl} 과 별개 */
  verify_ssl: boolean;
  /** jira 프로젝트 키. 커넥션 하나가 프로젝트 하나를 조회 */
  project: string;
  /** 수집할 jira 이슈 상태. 비우면 모든 상태 */
  statuses: string[];
};

export type ConnectionDraftErrors = Partial<Record<keyof ConnectionDraft, string>>;

/** 유형별 기본 포트. 커넥터의 `config_schema` 기본값과 같다. */
const DEFAULT_PORT: Record<string, string> = { postgres: "5432", ftp: "21", jira: "443" };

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
    schema_name: "public",
    ssl: true,
    passive: true,
    context_path: "",
    verify_ssl: false,
    project: "",
    statuses: [],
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
    schema_name: "public",
    context_path: "",
    project: "",
    statuses: [],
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

/**
 * 폼 값 검증.
 *
 * @param options.skipCollection - 수집 범위 검증 생략. 연결 테스트는 접속에 필요한 값만 필요
 */
export function validateConnectionDraft(
  draft: ConnectionDraft,
  options: { skipCollection?: boolean } = {},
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
  if (!draft.password) errors.password = "비밀번호를 입력해 주세요.";
  if (draft.connection_type === "jira") {
    // 커넥션 하나가 프로젝트 하나를 조회한다. 비우면 스캔해도 결과가 없다.
    if (!options.skipCollection && !draft.project.trim()) {
      errors.project = "프로젝트를 선택해 주세요.";
    }
    return errors;
  }
  // 데이터베이스명과 시작 경로는 붙을 대상 자체라 수집 범위와 함께 미룰 수 없다.
  if (!draft.path.trim()) {
    errors.path =
      draft.connection_type === "ftp"
        ? "시작 경로를 입력해 주세요."
        : "데이터베이스명을 입력해 주세요.";
  }
  if (options.skipCollection) return errors;
  if (draft.connection_type === "postgres" && !draft.schema_name.trim()) {
    errors.schema_name = "스키마명을 입력해 주세요.";
  }
  return errors;
}

/**
 * 폼 값을 유형별 `config` 로.
 *
 * @remarks
 * 커넥터의 config 모델은 `extra="forbid"` 다. 유형에 없는 키를 섞어 보내면 422 이므로
 * 유형마다 키를 정확히 맞춘다.
 */
export function configFromDraft(draft: ConnectionDraft): Record<string, unknown> {
  const common = {
    host: draft.host.trim(),
    port: Number(draft.port),
    username: draft.username.trim(),
  };
  if (draft.connection_type === "jira") {
    return {
      ...common,
      context_path: draft.context_path.trim(),
      is_ssl: draft.ssl,
      verify_ssl: draft.verify_ssl,
      project: draft.project.trim(),
      statuses: draft.statuses,
    };
  }
  return draft.connection_type === "ftp"
    ? { ...common, base_path: draft.path.trim(), is_passive: draft.passive }
    : {
        ...common,
        database: draft.path.trim(),
        ...(draft.connection_type === "postgres" ? { schema_name: draft.schema_name.trim() } : {}),
        is_ssl: draft.ssl,
      };
}

/**
 * 유형별 수집 범위 필드.
 *
 * @remarks
 * 붙는 데 쓰지 않고 무엇을 읽을지만 정하는 값이다. 폼 키와 `config` 키가 같아 양쪽에
 * 쓴다. PostgreSQL 의 `database` 와 FTP 의 `base_path` 는 붙을 대상 자체라 제외.
 */
const COLLECTION_FIELDS: Readonly<Record<string, readonly string[]>> = {
  jira: ["project", "statuses"],
  postgres: ["schema_name"],
  ftp: [],
};

/** 그 필드가 수집 범위인가. 접속에 영향이 없어 고쳐도 연결 시험 결과가 유효하다. */
export function isCollectionField(connectionType: string, field: string): boolean {
  return (COLLECTION_FIELDS[connectionType] ?? []).includes(field);
}

/**
 * 연결 시험에 보낼 접속 정보.
 *
 * @remarks
 * 수집 범위는 붙는 데 필요 없어 뺀다. 화면이 그 값을 연결 뒤에 받으므로 시험 시점에는
 * 아직 없고, 보내면 커넥터가 `config_model` 의 필수 항목으로 검사해 422 로 거절한다.
 */
export function connectConfigFromDraft(draft: ConnectionDraft): Record<string, unknown> {
  const config = configFromDraft(draft);
  return Object.fromEntries(
    Object.entries(config).filter(([key]) => !isCollectionField(draft.connection_type, key)),
  );
}

/**
 * 선택 목록 조회에 보낼 접속 정보.
 *
 * @remarks
 * 프로젝트를 고르기 전에도 호출하므로 `project` 와 `statuses` 를 뺀다. 커넥터의
 * `JiraConnectConfig` 는 `extra="ignore"` 라 남아 있어도 접속에는 무해하지만, 아직
 * 정해지지 않은 값을 보내면 그 값에 맞춘 목록이 돌아온다.
 *
 * @param field - 선택지를 받을 필드. `statuses` 는 고른 프로젝트의 상태만 받도록 함께 전달
 */
export function optionConfigFromDraft(
  draft: ConnectionDraft,
  field: string,
): Record<string, unknown> {
  return {
    ...connectConfigFromDraft(draft),
    ...(field === "statuses" && draft.project.trim() ? { project: draft.project.trim() } : {}),
  };
}

/** 생성 본문. 비밀번호는 `config` 가 아니라 `secret` 으로 따로 간다. */
export function createFromDraft(draft: ConnectionDraft): ConnectionCreate {
  return {
    name: draft.name.trim(),
    connection_type: draft.connection_type,
    direction_type: draft.direction_type,
    config: configFromDraft(draft),
    description: "",
    secret: draft.password,
  };
}
