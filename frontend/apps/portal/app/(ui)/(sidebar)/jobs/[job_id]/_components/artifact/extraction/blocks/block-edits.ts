import type { BlockView, ExtractionModel } from "../model";

/** 원본과 같은 내용으로 돌아오면 수정 표시도 제거한다. */
export function updateBlockTextEdit(
  edits: ReadonlyMap<string, string>,
  original: BlockView,
  text: string,
): ReadonlyMap<string, string> {
  if (original.generated) return edits;
  const next = new Map(edits);
  if (text === original.text) next.delete(original.id);
  else next.set(original.id, text);
  return next;
}

/** 원본 산출물과 위치·판정 정보는 보존하고 화면에서 보이는 텍스트만 덮어쓴다. */
export function applyBlockTextEdits(
  model: ExtractionModel,
  edits: ReadonlyMap<string, string>,
): ExtractionModel {
  if (!edits.size) return model;
  const blocks = model.blocks.map((block) =>
    !block.generated && edits.has(block.id) ? { ...block, text: edits.get(block.id)! } : block,
  );
  const blockById = new Map(blocks.map((block) => [block.id, block]));
  const sections = model.sections.map((section) => ({
    ...section,
    blocks: section.blocks.map((block) => blockById.get(block.id)!),
  }));
  return { ...model, blocks, sections, blockById };
}
