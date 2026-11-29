import type { GdUploadRules } from "@/lib/api/gd-groups";

export const KNOWLEDGE_JOB_STORAGE_KEY = "ardp:knowledge-build-job-id";
export const TERMINAL_JOB_STATUSES = new Set(["completed", "failed", "cancelled"]);

/** 지식 생성 방식. `upsert` 는 기존 지식에 추가, `replace` 는 기존 지식을 이번 파일 기준으로 교체. */
export type KnowledgeBuildMode = "upsert" | "replace";

export const KNOWLEDGE_BUILD_MODES: readonly {
  value: KnowledgeBuildMode;
  title: string;
  description: string;
}[] = [
  { value: "upsert", title: "추가", description: "기존 지식은 두고 이번 파일의 지식을 더합니다." },
  {
    value: "replace",
    title: "교체",
    description: "기존 지식을 지우고 이번 파일로 다시 만듭니다.",
  },
];

export type BuildJob = {
  job_id: string;
  status: string;
  input_uri: string;
  mode: string;
  started_at: string;
  ended_at: string | null;
  step: string | null;
  progress: {
    documents_done: number;
    documents_total: number;
    sections_done: number;
    sections_total: number;
  };
  error: { message: string } | null;
};

/** 허용 확장자 표시용 이름. `[".md", ".pdf"]` → `"MD · PDF"`. */
export function suffixLabel(rules: GdUploadRules): string {
  return rules.suffixes.map((suffix) => suffix.replace(/^\./, "").toUpperCase()).join(" · ");
}

/** 최대 크기 표시. 서버 설정이 MB 단위라 MB 로 표시. */
export function maxSizeLabel(rules: GdUploadRules): string {
  return `${Math.round(rules.max_file_bytes / (1024 * 1024))} MB`;
}

/**
 * 파일 선택 · 드롭 · 제출에 같은 규칙 적용. 하나라도 어긋나면 묶음 전체 거절.
 *
 * @param rules - 아직 못 받았으면 확장자 · 크기 검사는 서버에 맡긴다
 */
export function validateKnowledgeFiles(
  files: readonly Pick<File, "name" | "size">[],
  rules: GdUploadRules | undefined,
): string | null {
  if (!files.length) return "파일을 선택해 주세요.";
  if (files.some((file) => !file.size)) return "빈 파일은 업로드할 수 없습니다.";
  if (rules) {
    const suffixes = rules.suffixes;
    if (files.some((file) => !suffixes.some((s) => file.name.toLowerCase().endsWith(s)))) {
      return `${suffixLabel(rules)} 파일만 업로드할 수 있습니다. ZIP 등 압축 파일은 지원하지 않습니다.`;
    }
    if (files.some((file) => file.size > rules.max_file_bytes)) {
      return `파일별 최대 크기는 ${maxSizeLabel(rules)}입니다.`;
    }
  }
  if (new Set(files.map((file) => file.name)).size !== files.length) {
    return "같은 이름의 파일은 한 번에 올릴 수 없습니다.";
  }
  return null;
}
