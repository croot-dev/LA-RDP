import { queryOptions } from "@tanstack/react-query";
import { getRunFileUrl, getStorageDownloadUrl, type RunArtifactUrl } from "@/lib/api/artifacts";

/** 완전한 S3 URI의 서명 URL을 만료 직전까지 공유한다. */
export function storageFileUrlQueryOptions(uri: string) {
  return queryOptions<RunArtifactUrl>({
    queryKey: ["storage-file-url", uri],
    queryFn: ({ signal }) => getStorageDownloadUrl(uri, signal),
    staleTime: (query) => Math.max(0, (query.state.data?.expires_in ?? 0) * 1000 - 5000),
    gcTime: 60_000,
    retry: false,
    refetchOnWindowFocus: false,
  });
}

/** 파일별 서명 URL을 실제 만료 5초 전까지 공유한다. */
export function runFileUrlQueryOptions(jobId: number, runId: string, filename: string) {
  return queryOptions<RunArtifactUrl>({
    queryKey: ["run-file-url", jobId, runId, filename],
    queryFn: ({ signal }) => getRunFileUrl(jobId, runId, filename, signal),
    staleTime: (query) => Math.max(0, (query.state.data?.expires_in ?? 0) * 1000 - 5000),
    gcTime: 60_000,
    retry: false,
    refetchOnWindowFocus: false,
  });
}
