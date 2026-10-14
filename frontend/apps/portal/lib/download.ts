/**
 * 브라우저 파일 저장.
 *
 * @packageDocumentation
 */

import { getRunFileResponse, getStorageDownloadUrl } from "./api/artifacts";

/** 패키지 산출물 다운로드를 브라우저에 위임한다. 완료 여부는 브라우저에서 확인한다. */
export async function downloadStorageFile(uri: string): Promise<void> {
  const { url } = await getStorageDownloadUrl(uri);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = uri.split("/").pop() || "artifact";
  // 다른 출처에서는 download 속성이 무시될 수 있어 현재 화면을 보호한다.
  anchor.target = "_blank";
  anchor.rel = "noopener noreferrer";
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
}

/**
 * Blob 의 파일 저장. 브라우저의 다운로드 처리 경유.
 *
 * @param blob - 저장할 내용
 * @param filename - 저장 파일 이름. 경로 구분자 미포함
 */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = "noopener";
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  // 클릭 직후 해제 시 일부 브라우저에서 다운로드 시작 전 URL 무효화
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * run 폴더의 파일 다운로드.
 *
 * @remarks
 * 서명 URL 로 바로 이동하지 않고 Blob 을 거치는 이유는 `download` 속성이 다른 출처 URL 에
 * 적용되지 않기 때문. 바로 이동하면 PDF 등은 저장 대신 새 화면으로 열리고 이름도
 * 스토리지 키를 따름. 파일 전체를 메모리에 올리므로 대용량 파일에는 부적합.
 *
 * @param filename - run 폴더 기준 경로. 하위 경로 허용
 * @param options.saveAs - 저장 파일 이름. 미지정 시 `filename` 의 마지막 조각
 *
 * @example
 * ```ts
 * await downloadRunFile(7, "1f3c…", "data/extract/extracted.md", { saveAs: "manual.md" });
 * ```
 */
export async function downloadRunFile(
  jobId: number,
  runId: string,
  filename: string,
  options: { saveAs?: string; signal?: AbortSignal } = {},
): Promise<void> {
  const response = await getRunFileResponse(jobId, runId, filename, options.signal);
  const blob = await response.blob();
  options.signal?.throwIfAborted();
  saveBlob(blob, options.saveAs ?? filename.split("/").pop() ?? filename);
}
