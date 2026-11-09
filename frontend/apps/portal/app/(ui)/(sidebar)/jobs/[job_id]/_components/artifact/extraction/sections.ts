import type { BlockView } from "./model";

export interface ExtractionSection {
  id: string;
  sourceId: string | null;
  title: string;
  blocks: BlockView[];
  page: string | null;
}

/** Preserve document order, including unassigned blocks and repeated section IDs. */
export function groupExtractionSections(blocks: readonly BlockView[]): ExtractionSection[] {
  const sections: ExtractionSection[] = [];
  for (const block of blocks) {
    const current = sections.at(-1);
    const sourceId = block.sectionId?.trim() || null;
    if (!current || sourceId !== current.sourceId || (!sourceId && block.type === "heading")) {
      sections.push({
        id: block.id,
        sourceId,
        title: "제목 없는 섹션",
        blocks: [],
        page: null,
      });
    }
    const section = sections.at(-1)!;
    if (block.type === "heading" && !section.blocks.some((item) => item.type === "heading")) {
      section.title =
        block.text
          .replace(/^\s*#{1,6}\s+/, "")
          .replace(/\s+/g, " ")
          .trim() || "제목 없는 섹션";
    }
    section.page ??= block.location.find((item) => item.label === "페이지")?.value ?? null;
    section.blocks.push(block);
  }
  return sections;
}
