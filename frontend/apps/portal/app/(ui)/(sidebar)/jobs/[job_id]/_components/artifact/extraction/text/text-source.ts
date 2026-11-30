import type { BlockView } from "../model";

const TEXT_FORMATS = new Set([
  "md",
  "markdown",
  "txt",
  "text",
  "csv",
  "tsv",
  "json",
  "jsonl",
  "ndjson",
  "xml",
  "yaml",
  "yml",
  "log",
]);

export function isTextSource(fileType: string | null) {
  return TEXT_FORMATS.has(fileType?.toLowerCase() ?? "");
}

export interface SourceTextRange {
  blockId: string;
  start: number;
  end: number;
  startLine: number;
  endLine: number;
}

export interface SourceTextLine {
  text: string;
  start: number;
  ranges: SourceTextRange[];
}

export interface SourceTextMapping {
  lines: readonly SourceTextLine[];
  /** 원문 순서로 정렬한, 서로 겹치지 않는 범위. */
  ranges: readonly SourceTextRange[];
  byBlockId: ReadonlyMap<string, SourceTextRange>;
}

/** 원문의 공백과 문자를 보존하면서 연결된 부분과 나머지 부분을 나눈다. */
export function sourceTextSegments(
  text: string,
  start: number,
  ranges: readonly SourceTextRange[],
) {
  const segments: { text: string; blockId?: string }[] = [];
  let cursor = 0;
  for (const range of ranges) {
    const from = Math.max(cursor, range.start - start);
    const to = Math.min(text.length, range.end - start);
    if (from >= to) continue;
    if (cursor < from) segments.push({ text: text.slice(cursor, from) });
    segments.push({ text: text.slice(from, to), blockId: range.blockId });
    cursor = to;
  }
  if (cursor < text.length) segments.push({ text: text.slice(cursor) });
  return segments;
}

/** 화면과 매핑에 같은 개행을 사용한다. 공백·들여쓰기·문서 내용은 그대로 둔다. */
export function sourceTextLines(text: string): SourceTextLine[] {
  let start = 0;
  return text.split(/\r\n|\r|\n/).map((line) => {
    const current = { text: line, start, ranges: [] };
    start += line.length;
    start += text.slice(start, start + 2) === "\r\n" ? 2 : 1;
    return current;
  });
}

/** 공백 차이만 허용하며, 정규화한 문자마다 원문의 오프셋을 보존한다. */
function indexText(text: string) {
  const offsets = new Uint32Array(text.length);
  let count = 0;
  for (const match of text.matchAll(/\S+/g)) {
    for (let i = 0; i < match[0].length; i += 1) offsets[count++] = match.index + i;
  }
  return { value: text.replace(/\s+/g, ""), offsets };
}

function lowerBound(values: Uint32Array, length: number, target: number) {
  let low = 0;
  let high = length;
  while (low < high) {
    const middle = (low + high) >>> 1;
    if (values[middle] < target) low = middle + 1;
    else high = middle;
  }
  return low;
}

function lineAt(lines: SourceTextLine[], offset: number) {
  let low = 0;
  let high = lines.length;
  while (low < high) {
    const middle = (low + high) >>> 1;
    if (lines[middle].start <= offset) low = middle + 1;
    else high = middle;
  }
  return Math.max(0, low - 1);
}

/** Markdown 표 한 행의 첫 칸. 구분선 행은 null. */
function firstTableCell(row: string): string | null {
  const cells = row
    .trim()
    .replace(/^\|/, "")
    .replace(/(?<!\\)\|$/, "")
    .split(/(?<!\\)\|/);
  if (cells.every((cell) => /^\s*:?-+:?\s*$/.test(cell))) return null;
  return cells[0].trim().replaceAll("\\|", "|");
}

/** CSV·TSV 한 줄이 `cell` 로 시작하는지. 따옴표로 감싼 칸도 같은 값으로 본다. */
function startsWithCell(line: string, cell: string) {
  const quoted = `"${cell.replaceAll('"', '""')}"`;
  return [cell, quoted].some(
    (head) => line === head || line.startsWith(`${head},`) || line.startsWith(`${head}\t`),
  );
}

/**
 * 표 블록의 `cell_range` 행 번호로 찾은 원문 줄 범위. A열부터 시작하는 범위만 해당.
 *
 * @remarks
 * 블록 텍스트는 Markdown 표라 CSV 원문과 글자가 다르다. 행 번호를 그대로 믿지 않고,
 * 첫 행과 마지막 행의 첫 칸이 그 줄의 시작과 같을 때만 연결한다.
 * 따옴표 안 줄바꿈으로 행과 줄이 어긋난 CSV 는 이 확인에서 걸러진다.
 */
function findCellRange(lines: SourceTextLine[], block: BlockView) {
  const range = block.location.find((entry) => entry.label === "셀 범위")?.value;
  const match = range?.match(/^A(\d+)(?::[A-Z]+(\d+))?$/i);
  if (!match) return null;
  const first = Number(match[1]) - 1;
  const last = Number(match[2] ?? match[1]) - 1;
  if (first < 0 || last < first || last >= lines.length) return null;
  const cells = block.text
    .split(/\r?\n/)
    .map(firstTableCell)
    .filter((cell): cell is string => cell !== null);
  if (cells.length !== last - first + 1) return null;
  if (!startsWithCell(lines[first].text, cells[0])) return null;
  if (!startsWithCell(lines[last].text, cells.at(-1)!)) return null;
  return { start: lines[first].start, end: lines[last].start + lines[last].text.length };
}

/**
 * 원문에서 확인되는 블록만 연결한다. Lx-Ly 앵커도 내용이 일치해야 신뢰한다.
 * 변환 문서의 앵커일 수 있으므로 줄 번호만으로 연결하지 않는다.
 * 위치 정보 없는 반복 문구·생성 블록·겹치는 블록은 임의로 추측하지 않는다.
 */
export function mapSourceText(text: string, blocks: readonly BlockView[]): SourceTextMapping {
  const lines = sourceTextLines(text);
  const index = indexText(text);
  const byBlockId = new Map<string, SourceTextRange>();
  const ranges: SourceTextRange[] = [];
  const word = /[\p{L}\p{N}_]/u;

  const findUnique = (needle: string, start = 0, end = text.length) => {
    const from = lowerBound(index.offsets, index.value.length, start);
    const to = lowerBound(index.offsets, index.value.length, end);
    let found: { start: number; end: number } | null = null;
    let at = index.value.indexOf(needle, from);
    while (at !== -1 && at + needle.length <= to) {
      const matchStart = index.offsets[at];
      const matchEnd = index.offsets[at + needle.length - 1] + 1;
      // 단어/숫자의 일부만 일치하는 것은 블록의 원문으로 보지 않는다.
      const startsInsideWord = word.test(needle[0]) && word.test(text[matchStart - 1] ?? "");
      const endsInsideWord = word.test(needle.at(-1)!) && word.test(text[matchEnd] ?? "");
      if (!startsInsideWord && !endsInsideWord) {
        if (found) return null;
        found = { start: matchStart, end: matchEnd };
      }
      at = index.value.indexOf(needle, at + 1);
    }
    return found;
  };

  for (const block of blocks) {
    const needle = block.text.replace(/\s+/g, "");
    if (block.generated || !needle) continue;
    const anchor = block.location.find((entry) => entry.label === "앵커")?.value;
    const match = anchor?.match(/^L(\d+)(?:-L?(\d+))?$/i);
    let found: { start: number; end: number } | null = findCellRange(lines, block);
    if (!found && match) {
      const first = Number(match[1]) - 1;
      const last = Number(match[2] ?? match[1]) - 1;
      if (first >= 0 && last >= first && last < lines.length) {
        found = findUnique(needle, lines[first].start, lines[last].start + lines[last].text.length);
      }
    }
    found ??= findUnique(needle);
    if (!found || ranges.some((range) => found.start < range.end && found.end > range.start))
      continue;
    const range = {
      blockId: block.id,
      ...found,
      startLine: lineAt(lines, found.start),
      endLine: lineAt(lines, found.end - 1),
    };
    ranges.push(range);
    byBlockId.set(block.id, range);
  }
  ranges.sort((a, b) => a.start - b.start);
  for (const range of ranges) {
    for (let i = range.startLine; i <= range.endLine; i += 1) lines[i].ranges.push(range);
  }
  return { lines, ranges, byBlockId };
}
