import type { CandidateDetail } from "@/lib/api/candidates";
import { KIND_LABEL } from "./candidate-labels";

/** 후보 제안의 읽기 전용 값. 제목·편집 동작과 외곽 레이아웃은 화면에서 구성한다. */
export function CandidateProposal({
  data,
  domainLabel,
}: {
  data: CandidateDetail;
  domainLabel: string;
}) {
  const nameLabel = { TERM: "용어명", EXPRESSION: "등록 표현", RULE: "규칙명" }[
    data.candidate_type
  ];

  return (
    <dl className="grid gap-x-6 gap-y-4 text-sm sm:grid-cols-2">
      <div className="space-y-1.5">
        <dt className="text-muted-foreground text-xs">{nameLabel}</dt>
        <dd className="break-words font-medium [overflow-wrap:anywhere]">{data.discovered_text}</dd>
      </div>
      <div className="space-y-1.5">
        <dt className="text-muted-foreground text-xs">도메인</dt>
        <dd className="break-words [overflow-wrap:anywhere]">{domainLabel}</dd>
      </div>
      {data.target_term_id !== null && (
        <div className="space-y-1.5 sm:col-span-2">
          <dt className="text-muted-foreground text-xs">대상 표준 용어</dt>
          <dd className="space-y-1.5">
            <p className="break-words font-medium [overflow-wrap:anywhere]">
              {data.target_term_nm || "용어명 미제공"}{" "}
              <span className="text-muted-foreground font-normal">#{data.target_term_id}</span>
            </p>
            {data.target_term_status !== "ACTIVE" && (
              <p className="text-status-review text-xs leading-5">
                대상 용어가 활성 상태가 아닙니다. 이 {KIND_LABEL[data.candidate_type]}을 승인해도
                용어가 활성화되어야 판정에 사용됩니다.
              </p>
            )}
          </dd>
        </div>
      )}
      {data.expression_type && (
        <div className="space-y-1.5 sm:col-span-2">
          <dt className="text-muted-foreground text-xs">표현 유형</dt>
          <dd>{data.expression_type}</dd>
        </div>
      )}
      {data.candidate_type !== "EXPRESSION" && (
        <div className="space-y-1.5 sm:col-span-2">
          <dt className="text-muted-foreground text-xs">설명</dt>
          <dd className="whitespace-pre-wrap break-words leading-6 [overflow-wrap:anywhere]">
            {data.description || "등록된 설명이 없습니다."}
          </dd>
        </div>
      )}
      {data.candidate_type === "RULE" && (
        <>
          <div className="space-y-1.5">
            <dt className="text-muted-foreground text-xs">규칙 정책</dt>
            <dd className="break-words">{data.rule_policy || "미지정"}</dd>
          </div>
          <div className="space-y-1.5">
            <dt className="text-muted-foreground text-xs">규칙 유형</dt>
            <dd className="break-words">{data.rule_type || "미지정"}</dd>
          </div>
          <div className="space-y-1.5 sm:col-span-2">
            <dt className="text-muted-foreground text-xs">검사식</dt>
            <dd>
              <pre className="bg-muted/30 overflow-auto whitespace-pre-wrap break-all border-l-2 p-3 text-xs">
                {data.pattern || "검사식 없음"}
              </pre>
            </dd>
          </div>
        </>
      )}
    </dl>
  );
}
