import remarkGfm from "remark-gfm";
import remarkParse from "remark-parse";
import { unified } from "unified";

/** 라이브러리가 해석한 식별자 주석과 뒤따르는 원문 구간. */
export interface MdSegment {
  index: number;
  blockIds: string[];
  unknownTokens: string[];
  content: string;
  /** 원문 보기에서 해당 위치로 스크롤하기 위한 문자 오프셋. */
  start: number;
}

const processor = unified().use(remarkParse).use(remarkGfm);
const SECTION_ID = /^sec-\d+$/;
const BLOCK_ID = /^block-\d+$/;

/** Markdown 문법은 remark가 파싱한다. 앱은 HTML 주석의 블록 식별자만 연결한다. */
export function parseMarkdown(markdown: string): MdSegment[] {
  const tree = processor.parse(markdown);
  const segments: MdSegment[] = [];
  const push = (tokens: string[], start: number, end: number) => {
    const content = markdown.slice(start, end);
    if (!tokens.length && !content.trim()) return;
    segments.push({
      index: segments.length,
      blockIds: tokens.filter((token) => BLOCK_ID.test(token)),
      unknownTokens: tokens.filter((token) => !SECTION_ID.test(token) && !BLOCK_ID.test(token)),
      content,
      start,
    });
  };
  let cursor = 0;
  let tokens: string[] = [];
  for (const node of tree.children) {
    if (node.type !== "html" || !node.value.startsWith("<!--") || !node.value.endsWith("-->"))
      continue;
    const start = node.position?.start.offset;
    const end = node.position?.end.offset;
    if (start === undefined || end === undefined) continue;
    push(tokens, cursor, start);
    tokens = node.value.slice(4, -3).trim().split(/\s+/).filter(Boolean);
    cursor = end;
  }
  push(tokens, cursor, markdown.length);
  return segments;
}
