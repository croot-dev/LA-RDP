import { type ConnectionRow, type ConnectionType } from "@/lib/api/connections";

export const TYPE_LABEL: Record<ConnectionType, string> = {
  postgresql: "PostgreSQL",
  oracle: "Oracle",
  mysql: "MySQL",
  ftp: "FTP",
  s3: "S3",
};

/**
 * 화면에서 묶어 보여주는 단위. 계약에는 없고 여기서만 만든다.
 *
 * DB 셋은 접속 방식이 같아서 한 묶음으로 다루는 편이 읽기 쉽다. 배지 색과 필터 그룹이
 * 이 표를 함께 쓴다.
 */
export const TYPE_GROUPS = [
  { key: "db", label: "DB", types: ["postgresql", "oracle", "mysql"] },
  { key: "ftp", label: "FTP", types: ["ftp"] },
  { key: "s3", label: "S3", types: ["s3"] },
] as const satisfies readonly {
  key: string;
  label: string;
  types: readonly ConnectionType[];
}[];

export type TypeGroupKey = (typeof TYPE_GROUPS)[number]["key"];

const GROUP_OF = new Map<ConnectionType, (typeof TYPE_GROUPS)[number]>(
  TYPE_GROUPS.flatMap((group) => group.types.map((type) => [type, group] as const)),
);

/** 그 유형이 속한 묶음. 표의 배지가 이것으로 그려진다. */
export function groupOf(type: ConnectionType) {
  return GROUP_OF.get(type) ?? TYPE_GROUPS[0];
}

/** 묶음 안에 유형이 둘 이상이면 배지에 세부 이름을 같이 적는다. */
export function hasDetail(type: ConnectionType) {
  return groupOf(type).types.length > 1;
}

/** 유형 배지의 색. `StatusBadge` 와 같이 테두리·배경·글자 세 토큰을 쓴다. */
export const GROUP_BADGE: Record<TypeGroupKey, string> = {
  db: "border-status-running-border bg-status-running-subtle text-status-running",
  ftp: "border-status-success-border bg-status-success-subtle text-status-success",
  s3: "border-status-review-border bg-status-review-subtle text-status-review",
};

/** 흩어진 접속 컬럼을 표 한 칸에 넣을 한 줄로 합친다. */
export function serverInfoOf(row: Pick<ConnectionRow, "host" | "port" | "default_path">): string {
  const authority = row.port === null ? row.host : `${row.host}:${row.port}`;
  if (!row.default_path) return authority;
  return row.default_path.startsWith("/")
    ? `${authority}${row.default_path}`
    : `${authority}/${row.default_path}`;
}
