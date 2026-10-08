/**
 * `extracted.md` 의 해석.
 *
 * @remarks
 * HTML 을 해석하지 않고 텍스트로만 다룸. 렌더링도 React 텍스트 노드뿐이라 스크립트와
 * 태그가 실행될 경로 자체가 없음. `<br>` 만 줄바꿈으로 변환.
 *
 * 지원 문법은 산출물이 실제로 쓰는 범위로 한정. 제목 · 표 · 인용 · 목록 · 문단.
 *
 * @packageDocumentation
 */

/** 렌더링 단위 하나. */
export type MdNode =
  | { kind: "heading"; level: number; text: string }
  | { kind: "table"; header: string[] | null; rows: string[][] }
  | { kind: "quote"; text: string }
  | { kind: "item"; text: string }
  | { kind: "paragraph"; text: string };

/** 식별자 주석 하나와 그 뒤 내용. */
export interface MdSegment {
  index: number;
  blockIds: string[];
  /** 식별자 형식이 아닌 주석 토큰. 연결 실패로 표시 */
  unknownTokens: string[];
  nodes: MdNode[];
}

const MARKER = /<!--([\s\S]*?)-->/g;
/** Section 식별자. 화면에서 쓰지 않지만 정상 형식이라 연결 실패로 보지 않음 */
const SECTION_ID = /^sec-\d+$/;
const BLOCK_ID = /^block-\d+$/;

/** 줄바꿈 태그를 개행으로. 나머지 태그는 글자 그대로 유지. */
function inline(text: string): string {
  return text.replace(/<br\s*\/?>/gi, "\n");
}

/** 표 한 줄의 칸. `\|` 는 칸 구분이 아닌 글자. */
function cells(line: string): string[] {
  const body = line
    .trim()
    .replace(/^\|/, "")
    .replace(/(?<!\\)\|$/, "");
  return body.split(/(?<!\\)\|/).map((cell) => inline(cell.trim().replace(/\\\|/g, "|")));
}

function isDivider(row: string[]): boolean {
  return row.length > 0 && row.every((cell) => /^:?-{3,}:?$/.test(cell));
}

/** 내용 텍스트를 노드 목록으로. */
export function parseBlocks(content: string): MdNode[] {
  const nodes: MdNode[] = [];
  const lines = content.split(/\r?\n/);
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }

    const heading = /^(#{1,6})\s+(.*)$/.exec(line);
    if (heading) {
      nodes.push({ kind: "heading", level: heading[1].length, text: inline(heading[2].trim()) });
      index += 1;
      continue;
    }

    if (line.trimStart().startsWith("|")) {
      const rows: string[][] = [];
      while (index < lines.length && lines[index].trimStart().startsWith("|")) {
        rows.push(cells(lines[index]));
        index += 1;
      }
      const hasHeader = rows.length > 1 && isDivider(rows[1]);
      nodes.push({
        kind: "table",
        header: hasHeader ? rows[0] : null,
        rows: (hasHeader ? rows.slice(2) : rows).filter((row) => !isDivider(row)),
      });
      continue;
    }

    if (/^>\s?/.test(line)) {
      const quoted: string[] = [];
      while (index < lines.length && /^>\s?/.test(lines[index])) {
        quoted.push(lines[index].replace(/^>\s?/, ""));
        index += 1;
      }
      nodes.push({ kind: "quote", text: inline(quoted.join("\n")) });
      continue;
    }

    const item = /^[-*+]\s+(.*)$/.exec(line);
    if (item) {
      nodes.push({ kind: "item", text: inline(item[1]) });
      index += 1;
      continue;
    }

    const paragraph: string[] = [];
    while (
      index < lines.length &&
      lines[index].trim() &&
      !/^(#{1,6})\s|^>|^[-*+]\s/.test(lines[index]) &&
      !lines[index].trimStart().startsWith("|")
    ) {
      paragraph.push(lines[index]);
      index += 1;
    }
    // 위 분기와 판정이 어긋난 줄도 글자로 남기고 진행. 멈추면 무한 반복
    if (paragraph.length === 0) {
      paragraph.push(line);
      index += 1;
    }
    nodes.push({ kind: "paragraph", text: inline(paragraph.join("\n")) });
  }
  return nodes;
}

/**
 * 식별자 주석 단위의 구간 목록.
 *
 * @remarks
 * 주석 하나가 다음 주석 전까지의 내용을 소유. 첫 주석 앞 내용은 식별자 없는 구간.
 * 내용 없는 주석도 구간으로 유지. 블록이 빈 내용이어도 선택 위치는 필요하기 때문.
 */
export function parseMarkdown(markdown: string): MdSegment[] {
  const segments: MdSegment[] = [];
  const push = (tokens: string[], content: string) => {
    const nodes = parseBlocks(content);
    if (tokens.length === 0 && nodes.length === 0) return;
    segments.push({
      index: segments.length,
      blockIds: tokens.filter((token) => BLOCK_ID.test(token)),
      unknownTokens: tokens.filter((token) => !SECTION_ID.test(token) && !BLOCK_ID.test(token)),
      nodes,
    });
  };

  let cursor = 0;
  let tokens: string[] = [];
  for (const match of markdown.matchAll(MARKER)) {
    push(tokens, markdown.slice(cursor, match.index));
    tokens = match[1].trim().split(/\s+/).filter(Boolean);
    cursor = match.index + match[0].length;
  }
  push(tokens, markdown.slice(cursor));
  return segments;
}
