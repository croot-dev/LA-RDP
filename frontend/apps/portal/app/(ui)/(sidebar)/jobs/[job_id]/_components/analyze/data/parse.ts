import type { JsonLines } from "@/lib/jsonl";
import type { MeaningItem, Validation } from "./types";

export const record = (value: unknown): Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
export const text = (value: unknown) => (typeof value === "string" && value.trim() ? value : null);
export const array = (value: unknown): unknown[] => (Array.isArray(value) ? value : []);
const number = (value: unknown) =>
  typeof value === "number" && Number.isFinite(value) ? value : null;

/** 펼친 분석 정보에 필요한 메타데이터만 읽는다. 문서·항목 조회에는 사용하지 않는다. */
export function parseAnalysisInfo(value: unknown) {
  const v = record(value),
    processing = record(v.processing),
    parameters = record(v.parameters),
    analysisType = text(v.analysis_type);
  if (!analysisType) throw new Error("분석 정보 형식을 확인할 수 없습니다.");
  return {
    status: text(v.status),
    analysisType,
    models: [
      { label: "분석 모델", value: text(v.analysis_model) },
      { label: "라우팅 모델", value: text(v.router_model) },
      { label: "임베딩 모델", value: text(v.embedding_model) },
    ].filter((field) => field.value),
    options: [
      { label: "의미 보강", value: parameters.enrichment },
      { label: "도메인 지식", value: parameters.domain_expert },
      { label: "거버넌스", value: parameters.governance },
    ].flatMap(({ label, value }) =>
      typeof value === "boolean" ? [{ label, enabled: value }] : [],
    ),
    startedAt: text(processing.started_at),
    endedAt: text(processing.ended_at),
    warnings: array(processing.warnings).flatMap((value) => {
      const warning = record(value),
        message = text(warning.message);
      return message ? [message] : [];
    }),
    error: text(v.error) ?? text(record(v.error).message),
  };
}

export function parseItems(lines: JsonLines) {
  let rejected = lines.errorCount;
  const items: MeaningItem[] = [];
  const ids = new Set<string>();
  for (const { value } of lines.entries) {
    const v = record(value),
      id = text(v.item_id),
      docId = text(v.doc_id),
      body = text(v.text),
      type = text(v.type);
    if (!id || !docId || !body || !type || v.success !== true || ids.has(id)) {
      rejected++;
      continue;
    }
    ids.add(id);
    items.push({
      id,
      docId,
      section: text(v.sec_id),
      type,
      text: body,
      description: text(v.description),
      domains: array(v.domain_cds).flatMap((value) => {
        const d = record(value),
          axis = text(d.domain_axis),
          code = text(d.domain_cd),
          name = text(d.domain_nm);
        return axis && code && name ? [{ id: `domain:${axis}:${code}`, axis, code, name }] : [];
      }),
      relations: array(v.relations).flatMap((value) => {
        const r = record(value),
          predicate = text(r.predicate),
          targetType = text(r.target_type),
          targetId = text(r.target_id);
        return predicate && targetType && targetId ? [{ predicate, targetType, targetId }] : [];
      }),
      sources: array(v.sources).flatMap((value) => {
        const s = record(value),
          id = text(s.source_id),
          type = text(s.source_type);
        return id && type ? [{ id, type, page: number(record(s.location).page) }] : [];
      }),
    });
  }
  return { items, rejected };
}

export function parseValidation(value: unknown): Validation {
  const v = record(value),
    totals = record(record(v.totals).item);
  if (!text(v.status)) throw new Error("검증 결과 형식을 확인할 수 없습니다.");
  return {
    status: String(v.status),
    invalid: number(totals.invalid),
    valid: number(totals.valid),
    issues: array(v.issues)
      .map(record)
      .map((i) => ({
        itemId: text(i.item_id),
        reason: text(i.reason) ?? String(i.code ?? "검증 오류"),
        code: text(i.code) ?? "unknown",
      })),
  };
}
