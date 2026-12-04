import type { ExtractionFiles } from "@/lib/api/extractions";
import { isConfidence } from "@/lib/confidence";
import { parseJsonLines } from "@/lib/jsonl";

import { parseMarkdown, type MdSegment } from "./markdown/markdown";
import type { ExtractedSection, ExtractionSection } from "./sections";

/**
 * 추출 결과 상세 화면의 모델. 산출물 원문을 블록과 경고로 정리.
 *
 * @remarks
 * 블록 정보의 기준은 `blocks.jsonl`. MD 는 읽기용 표현이라 블록 내용을 덮어쓰지 않음.
 * 산출물 사이 불일치는 한쪽으로 맞추지 않고 {@link DataWarning} 으로 보고.
 *
 * @packageDocumentation
 */

/** 검토 사유 분류. */
export type ReasonKind = "text" | "structure" | "ai" | "other";

export const REASON_LABEL: Readonly<Record<ReasonKind, string>> = {
  text: "텍스트 확인 필요",
  structure: "제목·구조 분류 확인 필요",
  ai: "AI 생성 내용",
  other: "기타 확인 필요",
};

// /** 사용자가 확인할 사항. 사유 분류별 안내. */
// export const REASON_GUIDE: Readonly<Record<ReasonKind, string>> = {
//   text: "추출된 글자가 맞는지 확인해 주세요.",
//   structure: "제목·본문·표 같은 블록 분류와 구조가 맞는지 확인해 주세요.",
//   ai: "원문이 아니라 모델이 만든 설명입니다. 내용을 그대로 써도 되는지 확인해 주세요.",
//   other: "아래 원래 메시지를 확인해 주세요.",
// };

/** 검토 사유 하나. 원래 메시지 보존. */
export interface ReviewReason {
  kind: ReasonKind;
  message: string;
}

export type AutoStatus = "green" | "yellow" | "red";

/**
 * 자동 판정.
 *
 * @remarks
 * `basis` 가 `recorded` 면 산출물에 기록된 상태, `none` 이면 판정 정보 없음.
 */
export interface AutoJudgement {
  status: AutoStatus | null;
  basis: "recorded" | "none";
}

/** 표 블록의 표. `header` 가 없으면 모든 행이 본문. */
export interface BlockTable {
  header: string[] | null;
  rows: string[][];
}

export interface BlockView {
  id: string;
  /** `blocks.jsonl` 의 순서. 문서 순서의 기준 */
  order: number;
  type: string | null;
  /** heading 수준(1~6). 없거나 유효하지 않으면 기본 제목 스타일 사용. */
  level?: number | null;
  text: string;
  /** `epistemic_status === "generated"`. 사용자 확인 뒤에도 표시 유지 */
  generated: boolean;
  confidence: number | null;
  source: { parser: string | null; model: string | null };
  /** 위치 표기. 파일 유형별 필드만 포함 */
  location: { label: string; value: string }[];
  bbox: number[] | null;
  table: BlockTable | null;
  auto: AutoJudgement;
  /** blocks.jsonl의 review.status에 기록된 상태. */
  reasons: ReviewReason[];
  /** 검토 대상 여부. 원본 또는 화면 분류 yellow · red, AI 생성 포함 */
  target: boolean;
  /** MD 에서 이 블록을 가리키는 구간. 없으면 `null` */
  segmentIndex: number | null;
}

/** 산출물 해석 중 발견한 문제. */
export interface DataWarning {
  message: string;
  blockId?: string;
}

/** 처리 단계가 남긴 경고. 대응하는 블록이 없을 수 있음. */
export interface ProcessingWarning {
  message: string;
  page: number | null;
}

export interface ExtractionModel {
  runId: string;
  blocksLoaded: boolean;
  markdownLoaded: boolean;
  markdown: string;
  /** MD 가 원본 문서인지. 산출물 기록이 없으면 `false` */
  renderIsOriginal: boolean;
  segments: MdSegment[];
  blocks: BlockView[];
  sections: ExtractionSection[];
  blockById: ReadonlyMap<string, BlockView>;
  processingWarnings: ProcessingWarning[];
  dataWarnings: DataWarning[];
}

type Json = Record<string, unknown>;

function isObject(value: unknown): value is Json {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function str(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function num(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function parseJson(text: string | null, name: string, warnings: DataWarning[]): Json | null {
  if (text === null) {
    warnings.push({ message: `${name} 파일이 없습니다.` });
    return null;
  }
  try {
    const value: unknown = JSON.parse(text);
    if (isObject(value)) return value;
  } catch {
    // 아래 경고로 보고
  }
  warnings.push({ message: `${name} 를 해석할 수 없습니다.` });
  return null;
}

const STATUSES = new Set<AutoStatus>(["green", "yellow", "red"]);

function autoStatusOf(value: unknown): AutoStatus | null {
  return typeof value === "string" && STATUSES.has(value as AutoStatus)
    ? (value as AutoStatus)
    : null;
}

/**
 * 메시지의 사유 분류.
 *
 * @remarks
 * 신뢰도 경계 미달처럼 대상이 드러나지 않는 메시지는 `scores` 로 구분. 레이아웃 점수가
 * 낮으면 분류 문제, 인식·검출 점수가 낮으면 텍스트 문제. 근거가 없으면 기타.
 */
export function classifyReason(message: string, scores?: Json | null): ReasonKind {
  if (/VLM|생성한|만든 설명|generated/i.test(message)) return "ai";
  if (/제목|구조|분류|기하|레이아웃|layout|heading/i.test(message)) return "structure";
  if (/텍스트|글자|인식|OCR|recognition/i.test(message)) return "text";
  if (/신뢰도|confidence/i.test(message) && scores) {
    const ranked = (["layout", "recognition", "detection"] as const)
      .map((key) => [key, num(scores[key])] as const)
      .filter((entry): entry is readonly [(typeof entry)[0], number] => entry[1] !== null)
      .sort((a, b) => a[1] - b[1]);
    if (ranked.length) return ranked[0][0] === "layout" ? "structure" : "text";
  }
  return "other";
}

const LOCATION_FIELDS: readonly [key: string, label: string][] = [
  ["sheet", "시트"],
  ["cell_range", "셀 범위"],
  ["anchor", "앵커"],
];

/** 위치 표기. `page` 는 블록 최상위, 나머지는 `location` 의 필드. */
function locationOf(raw: Json): { label: string; value: string }[] {
  const location = isObject(raw.location) ? raw.location : {};
  const page = typeof raw.page === "number" ? [{ label: "페이지", value: String(raw.page) }] : [];
  return page.concat(
    LOCATION_FIELDS.flatMap(([key, label]) => {
      const value = location[key];
      return typeof value === "string" || typeof value === "number"
        ? [{ label, value: String(value) }]
        : [];
    }),
  );
}

function tableOf(raw: Json): BlockTable | null {
  if (!isObject(raw.table) || !Array.isArray(raw.table.rows)) return null;
  const toRow = (row: unknown) =>
    Array.isArray(row) ? row.map((cell) => (cell == null ? "" : String(cell))) : [];
  const header = Array.isArray(raw.table.header) ? toRow(raw.table.header) : null;
  return { header, rows: raw.table.rows.map(toRow) };
}

function fileExtension(path: string | undefined): string | null {
  const filename = path?.split(/[\\/]/).at(-1);
  return filename?.match(/\.([a-z0-9]+)$/i)?.[1].toLowerCase() ?? null;
}

/**
 * 추출 대상 원본의 파일 유형.
 *
 * @param inputUri - 추출 run 의 실제 입력 파일 경로
 * @param inputName - 화면 표시명. 확장자 없는 Jira 제목일 수 있어 `inputUri` 가 없을 때만 사용
 */
export function sourceFileType(inputUri: string | undefined, inputName: string): string | null {
  return fileExtension(inputUri) ?? fileExtension(inputName);
}

/** 산출물 원문으로 화면 모델 생성. */
export function buildExtractionModel(files: ExtractionFiles): ExtractionModel {
  const dataWarnings: DataWarning[] = [];
  const document =
    files.document === undefined ? null : parseJson(files.document, "document.json", dataWarnings);
  const manifest = files.manifest == null ? null : parseJson(files.manifest, "매니페스트", []);
  if (files.manifest != null && manifest === null) {
    dataWarnings.push({ message: "매니페스트를 해석할 수 없습니다." });
  }

  // JSONL 다운로드 결과는 재파싱하지 않는다. 문자열 입력은 샘플에서만 사용한다.
  const raws: Json[] = [];
  const seen = new Set<string>();
  if (files.blocks === null) dataWarnings.push({ message: "blocks.jsonl 파일이 없습니다." });
  const parsed = typeof files.blocks === "string" ? parseJsonLines(files.blocks) : files.blocks;
  for (const error of parsed?.errors ?? []) {
    dataWarnings.push({ message: "blocks.jsonl " + error.line + "번째 줄을 해석할 수 없습니다." });
  }
  if (parsed && parsed.errorCount > parsed.errors.length) {
    dataWarnings.push({
      message:
        "추가 JSONL 파싱 오류 " + (parsed.errorCount - parsed.errors.length) + "건이 있습니다.",
    });
  }
  for (const { line, value } of parsed?.entries ?? []) {
    const id = isObject(value) ? str(value.block_id) : null;
    if (!isObject(value) || !id?.trim()) {
      dataWarnings.push({ message: "blocks.jsonl " + line + "번째 줄에 block_id 가 없습니다." });
      continue;
    }
    if (seen.has(id)) {
      dataWarnings.push({
        message: "block_id 중복: " + id + ". 첫 항목만 사용합니다.",
        blockId: id,
      });
      continue;
    }
    seen.add(id);
    raws.push(value);
  }
  const orderById = new Map(raws.map((raw, index) => [raw.block_id as string, index]));

  // MD 구간과 식별자 연결
  if (files.markdown === null) dataWarnings.push({ message: "extracted.md 파일이 없습니다." });
  const segments = parseMarkdown(files.markdown ?? "");
  const segmentByBlock = new Map<string, number>();
  for (const segment of segments) {
    for (const id of segment.blockIds) {
      if (files.blocks !== undefined && !orderById.has(id)) {
        dataWarnings.push({ message: `MD 가 없는 블록을 가리킵니다: ${id}`, blockId: id });
      } else if (!segmentByBlock.has(id)) {
        segmentByBlock.set(id, segment.index);
      }
    }
    if (segment.unknownTokens.length) {
      dataWarnings.push({
        message: `MD 주석의 식별자를 해석할 수 없습니다: ${segment.unknownTokens.join(" ")}`,
      });
    }
  }

  const blocks: BlockView[] = raws.map((raw, order) => {
    const id = raw.block_id as string;
    const review = isObject(raw.review) ? raw.review : null;
    const scores = isObject(raw.scores) ? raw.scores : null;
    const confidence = isConfidence(raw.confidence) ? raw.confidence : null;
    if (raw.confidence != null && confidence === null) {
      dataWarnings.push({
        message: id + " 의 confidence가 0~1 범위의 점수가 아닙니다.",
        blockId: id,
      });
    }
    const generated = raw.epistemic_status === "generated";
    const recorded = autoStatusOf(review?.status);
    const auto: AutoJudgement = recorded
      ? { status: recorded, basis: "recorded" }
      : { status: null, basis: "none" };

    const messages = [str(review?.reason)].filter(
      (message, index, list): message is string =>
        message !== null && message.trim() !== "" && list.indexOf(message) === index,
    );
    const reasons: ReviewReason[] = messages.map((message) => ({
      kind: classifyReason(message, scores),
      message,
    }));
    if (generated && !reasons.some((reason) => reason.kind === "ai")) {
      reasons.push({ kind: "ai", message: "epistemic_status 가 generated 입니다." });
    }
    const source = isObject(raw.source) ? raw.source : {};

    return {
      id,
      order,
      type: str(raw.type),
      level:
        typeof raw.level === "number" &&
        Number.isInteger(raw.level) &&
        raw.level >= 1 &&
        raw.level <= 6
          ? raw.level
          : null,
      text: str(raw.text) ?? "",
      generated,
      confidence,
      source: { parser: str(source.parser), model: str(source.model) },
      location: locationOf(raw),
      bbox:
        Array.isArray(raw.bbox) && raw.bbox.every((value) => typeof value === "number")
          ? (raw.bbox as number[])
          : null,
      table: tableOf(raw),
      auto,
      reasons,
      target: auto.status === "yellow" || auto.status === "red" || generated,
      segmentIndex: segmentByBlock.get(id) ?? null,
    };
  });

  const unlinked = blocks.filter((block) => block.segmentIndex === null).length;
  if (files.markdown != null && unlinked > 0) {
    dataWarnings.push({ message: `MD 에 연결 위치가 없는 블록이 ${unlinked}개 있습니다.` });
  }

  const processing = isObject(manifest?.processing) ? manifest.processing : null;
  const processingWarnings: ProcessingWarning[] = (
    Array.isArray(processing?.warnings) ? processing.warnings : []
  ).flatMap((warning) => {
    if (typeof warning === "string") return [{ message: warning, page: null }];
    if (!isObject(warning) || !str(warning.message)) return [];
    return [{ message: warning.message as string, page: num(warning.page) }];
  });

  // 추출기가 첫 섹션(`sec-0000`)에 기록하는 문서 전체 범위는 구간 정보가 없어 제외
  const sections = ((document?.sections ?? []) as ExtractedSection[])
    .map((section) => {
      const content = blocks.slice(
        orderById.get(section.block_range[0]),
        orderById.get(section.block_range[1])! + 1,
      );
      return {
        id: section.sec_id,
        title: section.title,
        blocks: content,
        page:
          content.flatMap((block) => block.location).find((item) => item.label === "페이지")
            ?.value ?? null,
      };
    })
    .filter((section) => section.blocks.length < blocks.length);

  return {
    runId: files.run_id,
    blocksLoaded: files.blocks !== undefined,
    markdownLoaded: files.markdown !== undefined,
    markdown: files.markdown ?? "",
    renderIsOriginal: false,
    segments,
    blocks,
    sections,
    blockById: new Map(blocks.map((block) => [block.id, block])),
    processingWarnings,
    dataWarnings,
  };
}
