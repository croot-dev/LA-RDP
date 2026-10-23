import type { JsonLines } from "@/lib/jsonl";

/**
 * 의미분석 결과 화면의 모델. `enrichment.jsonl` 을 섹션 목록으로 정리.
 *
 * @packageDocumentation
 */

/** 축 이름 → 화면 이름. 거버넌스 코드표의 `IND` · `TEC` · `BFN` 과 같은 순서. */
const AXIS_LABEL: Record<string, string> = {
  industry: "산업",
  technology: "기술",
  business_function: "기능",
};
const AXIS_ORDER = Object.keys(AXIS_LABEL);

/** 한 축의 최하위 코드 하나와 그 상위 경로. */
export interface DomainLeaf {
  code: string;
  /** 상위에서 이 코드까지. 마지막 원소가 {@link DomainLeaf.code} */
  path: string[];
}

export interface DomainAxis {
  axis: string;
  label: string;
  leaves: DomainLeaf[];
}

export interface SemanticSource {
  type: string;
  id: string;
}

export interface SemanticSection {
  /** 줄 번호. `sec_id` 가 없는 줄도 구분 가능 */
  line: number;
  secId: string | null;
  text: string;
  enrichment: string;
  success: boolean;
  error: string | null;
  domains: DomainAxis[];
  sources: SemanticSource[];
  expansionRatio: number | null;
}

export interface SemanticModel {
  sections: SemanticSection[];
  /** 해석하지 못한 줄. 화면에 경고로 표시 */
  warnings: string[];
}

function record(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

/**
 * 한 축의 코드 목록을 최하위 코드와 경로로 접음.
 *
 * @remarks
 * 이미지가 상위 코드까지 전부 나열(`58` · `582` · `5822` · `58222`)하므로 다른 코드의 앞부분이
 * 되는 코드는 경로로만 표시. 산업 대분류(`J`)처럼 숫자 코드의 앞부분이 아닌 영문 한 글자는
 * 축에 하나뿐일 때만 모든 경로의 맨 앞에 둠. 둘 이상이면 어느 경로의 상위인지 판단 불가라 그대로 표시.
 */
export function collapseDomainCodes(codes: readonly string[]): DomainLeaf[] {
  const unique = [...new Set(codes)];
  const sections = unique.filter((code) => /^[A-Z]$/.test(code));
  const root = sections.length === 1 ? sections[0] : null;
  const rest = root ? unique.filter((code) => code !== root) : unique;
  const leaves = rest.filter(
    (code) => !rest.some((other) => other !== code && other.startsWith(code)),
  );
  if (root && leaves.length === 0) return [{ code: root, path: [root] }];
  return leaves
    .sort((a, b) => a.localeCompare(b))
    .map((code) => ({
      code,
      path: [
        ...(root ? [root] : []),
        ...rest.filter((other) => code.startsWith(other)).sort((a, b) => a.length - b.length),
      ],
    }));
}

function domainsOf(value: unknown): DomainAxis[] {
  const byAxis = new Map<string, string[]>();
  for (const item of Array.isArray(value) ? value : []) {
    const row = record(item);
    const axis = text(row?.domain_axis);
    const code = text(row?.domain_cd);
    if (!axis || !code) continue;
    byAxis.set(axis, [...(byAxis.get(axis) ?? []), code]);
  }
  const rank = (axis: string) => {
    const index = AXIS_ORDER.indexOf(axis);
    return index < 0 ? AXIS_ORDER.length : index;
  };
  return [...byAxis.entries()]
    .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
    .map(([axis, codes]) => ({
      axis,
      label: AXIS_LABEL[axis] ?? axis,
      leaves: collapseDomainCodes(codes),
    }));
}

function sourcesOf(value: unknown): SemanticSource[] {
  return (Array.isArray(value) ? value : []).flatMap((item) => {
    const row = record(item);
    const type = text(row?.source_type);
    const id = text(row?.source_id);
    return type && id ? [{ type, id }] : [];
  });
}

export function buildSemanticModel(lines: JsonLines | undefined): SemanticModel {
  const warnings: string[] = [];
  const sections: SemanticSection[] = [];
  for (const entry of lines?.entries ?? []) {
    const row = record(entry.value);
    const sectionText = text(row?.text);
    if (!row || sectionText === null) {
      warnings.push(`enrichment.jsonl ${entry.line}번째 줄에 text 가 없습니다.`);
      continue;
    }
    sections.push({
      line: entry.line,
      secId: text(row.sec_id),
      text: sectionText,
      enrichment: text(row.enrichment) ?? "",
      success: row.success !== false,
      error: text(row.error),
      domains: domainsOf(row.domain_cds),
      sources: sourcesOf(row.source_ids),
      expansionRatio: typeof row.expansion_ratio === "number" ? row.expansion_ratio : null,
    });
  }
  for (const error of lines?.errors ?? []) {
    warnings.push(`enrichment.jsonl ${error.line}번째 줄을 해석할 수 없습니다.`);
  }
  if (lines && lines.errorCount > lines.errors.length) {
    warnings.push(`추가 JSONL 파싱 오류 ${lines.errorCount - lines.errors.length}건이 있습니다.`);
  }
  return { sections, warnings };
}
