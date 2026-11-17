import type { BlockView } from "./model";

/** document.json.sections의 데이터 형식. */
export interface ExtractedSection {
  section_id: string;
  title?: string | null;
  block_range: [string, string];
}

export interface ExtractionSection {
  id: string;
  title?: string | null;
  blocks: BlockView[];
  page: string | null;
}

export function extractionSectionTitle(section: ExtractionSection): string {
  return [section.id, section.title].filter(Boolean).join(" · ");
}
