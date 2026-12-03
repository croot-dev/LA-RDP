import type { BlockView } from "./model";

/** document.json.sections의 데이터 형식. */
export interface ExtractedSection {
  sec_id: string;
  title?: string | null;
  block_range: [string, string];
}

export interface ExtractionSection {
  id: string;
  title?: string | null;
  blocks: BlockView[];
  page: string | null;
}

/** `[섹션 ID] 제목` 형식의 섹션 제목. 의미분석 결과와 같은 형식. */
export function extractionSectionTitle(section: ExtractionSection): string {
  return [`[${section.id}]`, section.title?.trim()].filter(Boolean).join(" ");
}
