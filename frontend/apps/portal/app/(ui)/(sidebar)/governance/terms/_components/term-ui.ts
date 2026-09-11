import type { StatusBadgeProps } from "@/components/ardp/status-badge";
import type { TermOrigin, TermStatus } from "@/lib/api/terms";

type Tone = NonNullable<StatusBadgeProps["tone"]>;

/**
 * 상태별 뱃지 톤.
 *
 * @remarks
 * `CANDIDATE` 가 `review` 인 이유는 그 토큰이 검토 대기를 뜻하기 때문. 상태 어휘는
 * DB 의 CHECK 제약이 정하므로 화면에서 값을 늘리지 않는다.
 */
export const STATUS_STYLE: Record<
  TermStatus,
  {
    tone: Tone;
    bg: string;
    border: string;
    text: string;
    line: "solid" | "dashed" | "dotted";
  }
> = {
  ACTIVE: { tone: "success", bg: "#eef7f3", border: "#7fbfa4", text: "#2f6f57", line: "solid" },
  CANDIDATE: { tone: "review", bg: "#fff7ed", border: "#fb923c", text: "#9a3412", line: "dashed" },
  INACTIVE: { tone: "waiting", bg: "#f8fafc", border: "#94a3b8", text: "#64748b", line: "dashed" },
  REJECTED: { tone: "error", bg: "#fef2f2", border: "#f87171", text: "#991b1b", line: "dotted" },
};

/**
 * 출처별 뱃지 톤.
 *
 * @remarks
 * `AGENT` 만 색을 달리한다. 자동 발견은 사람이 등록한 것과 신뢰도가 상이하므로
 * 목록에서 구분이 필요. 나머지 둘은 무채색으로 두어 상태 뱃지와 색이 경쟁하지 않게 한다.
 */
const ORIGIN_TONE: Record<TermOrigin, Tone> = {
  AGENT: "running",
  EXPERT: "waiting",
  LEGACY: "waiting",
};

export function statusTone(status: TermStatus): Tone {
  return STATUS_STYLE[status].tone;
}

export function originTone(origin: TermOrigin): Tone {
  return ORIGIN_TONE[origin];
}

/** 상태 필터의 선택지. 표시 문구는 화면 어휘를 따른다. */
export const STATUS_OPTIONS: { code: TermStatus; name: string }[] = [
  { code: "CANDIDATE", name: "검토대기" },
  { code: "ACTIVE", name: "활성" },
  { code: "INACTIVE", name: "비활성" },
  { code: "REJECTED", name: "반려" },
];

/** 사람이 고를 수 있는 상태. `CANDIDATE` 는 에이전트가 넣는 값이라 제외. */
export type EditableTermStatus = Exclude<TermStatus, "CANDIDATE">;

/**
 * 상태 변경 드롭다운의 선택지.
 *
 * @remarks
 * {@link STATUS_OPTIONS} 에서 파생시킨다. 따로 적으면 어휘가 두 곳이 되어 같은 상태가
 * 화면마다 다른 낱말이 된다.
 */
export const EDITABLE_STATUS_OPTIONS = STATUS_OPTIONS.filter(
  (option): option is { code: EditableTermStatus; name: string } => option.code !== "CANDIDATE",
);

/** 표준용어에서 사용하는 Domain 코드와 화면 표시명. */
export const DOMAIN_OPTIONS = [
  { code: "COMMON", name: "공통" },
  { code: "DEFENSE", name: "국방" },
] as const;

/** Domain을 `이름(코드)` 형식으로 표시한다. */
export function getDomainLabel(code: string) {
  const domain = DOMAIN_OPTIONS.find((option) => option.code === code);
  return domain ? `${domain.name}(${domain.code})` : code;
}

/**
 * 표현 유형의 화면 표시명.
 *
 * @remarks
 * `gov_expression_type` 의 `description` 은 `같은 뜻으로 쓰이는 다른 말 — 장비번호`
 * 처럼 설명문이라 뱃지나 드롭다운에 넣을 수 없다. 표시용 짧은 이름을 화면에서 갖는다.
 * 코드표에 값이 늘면 여기에도 한 줄을 더한다.
 */
const EXPRESSION_TYPE_LABEL: Record<string, string> = {
  SYNONYM: "동의어",
  FIELD_NAME: "필드명",
  ABBREVIATION: "약어",
  ENGLISH_NM: "영문명",
  CODE_VALUE: "코드값",
};

/**
 * 표현 유형의 표시명.
 *
 * @param code - `gov_expression_type` 의 코드
 * @returns 등록된 표시명. 모르는 코드는 코드 그대로
 */
export function getExpressionTypeLabel(code: string) {
  return EXPRESSION_TYPE_LABEL[code] ?? code;
}

/** 상태의 화면 표시명. {@link STATUS_OPTIONS} 와 같은 어휘. */
export function getStatusLabel(status: TermStatus) {
  return STATUS_OPTIONS.find((option) => option.code === status)?.name ?? status;
}
