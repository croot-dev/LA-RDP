import type { TermDetail } from "@/lib/api/terms";
import { typography } from "@/lib/ui-presets";

/** 검토 정보는 기본정보 수정 폼과 분리된 읽기 전용 영역이다. */
export function TermReviewInfo({ term: data }: { term: TermDetail }) {
  return (
    <section className="space-y-2">
      <h3 className={typography.cardTitle}>검토 정보</h3>
      {data.review_comment?.trim() || data.reviewed_by || data.reviewed_at ? (
        <dl className="bg-muted/40 grid gap-x-4 gap-y-3 rounded-lg border p-4 sm:grid-cols-[auto_minmax(0,1fr)]">
          <dt className={typography.dataLabel}>검토자</dt>
          <dd className={typography.body}>{data.reviewed_by || "미기록"}</dd>
          <dt className={typography.dataLabel}>검토일</dt>
          <dd className={typography.body}>
            {data.reviewed_at
              ? new Intl.DateTimeFormat("ko-KR", {
                  dateStyle: "medium",
                  timeStyle: "short",
                }).format(new Date(data.reviewed_at))
              : "미기록"}
          </dd>
          <dt className={typography.dataLabel}>검토 의견</dt>
          <dd
            className={`${typography.body} whitespace-pre-wrap break-words [overflow-wrap:anywhere]`}
          >
            {data.review_comment?.trim() ? data.review_comment : "등록된 검토 의견이 없습니다."}
          </dd>
        </dl>
      ) : (
        <p className="text-muted-foreground rounded-lg border p-4 text-sm">
          등록된 검토 정보가 없습니다.
        </p>
      )}
    </section>
  );
}
