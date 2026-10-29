"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronDown, FileSearch, Loader2 } from "lucide-react";
import { useState } from "react";
import { Pagination } from "@/components/ardp/pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import {
  candidateBlockReference,
  candidateEvidenceBlock,
  type CandidateBlockReference,
  type CandidateDetail,
  type CandidateEvidence,
} from "@/lib/api/candidates";
import { candidateEvidenceBlocksQueryOptions } from "@/lib/queries/candidates";

export function CandidateEvidenceList({
  data,
  page,
  onPage,
  disabled = false,
  isFetching = false,
  currentJobId,
}: {
  data: CandidateDetail;
  page: number;
  onPage: (page: number) => void;
  disabled?: boolean;
  isFetching?: boolean;
  currentJobId?: number;
}) {
  return (
    <section className="space-y-3" aria-label="발견 근거">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-sm font-semibold">
          <FileSearch className="text-muted-foreground size-4" aria-hidden="true" />
          발견 근거
          <span className="text-muted-foreground font-normal tabular-nums">
            {data.evidence_count.toLocaleString()}건
          </span>
        </h3>
        {isFetching && (
          <span role="status" className="text-muted-foreground flex items-center gap-1 text-xs">
            <Loader2 className="size-3 animate-spin" aria-hidden="true" />
            불러오는 중
          </span>
        )}
      </div>
      {data.evidences.length === 0 ? (
        <p className="text-muted-foreground text-sm">등록된 발견 근거가 없습니다.</p>
      ) : (
        <ol className="space-y-4">
          {data.evidences.map((evidence) => (
            <CandidateEvidenceItem
              key={evidence.evidence_id}
              evidence={evidence}
              highlight={data.candidate_type === "RULE" ? "" : data.discovered_text}
              currentJobId={currentJobId}
            />
          ))}
        </ol>
      )}
      {data.evidence_count > 5 && (
        <Pagination
          page={page}
          pageSize={5}
          total={data.evidence_count}
          unit="건"
          onPage={onPage}
          disabled={disabled || isFetching}
          jumpable={false}
        />
      )}
    </section>
  );
}

export function CandidateEvidenceItem({
  evidence,
  highlight,
  currentJobId,
}: {
  evidence: CandidateEvidence;
  highlight: string;
  currentJobId?: number;
}) {
  const [open, setOpen] = useState(false);
  const reference = candidateBlockReference(evidence);
  const isCurrentJob = currentJobId !== undefined && evidence.job_id === String(currentJobId);
  return (
    <li className="text-sm">
      {!isCurrentJob && (
        <p className="text-muted-foreground mb-1 text-xs">
          {evidence.job_id
            ? `${currentJobId === undefined ? "작업" : "다른 작업"} #${evidence.job_id}`
            : "연결된 작업 정보 없음"}
        </p>
      )}
      <Collapsible open={open} onOpenChange={setOpen}>
        <CollapsibleTrigger className="focus-visible:ring-ring flex w-full cursor-pointer flex-wrap items-center gap-x-1 gap-y-1 py-1 text-left outline-none focus-visible:ring-2">
          <ChevronDown
            className={`text-muted-foreground size-4 shrink-0 transition-transform ${open ? "" : "-rotate-90"}`}
            aria-hidden="true"
          />
          <span className="min-w-0 flex-1 break-words font-medium">
            {reference?.blockId ?? `근거 #${evidence.evidence_id}`}
          </span>
          <span className="text-muted-foreground whitespace-nowrap text-xs">
            신뢰도{" "}
            <strong className="text-foreground">
              {evidence.ref_confidence == null
                ? "미제공"
                : `${Math.round(evidence.ref_confidence * 100)}%`}
            </strong>
          </span>
        </CollapsibleTrigger>
        <div className="bg-muted ml-4 rounded-md p-3">
          <p className="whitespace-pre-wrap break-words [overflow-wrap:anywhere]">
            {evidence.ref_reason || "사유 미제공"}
          </p>
          <CollapsibleContent className="mt-3 space-y-3">
            <div className="bg-card rounded-sm p-3">
              {open &&
                (reference ? (
                  <CandidateBlockText reference={reference} highlight={highlight} />
                ) : (
                  <p className="text-muted-foreground text-sm">
                    {evidence.ref_type === "block"
                      ? "참조 위치에 blocks.jsonl 경로와 블록 ID가 없어 텍스트를 조회할 수 없습니다."
                      : "이 근거는 블록 참조가 아니어서 블록 텍스트를 표시할 수 없습니다."}
                  </p>
                ))}
            </div>
            <div>
              <p className="text-muted-foreground mb-1 text-xs">참조 위치</p>
              <p className="break-all font-mono text-xs">{evidence.ref_id}</p>
            </div>
            {evidence.run_id && (
              <details className="text-muted-foreground text-xs">
                <summary className="cursor-pointer">출처 ID</summary>
                <p className="mt-2 break-all font-mono">{evidence.run_id}</p>
              </details>
            )}
          </CollapsibleContent>
        </div>
      </Collapsible>
    </li>
  );
}

/** 제안명은 정규식이 아닌 문자열로 매칭하고, 원문은 React 텍스트 노드로 보존한다. */
function highlightBlockText(text: string, keyword: string) {
  const term = keyword.trim();
  if (!term) return text;
  const escaped = term.replace(/[.*+?^$(){}|[\]\\]/g, "\\$&");
  return text.split(new RegExp("(" + escaped + ")", "giu")).map((part, index) =>
    index % 2 === 1 ? (
      <mark key={index} className="bg-amber-200/80 text-inherit dark:bg-amber-500/30">
        {part}
      </mark>
    ) : (
      part
    ),
  );
}

function CandidateBlockText({
  reference,
  highlight,
}: {
  reference: CandidateBlockReference;
  highlight: string;
}) {
  const query = useQuery({
    ...candidateEvidenceBlocksQueryOptions(reference.uri),
    select: (file) => candidateEvidenceBlock(file, reference.blockId),
  });
  if (query.isPending)
    return (
      <p role="status" className="text-muted-foreground flex items-center gap-2 text-xs">
        <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
        블록 텍스트를 불러오는 중…
      </p>
    );
  if (query.isError)
    return (
      <div role="alert" className="space-y-2">
        <p className="text-destructive text-sm">{query.error.message}</p>
        <Button size="sm" variant="outline" onClick={() => void query.refetch()}>
          다시 조회
        </Button>
      </div>
    );
  const block = query.data;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <h4 className="font-medium">블록 텍스트</h4>
        {block.page !== null && <span className="text-muted-foreground">{block.page}페이지</span>}
        {block.generated && <Badge variant="outline">모델 생성 텍스트</Badge>}
      </div>
      <p className="max-h-80 overflow-y-auto whitespace-pre-wrap break-words leading-6 [overflow-wrap:anywhere]">
        {block.text ? highlightBlockText(block.text, highlight) : "이 블록에는 텍스트가 없습니다."}
      </p>
      {block.invalidLines > 0 && (
        <p className="text-muted-foreground text-xs">
          파일에서 읽지 못한 줄이 {block.invalidLines}개 있습니다. 선택한 블록의 텍스트는
          조회했습니다.
        </p>
      )}
    </div>
  );
}
