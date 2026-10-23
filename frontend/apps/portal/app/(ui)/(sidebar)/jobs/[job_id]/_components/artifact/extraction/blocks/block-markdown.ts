import type { BlockView } from "../model";

/** 표시용으로만 제목 문법을 보완한다. 원문과 편집 값에는 반영하지 않는다. */
export function blockMarkdown(block: Pick<BlockView, "type" | "level" | "text">): string {
  if (block.type !== "heading" || !block.text.trim()) return block.text;
  const existing = /^ {0,3}(#{1,6})(?:\s+|$)/.exec(block.text);
  const level = block.level ?? existing?.[1].length ?? 2;
  const text = block.text
    .replace(/^ {0,3}#{1,6}(?:\s+|$)/, "")
    .replace(/\r?\n/g, " ")
    .trim();
  return `${"#".repeat(level)} ${text}`;
}
