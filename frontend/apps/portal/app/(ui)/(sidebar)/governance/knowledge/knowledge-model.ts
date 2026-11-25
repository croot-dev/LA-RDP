export const KNOWLEDGE_FILE_ACCEPT = ".md,.txt,.docx,.pptx";
export const MAX_KNOWLEDGE_FILE_BYTES = 100 * 1024 * 1024;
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

/** Picker, drop and submit use the same file policy. A mixed invalid batch is rejected. */
export function validateKnowledgeFiles(
  files: readonly Pick<File, "name" | "size">[],
): string | null {
  if (!files.length) return "파일을 선택해 주세요.";
  if (files.some((file) => !/\.(md|txt|docx|pptx)$/i.test(file.name))) {
    return "MD, TXT, DOCX, PPTX 파일만 업로드할 수 있습니다. ZIP 등 압축 파일은 지원하지 않습니다.";
  }
  if (files.some((file) => !file.size || file.size > MAX_KNOWLEDGE_FILE_BYTES)) {
    return "빈 파일은 업로드할 수 없으며 파일별 최대 크기는 100 MB입니다.";
  }
  if (new Set(files.map((file) => file.name)).size !== files.length) {
    return "같은 이름의 파일은 한 번에 올릴 수 없습니다.";
  }
  return null;
}
