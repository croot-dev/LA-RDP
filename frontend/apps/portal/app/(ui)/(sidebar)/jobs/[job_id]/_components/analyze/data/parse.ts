import type { JsonLines } from "@/lib/jsonl";
import type { Manifest, MeaningItem, Validation } from "./types";

export const record = (value: unknown): Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
export const text = (value: unknown) => (typeof value === "string" && value.trim() ? value : null);
export const array = (value: unknown): unknown[] => (Array.isArray(value) ? value : []);
const number = (value: unknown) =>
  typeof value === "number" && Number.isFinite(value) ? value : null;

export function parseManifest(value: unknown): Manifest {
  const v = record(value),
    docId = text(v.doc_id);
  if (!docId) throw new Error("의미 분석 문서 ID가 없습니다.");
  if (
    !Array.isArray(v.chunks) ||
    v.chunks.some((chunk) => !text(record(chunk).id) || !Array.isArray(record(chunk).items))
  )
    throw new Error("의미 분석 구간 정보 형식이 올바르지 않습니다.");
  const chunks = array(v.chunks).map(record),
    processing = record(v.processing);
  return {
    docId,
    status: text(v.status) ?? "UNKNOWN",
    sectionIds: chunks.flatMap((c) => (text(c.id) ? [c.id as string] : [])),
    itemCount: chunks.reduce((n, c) => n + array(c.items).length, 0),
    startedAt: text(processing.started_at),
    endedAt: text(processing.ended_at),
    model: text(v.analysis_model),
  };
}

export function parseItems(lines: JsonLines, docId: string) {
  let rejected = lines.errorCount;
  const items: MeaningItem[] = [];
  const ids = new Set<string>();
  for (const { value } of lines.entries) {
    const v = record(value),
      id = text(v.item_id),
      body = text(v.text),
      type = text(v.type);
    if (!id || !body || !type || v.doc_id !== docId || v.success !== true || ids.has(id)) {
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
