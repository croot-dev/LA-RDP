import type { Plugin } from "unified";
import type { MdSegment } from "./markdown";

interface HastNode {
  type: string;
  tagName?: string;
  properties?: Record<string, unknown>;
  children?: HastNode[];
  value?: string;
  position?: { start: { offset?: number } };
}
interface HastRoot {
  type: "root";
  children: HastNode[];
}

/** 문서 전체의 링크·각주 해석이 끝난 HAST에 블록 구간을 부여한다. */
export const rehypeBlockSegments: Plugin<[{ segments: readonly MdSegment[] }], HastRoot> =
  ({ segments }) =>
  (tree) => {
    if (!segments.length) return;
    const wrappers: HastNode[] = segments.map((segment) => ({
      type: "element",
      tagName: "div",
      properties: { "data-segment": segment.index },
      children: [],
    }));
    let index = 0;
    for (const node of tree.children) {
      // 주석은 렌더링하지 않는다. 원문 보기에서는 원래 문자열이 유지된다.
      if (node.type === "raw" && node.value?.startsWith("<!--")) continue;
      const offset = node.position?.start.offset;
      if (offset !== undefined) {
        while (index + 1 < segments.length && segments[index + 1].start <= offset) index += 1;
      }
      wrappers[index].children!.push(node);
    }
    tree.children = wrappers;
  };
