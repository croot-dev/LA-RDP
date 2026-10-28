import type { components } from "@ardp/api-client";

import { readTextPreview } from "@/lib/text-preview";
import { artifactApiClient, detailOf, fetchPresignedFile } from "./client";

export type RunArtifactUrl = components["schemas"]["Orchestrator_DownloadUrlOut"];

/** 완전한 S3 URI로 다운로드 URL을 발급받는다. */
export async function getStorageDownloadUrl(
  uri: string,
  signal?: AbortSignal,
): Promise<RunArtifactUrl> {
  const { data, error, response } = await artifactApiClient.GET(
    "/api/v1/jobs/definitions/storage/download",
    { params: { query: { uri } }, signal },
  );
  if (error || !data) {
    throw new ArtifactError(`산출물 조회 실패: ${detailOf(error)}`, response.status);
  }
  if (!data.url || !Number.isFinite(data.expires_in) || data.expires_in <= 0) {
    throw new ArtifactError("다운로드 URL 응답이 올바르지 않습니다.", response.status);
  }
  return data;
}

/** 파일 누락과 실행/접속 오류를 화면에서 구분한다. */
export class ArtifactError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly missing = false,
  ) {
    super(message);
    this.name = "ArtifactError";
  }
}

function assertArtifact(jobId: number, runId: string, filename: string) {
  if (!Number.isSafeInteger(jobId) || jobId <= 0) throw new Error("올바르지 않은 Job 번호입니다.");
  if (!runId.trim()) throw new Error("추출 실행 식별자가 없습니다.");
  if (filename.split("/").some((part) => !part || part === "." || part === "..")) {
    throw new Error("올바르지 않은 산출물 경로입니다.");
  }
}

/** run 폴더 기준 경로로 추출 산출물을 조회한다. */
export async function getRunArtifactUrl(
  jobId: number,
  runId: string,
  filename: string,
  signal?: AbortSignal,
): Promise<RunArtifactUrl> {
  assertArtifact(jobId, runId, filename);
  return getRunFileUrl(jobId, runId, filename, signal);
}

/** run 폴더 기준 파일 경로로 실제 다운로드 API에서 서명 URL을 발급받는다. */
export async function getRunFileUrl(
  jobId: number,
  runId: string,
  filename: string,
  signal?: AbortSignal,
): Promise<RunArtifactUrl> {
  assertArtifact(jobId, runId, filename);
  signal?.throwIfAborted();
  const { data, error, response } = await artifactApiClient.GET(
    "/api/v1/jobs/definitions/jobs/{job_id}/runs/{run_id}/download",
    { params: { path: { job_id: jobId, run_id: runId }, query: { filename } }, signal },
  );
  if (error || !data) {
    const detail = detailOf(error);
    throw new ArtifactError(
      `${filename} 조회 실패: ${detail}`,
      response.status,
      response.status === 404 && detail.startsWith("그 run 에 없는 파일"),
    );
  }
  if (!data.url || !Number.isFinite(data.expires_in) || data.expires_in <= 0) {
    throw new ArtifactError("다운로드 URL 응답이 올바르지 않습니다.", response.status);
  }
  return data;
}

/** 추출 산출물 파일 응답. run 폴더 기준 경로를 사용한다. */
export async function getRunArtifactResponse(
  jobId: number,
  runId: string,
  filename: string,
  signal?: AbortSignal,
): Promise<Response> {
  assertArtifact(jobId, runId, filename);
  return getRunFileResponse(jobId, runId, filename, signal);
}

/**
 * run 폴더 기준 경로의 파일 응답.
 *
 * @remarks
 * 서명 만료가 확인된 요청만 한 번 재발급. 그 밖의 401·403 은 권한 문제라 재시도 무의미.
 */
export async function getRunFileResponse(
  jobId: number,
  runId: string,
  filename: string,
  signal?: AbortSignal,
): Promise<Response> {
  return getSignedFileResponse(
    () => getRunFileUrl(jobId, runId, filename, signal),
    filename,
    signal,
  );
}

/** 원본 스토리지 파일도 산출물과 동일하게 서명 만료·HTTP 오류를 처리한다. */
export function getStorageFileResponse(uri: string, signal?: AbortSignal): Promise<Response> {
  return getSignedFileResponse(() => getStorageDownloadUrl(uri, signal), "원본", signal);
}

export async function getStorageTextPreview(uri: string, signal?: AbortSignal) {
  const response = await getStorageFileResponse(uri, signal);
  return readTextPreview(response, signal);
}

async function getSignedFileResponse(
  issueUrl: () => Promise<RunArtifactUrl>,
  filename: string,
  signal?: AbortSignal,
): Promise<Response> {
  for (let attempt = 0; attempt < 2; attempt += 1) {
    signal?.throwIfAborted();
    const issuedAt = Date.now();
    const { url, expires_in: expiresIn } = await issueUrl();
    const response = await fetchPresignedFile(url, signal);
    if (response.ok) return response;
    const body = await response.text();
    const expired =
      (response.status === 401 || response.status === 403) &&
      (Date.now() - issuedAt >= expiresIn * 1000 ||
        /ExpiredToken|RequestExpired|Request has expired/i.test(body));
    if (expired && attempt === 0) continue;
    throw new ArtifactError(
      response.status === 404
        ? `${filename} 파일이 없습니다.`
        : `${filename} 다운로드 실패 (HTTP ${response.status}).`,
      response.status,
      response.status === 404,
    );
  }
  throw new ArtifactError("다운로드 URL이 만료되었습니다.", 403);
}

export async function getRunArtifactText(
  jobId: number,
  runId: string,
  filename: string,
  signal?: AbortSignal,
): Promise<string> {
  const response = await getRunArtifactResponse(jobId, runId, filename, signal);
  const text = await response.text();
  signal?.throwIfAborted();
  return text;
}
