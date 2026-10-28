"use client";

import { useQuery } from "@tanstack/react-query";
import { Check, ChevronDown, FileSearch, Loader2, Pencil, X } from "lucide-react";
import { useState } from "react";
import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { Pagination } from "@/components/ardp/pagination";
import { StatusBadge } from "@/components/ardp/status-badge";
import { useToast } from "@/components/ardp/toast-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useConfirm } from "@/hooks/use-confirm";
import {
  candidateBlockReference,
  candidateEvidenceBlock,
  reviewCandidate,
  updateCandidate,
  type CandidateBlockReference,
  type CandidateEvidence,
  type CandidateRef,
  type ReviewDecision,
} from "@/lib/api/candidates";
import { formatWhen } from "@/lib/format";
import {
  candidateEvidenceBlocksQueryOptions,
  candidateQueryOptions,
  useRefreshCandidates,
} from "@/lib/queries/candidates";
import { expressionTypesQueryOptions } from "@/lib/queries/terms";
import { domainsQueryOptions, getDomainLabel } from "../../_lib/domains";
import { statusTone } from "../../terms/_components/term-ui";

export const KIND_LABEL = { TERM: "용어", EXPRESSION: "표현", RULE: "규칙" } as const;
export const STATUS_LABEL = {
  CANDIDATE: "검토 대기",
  ACTIVE: "승인",
  REJECTED: "반려",
  INACTIVE: "비활성",
} as const;

export function CandidateDetailDialog({
  item,
  onReviewed,
  onClose,
}: {
  item: CandidateRef;
  onReviewed: () => void;
  onClose: () => void;
}) {
  const [page, setPage] = useState(1);
  const query = useQuery(candidateQueryOptions(item, page));
  const types = useQuery(expressionTypesQueryOptions());
  const domains = useQuery(domainsQueryOptions);
  const refresh = useRefreshCandidates();
  const confirm = useConfirm();
  const { toast } = useToast();
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [edit, setEdit] = useState<{ name: string; detail: string } | null>(null);
  const data = query.data;
  const nameLabel = { TERM: "용어명", EXPRESSION: "등록 표현", RULE: "규칙명" }[
    item.candidate_type
  ];
  const close = async () => {
    if (busy) return;
    if (
      (edit !== null || comment.trim()) &&
      !(await confirm({
        title: "작성 중인 내용을 버리시겠습니까?",
        description: "저장하지 않은 수정 내용과 검토 의견이 사라집니다.",
        confirmLabel: "닫기",
      }))
    )
      return;
    onClose();
  };
  const review = async (decision: ReviewDecision) => {
    if (!data || data.status !== "CANDIDATE" || busy || edit) return;
    if (decision === "REJECTED" && !comment.trim()) {
      setError("반려 사유를 입력해 주세요.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await reviewCandidate(item, decision, comment);
      setComment("");
      await refresh();
      toast({
        type: "success",
        title: `후보를 ${decision === "ACTIVE" ? "승인" : "반려"}했습니다.`,
      });
      onReviewed();
    } catch (e) {
      setError(e instanceof Error ? e.message : "검토 결과를 저장하지 못했습니다.");
    } finally {
      setBusy(false);
    }
  };
  const save = async () => {
    if (!edit || !edit.name.trim() || !edit.detail.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      await updateCandidate(item, edit.name, edit.detail);
      setEdit(null);
      await refresh();
      toast({
        type: "success",
        title: "제안 내용을 수정했습니다. 검토 결과는 별도로 선택해 주세요.",
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "수정하지 못했습니다.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <DetailPageContainer
      open
      onClose={() => void close()}
      title="후보 상세"
      description={
        data && !query.isError ? (
          <span className="block text-xs">
            <span className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
              <span className="flex flex-wrap items-center gap-2">
                <Badge variant="secondary">{KIND_LABEL[data.candidate_type]}</Badge>
                <span>후보 #{data.subject_id}</span>
                <StatusBadge tone={statusTone(data.status)}>
                  {STATUS_LABEL[data.status]}
                </StatusBadge>
              </span>
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="break-words">
                  {data.job_ids.length
                    ? data.job_ids.map((id) => `작업 #${id}`).join(" · ")
                    : "연결된 작업 없음"}
                </span>
                <time dateTime={data.updated_at} className="whitespace-nowrap">
                  최근 변경 {formatWhen(data.updated_at, { precision: "minute" })}
                </time>
              </span>
            </span>
            {data.job_ids.length > 1 && (
              <span className="mt-2 block leading-5">
                검토 결과는 이 후보를 참조하는 모든 작업에 공통으로 적용됩니다.
              </span>
            )}
          </span>
        ) : undefined
      }
      busy={busy}
      footerStart={
        <Button variant="outline" onClick={() => void close()}>
          닫기
        </Button>
      }
      footer={
        !query.isError &&
        data?.status === "CANDIDATE" && (
          <>
            <Button
              variant="outline"
              disabled={busy || Boolean(edit)}
              onClick={() => void review("REJECTED")}
            >
              <X className="size-4" />
              반려
            </Button>
            <Button
              disabled={busy || Boolean(edit) || data.evidence_count === 0}
              onClick={() => void review("ACTIVE")}
            >
              <Check className="size-4" />
              {busy ? "저장 중…" : "승인"}
            </Button>
          </>
        )
      }
    >
      {query.isPending ? (
        <div className="space-y-4">
          <Skeleton className="h-7 w-40" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : query.isError || !data ? (
        <div role="alert" className="space-y-3 text-sm">
          <p>{query.error?.message ?? "후보를 불러오지 못했습니다."}</p>
          <Button variant="outline" onClick={() => void query.refetch()}>
            다시 시도
          </Button>
        </div>
      ) : (
        <>
          <div className="space-y-6">
            <section className="space-y-3" aria-label="제안 내용">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold">제안 내용</h3>
                {data.status === "CANDIDATE" && data.candidate_type !== "RULE" && !edit && (
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={busy}
                    onClick={() => {
                      setEdit({
                        name: data.discovered_text,
                        detail:
                          data.candidate_type === "TERM"
                            ? (data.description ?? "")
                            : (data.expression_type ?? ""),
                      });
                    }}
                  >
                    <Pencil className="size-3.5" />
                    수정
                  </Button>
                )}
              </div>
              {data.target_term_id && (
                <div className="space-y-2 border-l-2 py-1 pl-3 text-sm">
                  <p className="text-muted-foreground text-xs">대상 표준용어</p>
                  <p className="break-words font-medium">
                    {data.target_term_nm}{" "}
                    <span className="text-muted-foreground font-normal">
                      #{data.target_term_id}
                    </span>
                  </p>
                  {data.target_term_status !== "ACTIVE" && (
                    <p className="text-status-review text-xs">
                      대상 용어가 활성 상태가 아닙니다. 이 {KIND_LABEL[data.candidate_type]}을
                      승인해도 용어가 활성화되어야 판정에 사용됩니다.
                    </p>
                  )}
                </div>
              )}
              {edit ? (
                <fieldset disabled={busy} className="space-y-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="candidate-name">
                      {nameLabel}
                      {data.candidate_type === "TERM" && (
                        <span className="text-muted-foreground font-normal">(읽기 전용)</span>
                      )}
                    </Label>
                    <Input
                      id="candidate-name"
                      value={edit.name}
                      readOnly={data.candidate_type === "TERM"}
                      className={data.candidate_type === "TERM" ? "bg-muted/30" : undefined}
                      maxLength={200}
                      onChange={(e) => setEdit({ ...edit, name: e.target.value })}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="candidate-domain">
                      도메인 <span className="text-muted-foreground font-normal">(읽기 전용)</span>
                    </Label>
                    <Input
                      id="candidate-domain"
                      value={getDomainLabel(domains.data, data.domain_cd)}
                      readOnly
                      className="bg-muted/30"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="candidate-proposal">
                      {data.candidate_type === "TERM" ? "설명" : "표현 유형"}
                    </Label>
                    {data.candidate_type === "TERM" ? (
                      <Textarea
                        id="candidate-proposal"
                        value={edit.detail}
                        onChange={(e) => setEdit({ ...edit, detail: e.target.value })}
                      />
                    ) : (
                      <Select
                        value={edit.detail}
                        onValueChange={(detail) => setEdit({ ...edit, detail })}
                        disabled={types.isPending || types.isError}
                      >
                        <SelectTrigger id="candidate-proposal">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {types.data?.map((type) => (
                            <SelectItem key={type.code} value={type.code}>
                              {type.code}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    )}
                  </div>
                  {types.isError && data.candidate_type === "EXPRESSION" && (
                    <p role="alert" className="text-destructive text-xs">
                      표현 유형을 불러오지 못했습니다.
                    </p>
                  )}
                  <div className="flex justify-end gap-2">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        setEdit(null);
                      }}
                    >
                      취소
                    </Button>
                    <Button
                      size="sm"
                      disabled={!edit.name.trim() || !edit.detail.trim()}
                      onClick={() => void save()}
                    >
                      수정 저장
                    </Button>
                  </div>
                </fieldset>
              ) : (
                <dl className="grid gap-x-6 gap-y-4 text-sm sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <dt className="text-muted-foreground text-xs">{nameLabel}</dt>
                    <dd className="break-words font-medium [overflow-wrap:anywhere]">
                      {data.discovered_text}
                    </dd>
                  </div>
                  <div className="space-y-1.5">
                    <dt className="text-muted-foreground text-xs">도메인</dt>
                    <dd className="break-words [overflow-wrap:anywhere]">
                      {getDomainLabel(domains.data, data.domain_cd)}
                    </dd>
                  </div>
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
                      <div className="space-y-1.5 sm:col-span-2">
                        <dt className="text-muted-foreground text-xs">규칙 정책 / 유형</dt>
                        <dd>
                          {data.rule_policy} / {data.rule_type}
                        </dd>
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
              )}
            </section>

            <section className="space-y-3" aria-label="발견 근거">
              <h3 className="flex items-center gap-2 text-sm font-semibold">
                <FileSearch className="text-muted-foreground size-4" />
                발견 근거{" "}
                <span className="text-muted-foreground font-normal">{data.evidence_count}건</span>
              </h3>
              {data.evidences.length === 0 ? (
                <p className="text-muted-foreground text-sm">등록된 발견 근거가 없습니다.</p>
              ) : (
                <ol className="space-y-4">
                  {data.evidences.map((evidence) => (
                    <CandidateEvidenceItem
                      key={evidence.evidence_id}
                      evidence={evidence}
                      highlight={data.candidate_type === "RULE" ? "" : data.discovered_text}
                    />
                  ))}
                </ol>
              )}
              {data.evidence_count > 5 && (
                <Pagination
                  page={page}
                  pageSize={5}
                  total={data.evidence_count}
                  onPage={setPage}
                  disabled={busy || query.isFetching}
                  jumpable={false}
                />
              )}
            </section>

            {data.status !== "CANDIDATE" && (
              <section className="space-y-2 text-sm" aria-label="검토 결과">
                <h3 className="font-semibold">검토 결과</h3>
                <p className="text-muted-foreground text-xs">
                  {data.reviewed_by || "검토자 미기록"} · {formatWhen(data.reviewed_at)}
                </p>
                <p className="whitespace-pre-wrap break-words">
                  {data.review_comment || "등록된 검토 의견이 없습니다."}
                </p>
              </section>
            )}
          </div>

          {data.status === "CANDIDATE" && (
            <section className="space-y-3" aria-label="검토 의견">
              <Label htmlFor="candidate-comment">
                검토 의견 <span className="text-muted-foreground font-normal">반려 시 필수</span>
              </Label>
              <Textarea
                id="candidate-comment"
                value={comment}
                disabled={busy}
                placeholder="판단 근거 또는 반려 사유를 입력하세요."
                onChange={(e) => {
                  setComment(e.target.value);
                }}
              />
              {edit && (
                <p className="text-muted-foreground text-xs">
                  수정을 저장하거나 취소한 뒤 검토 결과를 선택해 주세요.
                </p>
              )}
              {error && (
                <p role="alert" className="text-destructive text-sm">
                  {error}
                </p>
              )}
            </section>
          )}
        </>
      )}
    </DetailPageContainer>
  );
}

function CandidateEvidenceItem({
  evidence,
  highlight,
}: {
  evidence: CandidateEvidence;
  highlight: string;
}) {
  const [open, setOpen] = useState(false);
  const reference = candidateBlockReference(evidence);
  return (
    <li className="text-sm">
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
