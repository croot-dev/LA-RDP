import type { ConnectionRow } from "@/lib/api/connections";

/** 유형마다 경로가 담기는 키가 다르다. 모르는 유형이면 경로 없이 둔다. */
const PATH_KEYS = ["base_path", "database"] as const;

/**
 * 접속 정보를 URI 한 줄로.
 *
 * @remarks
 * `postgres://reader@dw.local:5432/sales` 처럼 스킴·계정·주소·경로를 한 형식에 담는다.
 * 비밀번호는 `config` 에 없으므로(요청의 `secret` 으로 따로 간다) 노출될 일이 없다.
 *
 * `config` 가 비어 있으면 서버가 만들어 준 요약(`info_primary`·`info_secondary`)으로 물러난다.
 *
 * @param row - 대상 Connection
 * @returns URI 문자열. 없는 조각은 생략
 */
export function connectionUriOf(row: ConnectionRow, withConnectionType: boolean = false): string {
  const config = row.config ?? {};
  const host = typeof config.host === "string" ? config.host : "";
  if (!host)
    return row.info_secondary ? `${row.info_primary} · ${row.info_secondary}` : row.info_primary;

  const user = typeof config.username === "string" && config.username ? `${config.username}@` : "";
  const port = config.port === undefined || config.port === null ? "" : `:${String(config.port)}`;

  const rawPath = PATH_KEYS.map((key) => config[key]).find(
    (value) => typeof value === "string" && value !== "",
  ) as string | undefined;
  const path = rawPath ? `/${rawPath.replace(/^\//, "")}` : "";

  return `${withConnectionType ? row.connection_type + "://" : ""}${user}${host}${port}${path}`;
}
