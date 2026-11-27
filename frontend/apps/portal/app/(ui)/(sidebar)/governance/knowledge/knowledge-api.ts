import { detailOf } from "@/lib/api/client";

/** Lance 미리보기 응답 읽기. 실패 응답은 본문의 사유로 예외 발생. */
export async function readKnowledgeJson<T>(request: Promise<Response>): Promise<T> {
  const response = await request;
  const payload: unknown = await response.json();
  if (!response.ok) throw new Error(detailOf(payload));
  return payload as T;
}
