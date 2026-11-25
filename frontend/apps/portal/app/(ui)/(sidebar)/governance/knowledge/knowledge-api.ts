import { detailOf, requestKnowledge } from "@/lib/api/client";
import { TERMINAL_JOB_STATUSES, type BuildJob, type KnowledgeBuildMode } from "./knowledge-model";

export async function readKnowledgeJson<T>(request: Promise<Response>): Promise<T> {
  const response = await request;
  const payload: unknown = await response.json();
  if (!response.ok) throw new Error(detailOf(payload));
  return payload as T;
}

export async function loadKnowledgeJob(
  jobId: string,
  signal?: AbortSignal,
  allowMissing = false,
): Promise<BuildJob | null> {
  const response = await requestKnowledge(
    "governance-builder",
    `v1/knowledge_build/status?job_id=${encodeURIComponent(jobId)}`,
    { signal },
  );
  const payload = (await response.json()) as {
    code: string;
    message: string;
    data: BuildJob | null;
  };
  if (allowMissing && payload.code === "job_not_found") return null;
  if (!response.ok || !payload.data) throw new Error(payload.message || detailOf(payload));
  return payload.data;
}

/** Upload the complete batch before submitting one build. Readiness API is still pending. */
export async function uploadAndStartKnowledge({
  files,
  outputUri,
  embeddingModel,
  mode,
  trackedJobId,
  onProgress,
}: {
  files: File[];
  outputUri: string;
  embeddingModel: string;
  mode: KnowledgeBuildMode;
  trackedJobId: string;
  onProgress: (message: string) => void;
}): Promise<string> {
  // TODO: Replace healthcheck with module-wide readiness/reservation API when available.
  onProgress("서버 연결 상태를 확인하는 중…");
  const healthResponse = await requestKnowledge(
    "governance-builder",
    "v1/knowledge_build/healthcheck",
    { signal: AbortSignal.timeout(10000) },
  );
  const health = await healthResponse.json();
  if (!healthResponse.ok || health.code !== "success") {
    throw new Error(health.message || "지식 생성 서버에 연결할 수 없습니다.");
  }
  if (trackedJobId) {
    const job = await loadKnowledgeJob(trackedJobId, AbortSignal.timeout(10000), true);
    if (job && !TERMINAL_JOB_STATUSES.has(job.status)) {
      throw new Error(
        "이미 실행 중인 지식 생성 작업이 있습니다. 작업이 종료된 후 다시 시도해 주세요.",
      );
    }
  }
  const timestamp = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date());
  const batch =
    ["year", "month", "day", "hour", "minute", "second"]
      .map((type) => timestamp.find((part) => part.type === type)?.value)
      .join("") +
    "_" +
    crypto.randomUUID().slice(0, 8);
  let inputUri = "";
  for (const [index, file] of files.entries()) {
    onProgress(`파일 업로드 중 ${index + 1}/${files.length} · ${file.name}`);
    const response = await requestKnowledge(
      "governance",
      `v1/knowledge_lance/upload?batch=${batch}&filename=${encodeURIComponent(file.name)}`,
      { method: "POST", body: file },
    );
    const payload = await response.json();
    if (!response.ok) throw new Error(detailOf(payload));
    inputUri = payload.input_uri;
  }
  onProgress("지식 생성 작업을 시작하는 중…");
  const response = await requestKnowledge("governance-builder", "v1/knowledge_build/execute", {
    method: "POST",
    body: {
      input_uri: inputUri,
      output_uri: outputUri,
      mode,
      thinking: true,
      embedding_model: embeddingModel,
    },
  });
  const payload = await response.json();
  if (!response.ok || !payload.data?.job_id) throw new Error(payload.message || detailOf(payload));
  return payload.data.job_id;
}
