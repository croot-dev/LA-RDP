/** 유형마다 경로가 담기는 키가 다르다. 모르는 유형이면 경로 없이 둔다. */
const PATH_KEYS = ["base_path", "database"] as const;

/**
 * 접속 주소를 만들 수 있는 최소한의 모양.
 *
 * @remarks
 * Connection 목록(`DataConnector_ConnectionOut`)과 Job 의 원천(`Orchestrator_JobConnectionRow`)이
 * 둘 다 이 모양을 갖는다. 구조로 받는 이유는 응답 타입을 늘릴 때마다 이 함수를 고치지
 * 않기 위함 — 두 계약은 서로 다른 컴포넌트가 소유하므로 한쪽으로 묶을 수 없다.
 *
 * `info_primary`·`info_secondary` 는 커넥터만 준다. 없으면 `config` 만으로 조립한다.
 */
export interface ConnectionTarget {
  /** 접속 설정. 키는 `connection_type` 마다 달라 해석하지 않고 받는다 */
  config: Record<string, unknown>;
  connection_type?: string;
  /** 서버가 만든 요약. `config` 에 `host` 가 없을 때의 대체 표기 */
  info_primary?: string;
  info_secondary?: string;
}

/** {@link connectionUriOf} 의 선택 인자. */
export interface ConnectionUriOptions {
  /** 앞에 `postgres://` 처럼 유형을 붙인다. `connection_type` 이 없으면 무시 */
  withScheme?: boolean;
}

/**
 * 접속 정보를 주소 한 줄로.
 *
 * @remarks
 * `reader@dw.local:5432/sales` 처럼 계정·주소·경로를 한 형식에 담는다. `withScheme` 를
 * 주면 앞에 `postgres://` 가 붙는다.
 *
 * 비밀번호는 `config` 에 없다 — 요청의 `secret` 으로 따로 가므로 노출될 일이 없다.
 *
 * `config` 에 `host` 가 없으면 서버가 만들어 준 요약으로 물러나고, 그것마저 없으면
 * 빈 문자열이다. 호출부는 빈 값일 때 무엇을 보일지 정한다 — 표의 `-` 와 절의 생략이
 * 화면마다 다르기 때문이다.
 *
 * @param row - 대상. `config` 만 있으면 된다
 * @returns `user@host:port/path` 형식. 없는 조각은 생략
 *
 * @example
 * ```ts
 * connectionUriOf(row);                      // "reader@dw.local:5432/sales"
 * connectionUriOf(row, { withScheme: true }); // "postgres://reader@dw.local:5432/sales"
 * ```
 */
export function connectionUriOf(row: ConnectionTarget, options: ConnectionUriOptions = {}): string {
  const config = row.config ?? {};
  const text = (key: string) => (typeof config[key] === "string" ? (config[key] as string) : "");
  const host = text("host");

  if (!host) {
    if (!row.info_primary) return "";
    return row.info_secondary ? `${row.info_primary} · ${row.info_secondary}` : row.info_primary;
  }

  const scheme = options.withScheme && row.connection_type ? `${row.connection_type}://` : "";
  const user = text("username") ? `${text("username")}@` : "";
  const port = config.port === undefined || config.port === null ? "" : `:${String(config.port)}`;
  const rawPath = PATH_KEYS.map((key) => text(key)).find((value) => value !== "") ?? "";
  const path = rawPath ? `/${rawPath.replace(/^\//, "")}` : "";

  return `${scheme}${user}${host}${port}${path}`;
}
