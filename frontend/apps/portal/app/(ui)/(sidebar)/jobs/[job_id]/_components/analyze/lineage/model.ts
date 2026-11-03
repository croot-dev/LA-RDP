/**
 * 계보 응답을 Analyze 화면 모델로 변환.
 *
 * @remarks
 * `lineage_info` 는 컴포넌트마다 모양이 다른 임의 JSON. 한 단계의 사례를 모든 단계의 필수
 * 필드로 강제하지 않고, 값마다 형태를 확인해 있는 것만 꺼냄. 없는 값을 성공이나 0 으로
 * 채우지 않음. 설계는 `docs/design/0007-job-analyze.md`.
 *
 * @packageDocumentation
 */

import type { LineageDocument, LineageRun } from "@/lib/api/lineage";

import { STAGE_LABEL } from "../../../../_components/job-ui";

/** 내부 작업 하나. `children` 은 `parent_sequence` 가 유효할 때만 채움 */
export interface StepView {
  key: string;
  /** API에서 받은 step 원문. 상세 JSON 표시에 사용 */
  raw: Record<string, unknown>;
  sequence: number | null;
  name: string;
  tool: string | null;
  models: string[];
  startedAt: string | null;
  endedAt: string | null;
  /** `success` · `fallback` 등 기록 원문. 기록이 없으면 `null` */
  outcome: string | null;
  fallbackReason: string | null;
  children: StepView[];
}

/** 처리 방식 한 항목. 어느 내부 작업의 설정인지 함께 보관 */
export interface MethodView {
  task: string;
  label: string;
  value: string;
}

/** 실행(run) 하나의 표시 모델 */
export interface RunView {
  runId: string;
  stageId: string;
  /** 단계 이름. 모르는 단계는 `컴포넌트/모듈` */
  label: string;
  /** 같은 단계의 run 이 여럿일 때 구분용 모듈 이름 */
  detail: string | null;
  componentNm: string;
  componentVersion: string | null;
  moduleNm: string;
  attemptSeq: number;
  inputUri: string | null;
  outputUri: string | null;
  status: LineageRun["status"];
  lineageInfo: LineageRun["lineage_info"];
  requestedAt: string | null;
  completedAt: string | null;
  /** 대표 산출물 이름(`output_uri` 의 마지막 조각). 경로 전체는 표시하지 않음 */
  outputName: string | null;
  models: { task: string; models: string[] }[];
  methods: MethodView[];
  fallbacks: { task: string; reason: string | null }[];
  steps: StepView[];
  /** `steps` 가 `parent_sequence` 로 중첩된 구조인지. 아니면 제공 순서의 평면 목록 */
  nested: boolean;
  /** 순서 기록(`sequence`·`parent_sequence`)은 있으나 어긋나 중첩하지 못한 경우 */
  orderBroken: boolean;
  /** `lineage_info.steps` 기록 존재 여부 */
  recorded: boolean;
}

/** 원천 문서 하나의 표시 모델 */
export interface DocumentView {
  id: string;
  name: string;
  path: string;
  status: LineageDocument["status"];
  /** `lineage_coverage` 가 `UNRECORDED` 면 `false` */
  explicit: boolean;
  runs: RunView[];
}

/** 처리 방식으로 꺼내는 `details` 키와 표시 이름 */
const METHOD_KEYS: Readonly<Record<string, string>> = {
  parser: "파서",
  strategy: "구조화 방식",
};

/** 대체 처리 사유 코드의 표시 문구. 모르는 코드는 원문 그대로 */
const FALLBACK_LABEL: Readonly<Record<string, string>> = {
  summary_generation_cut: "요약 생성 중단",
};

/** 대체 처리 사유의 표시 문구. 모르는 코드는 원문 */
export function fallbackLabel(reason: string): string {
  return FALLBACK_LABEL[reason] ?? reason;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value : null;
}

function integer(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) ? value : null;
}

/**
 * 문서의 표시 이름.
 *
 * @remarks
 * `source_name` → `source_path` 의 마지막 조각 → `source_id` 순서로 대체. 파일명의 `+` 는
 * 원천의 실제 이름일 수 있어 공백으로 바꾸지 않음.
 */
export function documentName(
  doc: Pick<LineageDocument, "source_name" | "source_path" | "source_id">,
) {
  const last = doc.source_path.split("/").filter(Boolean).pop();
  return text(doc.source_name) ?? text(last) ?? doc.source_id;
}

interface RawStep {
  view: StepView;
  sequence: number | null;
  parent: number | null;
  methods: MethodView[];
}

function readStep(raw: Record<string, unknown>, index: number): RawStep {
  const parameters = isRecord(raw.parameters) ? raw.parameters : {};
  const details = isRecord(parameters.details) ? parameters.details : {};
  const name = text(raw.name) ?? `작업 ${index + 1}`;
  const sequence = integer(parameters.sequence);
  const models = Array.isArray(raw.models)
    ? raw.models
        .map((model) => (isRecord(model) ? text(model.name) : text(model)))
        .filter((model): model is string => model !== null)
    : [];
  const methods = Object.entries(METHOD_KEYS).flatMap(([key, label]) => {
    const value = text(details[key]);
    return value ? [{ task: name, label, value }] : [];
  });
  return {
    view: {
      key: sequence === null ? `index-${index}` : `sequence-${sequence}`,
      raw,
      sequence,
      name,
      tool: text(raw.tool),
      models,
      startedAt: text(raw.started_at),
      endedAt: text(raw.ended_at),
      outcome: text(parameters.outcome) ?? text(raw.outcome),
      fallbackReason: text(details.fallback_reason) ?? text(parameters.fallback_reason),
      children: [],
    },
    sequence,
    parent: parameters.parent_sequence === null ? null : integer(parameters.parent_sequence),
    methods,
  };
}

/**
 * 중첩 구조로 만들 수 있는지.
 *
 * @remarks
 * 모든 작업에 고유한 `sequence` 가 있고, 부모가 자신보다 앞선 작업을 가리킬 때만 중첩.
 * 앞선 작업만 허용해 순환을 막음. 하나라도 어긋나면 제공 순서의 평면 목록으로 표시.
 */
function canNest(steps: RawStep[]): boolean {
  const sequences = new Set<number>();
  for (const step of steps) {
    if (step.sequence === null || sequences.has(step.sequence)) return false;
    sequences.add(step.sequence);
  }
  return steps.every(
    (step) =>
      step.parent === null ||
      (step.sequence !== null && sequences.has(step.parent) && step.parent < step.sequence),
  );
}

function readSteps(info: unknown): { steps: RawStep[]; recorded: boolean } {
  if (!isRecord(info) || !Array.isArray(info.steps)) return { steps: [], recorded: false };
  return { steps: info.steps.filter(isRecord).map(readStep), recorded: true };
}

function nestSteps(steps: RawStep[]): StepView[] {
  const bySequence = new Map(steps.map((step) => [step.sequence, step.view]));
  const roots: StepView[] = [];
  for (const step of steps) {
    const parent = step.parent === null ? undefined : bySequence.get(step.parent);
    (parent ? parent.children : roots).push(step.view);
  }
  return roots;
}

function toRunView(run: LineageRun, repeated: boolean): RunView {
  const { steps, recorded } = readSteps(run.lineage_info);
  const nested = steps.length > 0 && canNest(steps);
  const views = steps.map((step) => step.view);
  const known = STAGE_LABEL[run.stage_id];
  return {
    runId: run.run_id,
    stageId: run.stage_id,
    label: known ?? `${run.component_nm}/${run.module_nm}`,
    detail: known && repeated ? run.module_nm : null,
    componentNm: run.component_nm,
    componentVersion: run.component_version,
    moduleNm: run.module_nm,
    attemptSeq: run.attempt_seq,
    inputUri: text(run.input_uri),
    outputUri: text(run.output_uri),
    status: run.status,
    lineageInfo: run.lineage_info,
    requestedAt: run.requested_at,
    completedAt: run.completed_at,
    outputName: text(run.output_uri?.split("/").filter(Boolean).pop()),
    models: views
      .filter((step) => step.models.length > 0)
      .map((step) => ({ task: step.name, models: step.models })),
    methods: steps.flatMap((step) => step.methods),
    fallbacks: views
      .filter((step) => step.outcome === "fallback")
      .map((step) => ({ task: step.name, reason: step.fallbackReason })),
    steps: nested ? nestSteps(steps) : views,
    nested,
    orderBroken: !nested && steps.some((step) => step.sequence !== null || step.parent !== null),
    recorded,
  };
}

/**
 * 계보 문서 하나를 화면 모델로 변환.
 *
 * @remarks
 * `chain` 에 있는 run 만 표시. `last_stage_id` 로 빠진 단계·시각을 만들지 않음. 순번 배치는
 * 처리 순서 안내일 뿐 이웃 run 사이의 실제 간선을 뜻하지 않음.
 */
export function toDocumentView(doc: LineageDocument): DocumentView {
  const chain = [...doc.chain].sort((a, b) => a.sequence_no - b.sequence_no);
  const stageCount = new Map<string, number>();
  for (const run of chain) stageCount.set(run.stage_id, (stageCount.get(run.stage_id) ?? 0) + 1);
  return {
    id: doc.source_id,
    name: documentName(doc),
    path: doc.source_path,
    status: doc.status,
    explicit: doc.lineage_coverage !== "UNRECORDED",
    runs: chain.map((run) => toRunView(run, (stageCount.get(run.stage_id) ?? 0) > 1)),
  };
}
