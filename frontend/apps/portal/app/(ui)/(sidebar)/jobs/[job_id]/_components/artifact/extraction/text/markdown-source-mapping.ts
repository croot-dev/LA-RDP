import type { Plugin } from "unified";
import { sourceTextSegments, type SourceTextRange } from "./text-source";

interface Position {
  start: { offset?: number };
  end: { offset?: number };
}
interface HastNode {
  type: string;
  tagName?: string;
  properties?: Record<string, unknown>;
  children?: HastNode[];
  value?: string;
  position?: Position;
}
interface HastRoot {
  type: "root";
  children: HastNode[];
}

function overlappingRanges(ranges: readonly SourceTextRange[], start: number, end: number) {
  let low = 0;
  let high = ranges.length;
  while (low < high) {
    const middle = (low + high) >>> 1;
    if (ranges[middle].end <= start) low = middle + 1;
    else high = middle;
  }
  const found: SourceTextRange[] = [];
  for (let i = low; i < ranges.length && ranges[i].start < end; i += 1) found.push(ranges[i]);
  return found;
}

function textOffsets(node: HastNode, text: string, parentPosition?: Position) {
  const start = node.position?.start.offset;
  const end = node.position?.end.offset;
  if (start !== undefined && end !== undefined) return { start, end };

  // 코드 블록처럼 텍스트 위치가 생략된 경우, 부모의 원문 안에서 유일한 내용만 연결한다.
  const from = parentPosition?.start.offset;
  const to = parentPosition?.end.offset;
  const value = node.value?.replace(/\n$/, "");
  if (from === undefined || to === undefined || !value) return null;
  const source = text.slice(from, to);
  const offset = source.indexOf(value);
  if (offset < 0 || source.indexOf(value, offset + 1) >= 0) return null;
  return { start: from + offset, end: from + offset + value.length };
}

function linked(node: HastNode, id: string, interactive: boolean): HastNode {
  return {
    type: "element",
    tagName: "span",
    properties: { "data-source-block": id, "data-source-action": !interactive },
    children: [node],
  };
}

/** 문서 구조는 유지하고 대응하는 글자에만 인라인 연결을 부여한다. */
export const rehypeSourceMapping: Plugin<
  [{ text: string; ranges: readonly SourceTextRange[] }],
  HastRoot
> =
  ({ text, ranges }) =>
  (tree) => {
    const visit = (node: HastNode, parentPosition?: Position, interactive = false): HastNode[] => {
      if (node.type === "text" && node.value) {
        const offsets = textOffsets(node, text, parentPosition);
        if (!offsets) return [node];
        const { start, end } = offsets;
        const matches = overlappingRanges(ranges, start, end);
        if (!matches.length) return [node];
        const original = text.slice(start, end);
        if (!node.value.startsWith(original)) {
          // 이스케이프·엔티티로 글자 수가 달라졌을 때 여러 블록을 임의로 나누지 않는다.
          return matches.length === 1 ? [linked(node, matches[0].blockId, interactive)] : [node];
        }
        const pieces = sourceTextSegments(node.value.slice(0, end - start), start, matches).map(
          ({ text: value, blockId }) => {
            const piece = { type: "text", value };
            return blockId ? linked(piece, blockId, interactive) : piece;
          },
        );
        // Markdown 렌더러가 코드 끝에 붙인 개행은 원본 매핑에 포함하지 않는다.
        if (node.value.length > end - start)
          pieces.push({ type: "text", value: node.value.slice(end - start) });
        return pieces;
      }
      if (node.children) {
        const insideControl =
          interactive ||
          ["a", "button", "input", "select", "textarea"].includes(node.tagName ?? "");
        node.children = node.children.flatMap((child) =>
          visit(child, node.position ?? parentPosition, insideControl),
        );
      }
      return [node];
    };
    tree.children = tree.children.flatMap((node) => visit(node));
  };
