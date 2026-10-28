import type { paths } from "@ardp/api-client";
import { readJsonLines, type JsonLines } from "@/lib/jsonl";
import { getStorageFileResponse } from "./artifacts";
import { apiClient, detailOf } from "./client";

type ListOperation = paths["/api/v1/governance/candidates"]["get"];
export type CandidateFilter = NonNullable<ListOperation["parameters"]["query"]>;
export type CandidatePage = ListOperation["responses"][200]["content"]["application/json"];
export type Candidate = CandidatePage["items"][number];
export type CandidateDetail =
  paths["/api/v1/governance/candidates/{candidate_type}/{subject_id}"]["get"]["responses"][200]["content"]["application/json"];
export type CandidateRef = Pick<Candidate, "candidate_type" | "subject_id">;
export type CandidateEvidence = CandidateDetail["evidences"][number];
export type CandidateBlockReference = { uri: string; blockId: string };
export type ReviewDecision = "ACTIVE" | "REJECTED";

export const candidateKey = (item: CandidateRef) => `${item.candidate_type}:${item.subject_id}`;

/** 참조에 기록된 파일과 블록 ID만 사용한다. Job/run으로 경로를 추정하지 않는다. */
export function candidateBlockReference(
  evidence: Pick<CandidateEvidence, "ref_type" | "ref_id">,
): CandidateBlockReference | null {
  if (evidence.ref_type !== "block") return null;
  const separator = evidence.ref_id.indexOf("#");
  if (separator < 0) return null;
  const uri = evidence.ref_id.slice(0, separator);
  if (!/^s3:\/\/[^/?#]+\/(?:[^?#]*\/)?blocks\.jsonl$/.test(uri)) return null;
  try {
    const blockId = decodeURIComponent(evidence.ref_id.slice(separator + 1));
    return blockId.trim() ? { uri, blockId } : null;
  } catch {
    return null;
  }
}

/** 파일 단위로 공유하는 근거 텍스트. 헤더가 없어도 실제 읽은 양을 20 MiB로 제한한다. */
export async function getCandidateEvidenceBlocks(uri: string, signal?: AbortSignal) {
  const response = await getStorageFileResponse(uri, signal);
  return readJsonLines(response, signal, 20 * 1024 * 1024);
}

export function candidateEvidenceBlock(file: JsonLines, blockId: string) {
  const matches = file.entries
    .map(({ value }) => value)
    .filter(
      (value): value is Record<string, unknown> =>
        value !== null &&
        typeof value === "object" &&
        "block_id" in value &&
        value.block_id === blockId,
    );
  if (!matches.length)
    throw new Error(
      file.errorCount
        ? `블록 파일 일부를 읽지 못해 ${blockId}의 텍스트를 확인할 수 없습니다.`
        : `참조한 블록(${blockId})을 파일에서 찾을 수 없습니다.`,
    );
  if (matches.length > 1)
    throw new Error(`블록 ID(${blockId})가 중복되어 내용을 특정할 수 없습니다.`);
  const block = matches[0]!;
  if (typeof block.text !== "string") throw new Error("참조한 블록에 text 필드가 없습니다.");
  return {
    text: block.text,
    page: typeof block.page === "number" && Number.isFinite(block.page) ? block.page : null,
    generated: block.epistemic_status === "generated",
    invalidLines: file.errorCount,
  };
}

export async function listCandidates(query: CandidateFilter, signal?: AbortSignal) {
  const { data, error } = await apiClient.GET("/api/v1/governance/candidates", {
    params: { query },
    signal,
  });
  if (!data) throw new Error(detailOf(error));
  return data;
}

export async function getCandidate(item: CandidateRef, evidence_page = 1, signal?: AbortSignal) {
  const { data, error } = await apiClient.GET(
    "/api/v1/governance/candidates/{candidate_type}/{subject_id}",
    { params: { path: item, query: { evidence_page } }, signal },
  );
  if (!data) throw new Error(detailOf(error));
  return data;
}

export async function reviewCandidate(item: CandidateRef, status: ReviewDecision, comment: string) {
  const body = { status, review_comment: comment.trim() || null };
  if (status === "REJECTED" && !body.review_comment) throw new Error("반려 사유를 입력해 주세요.");
  const result =
    item.candidate_type === "TERM"
      ? await apiClient.POST("/api/v1/governance/terms/{term_id}/status", {
          params: { path: { term_id: item.subject_id } },
          body,
        })
      : item.candidate_type === "EXPRESSION"
        ? await apiClient.POST("/api/v1/governance/expressions/{expression_id}/status", {
            params: { path: { expression_id: item.subject_id } },
            body,
          })
        : await apiClient.POST("/api/v1/governance/rules/{rule_id}/status", {
            params: { path: { rule_id: item.subject_id } },
            body,
          });
  if (!result.data) throw new Error(detailOf(result.error));
}

/** 개별 요청 결과를 보존한다. 일부 실패를 전체 성공으로 표시하거나 다시 처리하지 않는다. */
export async function reviewCandidates(
  items: Candidate[],
  status: ReviewDecision,
  comment: string,
) {
  const succeeded: Candidate[] = [];
  const failed: { item: Candidate; message: string }[] = [];
  // 같은 묶음의 용어부터 처리해 표현·규칙이 활성 용어를 참조할 수 있게 한다.
  const ordered = [...items].sort(
    (a, b) => Number(b.candidate_type === "TERM") - Number(a.candidate_type === "TERM"),
  );
  for (const item of ordered) {
    try {
      await reviewCandidate(item, status, comment);
      succeeded.push(item);
    } catch (error) {
      failed.push({
        item,
        message: error instanceof Error ? error.message : "처리하지 못했습니다.",
      });
    }
  }
  return { succeeded, failed };
}

export async function updateCandidate(item: CandidateRef, name: string, detail: string) {
  if (item.candidate_type === "RULE") throw new Error("규칙 내용은 수정할 수 없습니다.");
  const result =
    item.candidate_type === "TERM"
      ? await apiClient.PATCH("/api/v1/governance/terms/{term_id}", {
          params: { path: { term_id: item.subject_id } },
          body: { description: detail.trim() },
        })
      : await apiClient.PATCH("/api/v1/governance/expressions/{expression_id}", {
          params: { path: { expression_id: item.subject_id } },
          body: { expression: name.trim(), expression_type: detail },
        });
  if (!result.data) throw new Error(detailOf(result.error));
}
