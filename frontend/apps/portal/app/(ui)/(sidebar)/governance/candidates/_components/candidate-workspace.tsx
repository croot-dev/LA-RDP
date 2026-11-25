"use client";

import { useQuery } from "@tanstack/react-query";
import { Check, ClipboardCheck, Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import { DataTable } from "@/components/ardp/data-table";
import { DomainSelect } from "@/components/ardp/domain-select";
import { pageTabsListClassName, pageTabsTriggerClassName } from "@/components/ardp/page-tabs";
import { Pagination } from "@/components/ardp/pagination";
import { useToast } from "@/components/ardp/toast-provider";
import { KIND_LABEL, STATUS_LABEL } from "@/components/governance/candidates/candidate-labels";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { TableCell, TableHead } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import {
  candidateKey,
  reviewCandidates,
  type Candidate,
  type CandidateRef,
  type ReviewDecision,
} from "@/lib/api/candidates";
import { getDomainLabel } from "@/lib/domains";
import { formatWhen } from "@/lib/format";
import { candidatesQueryOptions, useRefreshCandidates } from "@/lib/queries/candidates";
import { domainsQueryOptions } from "@/lib/queries/domains";

import { CandidateDetailDialog } from "./candidate-detail";

export function CandidateWorkspace() {
  const [status, setStatus] = useState<Candidate["status"]>("CANDIDATE");
  const [kind, setKind] = useState<Candidate["candidate_type"] | "ALL">("ALL");
  const [domain, setDomain] = useState<string | null>(null);
  const [jobId, setJobId] = useState<number | undefined>();
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [focused, setFocused] = useState<CandidateRef | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [batch, setBatch] = useState<{ items: Candidate[]; decision: ReviewDecision } | null>(null);
  const [comment, setComment] = useState("");
  const [failures, setFailures] = useState<{ item: Candidate; message: string }[]>([]);
  const query = useQuery(
    candidatesQueryOptions({
      status,
      candidate_type: kind === "ALL" ? undefined : kind,
      domain_cd: domain ?? "",
      job_id: jobId,
      q,
      page,
      size,
    }),
  );
  const domains = useQuery(domainsQueryOptions);
  const refresh = useRefreshCandidates();
  const { toast } = useToast();
  const rows = query.data?.items ?? [];
  const candidateDomainCodes = new Set(query.data?.domain_cds ?? []);
  const candidateDomains = (domains.data ?? []).filter((item) =>
    candidateDomainCodes.has(item.code),
  );
  const selectedRows = rows.filter(
    (item) => item.status === "CANDIDATE" && selected.has(candidateKey(item)),
  );
  const pending = rows.filter((item) => item.status === "CANDIDATE");
  const locked = busy || query.isFetching;

  useEffect(() => {
    if (query.data && page > query.data.total_pages) setPage(query.data.total_pages);
  }, [page, query.data]);

  const changeView = (change: () => void) => {
    if (busy) return;
    setFocused(null);
    setSelected(new Set());
    setPage(1);
    change();
  };
  const choose = (item: Candidate) => {
    if (busy) return;
    setFocused(item);
  };
  const search = () => {
    changeView(() => setQ(input.trim()));
  };
  const openBatch = (decision: ReviewDecision) => {
    if (busy || !selectedRows.length) return;
    setFocused(null);
    setComment("");
    setFailures([]);
    setBatch({ items: selectedRows, decision });
  };
  const submitBatch = async () => {
    if (!batch || busy || (batch.decision === "REJECTED" && !comment.trim())) return;
    setBusy(true);
    try {
      const result = await reviewCandidates(batch.items, batch.decision, comment);
      setFailures(result.failed);
      setSelected(new Set(result.failed.map(({ item }) => candidateKey(item))));
      if (result.failed.length)
        setBatch({ ...batch, items: result.failed.map(({ item }) => item) });
      else setBatch(null);
      await refresh();
      toast({
        type: result.failed.length ? "warning" : "success",
        title: `${result.succeeded.length}건 ${batch.decision === "ACTIVE" ? "승인" : "반려"}${result.failed.length ? ` · ${result.failed.length}건 실패` : " 완료"}`,
      });
    } finally {
      setBusy(false);
    }
  };
  const toggle = (key: string, checked: boolean) =>
    setSelected((previous) => {
      const next = new Set(previous);
      if (checked) next.add(key);
      else next.delete(key);
      return next;
    });

  return (
    <div>
      <Tabs
        value={status}
        onValueChange={(value) => changeView(() => setStatus(value as Candidate["status"]))}
        className="min-w-0 gap-5"
      >
        <div className="overflow-x-auto border-b">
          <TabsList variant="line" className={pageTabsListClassName} aria-label="검토 상태">
            {(Object.keys(STATUS_LABEL) as Candidate["status"][]).map((value) => (
              <TabsTrigger
                key={value}
                value={value}
                disabled={busy}
                className={pageTabsTriggerClassName}
              >
                {STATUS_LABEL[value]}{" "}
                <span className="text-xs tabular-nums">
                  {query.data?.counts[value]?.toLocaleString() ?? "?"}
                </span>
              </TabsTrigger>
            ))}
          </TabsList>
        </div>
        <TabsContent value={status} className="min-w-0">
          <Card className="gap-0 py-0">
            <section aria-label="후보 필터" className="px-6 pt-2">
              <fieldset disabled={busy} className="flex min-w-0 flex-wrap items-center gap-3 py-4">
                <Select
                  value={kind}
                  onValueChange={(value) => void changeView(() => setKind(value as typeof kind))}
                  disabled={busy}
                >
                  <SelectTrigger className="w-32" aria-label="후보 유형">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="ALL">유형 전체</SelectItem>
                    {Object.entries(KIND_LABEL).map(([value, label]) => (
                      <SelectItem key={value} value={value}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <DomainSelect
                  domains={candidateDomains}
                  value={domain}
                  onValueChange={(value) => void changeView(() => setDomain(value))}
                  isPending={domains.isPending || query.isPending}
                  disabled={busy || domains.isError}
                  className="w-48"
                />
                <Select
                  value={jobId?.toString() ?? "ALL"}
                  onValueChange={(value) =>
                    changeView(() => setJobId(value === "ALL" ? undefined : Number(value)))
                  }
                  disabled={busy || query.isPending}
                >
                  <SelectTrigger className="w-40" aria-label="Job ID 필터">
                    <SelectValue>
                      {jobId === undefined ? "작업 전체" : `작업 #${jobId}`}
                    </SelectValue>
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="ALL">작업 전체</SelectItem>
                    {query.data?.job_ids.map((id) => (
                      <SelectItem key={id} value={id} textValue={id}>
                        작업 #{id}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <form
                  className="flex min-w-64 flex-1 flex-wrap gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    search();
                  }}
                >
                  <div className="relative flex-1">
                    <Search className="text-muted-foreground pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2" />
                    <Input
                      className="pl-9"
                      aria-label="후보 검색"
                      placeholder="제안 내용 또는 대상 용어 검색"
                      value={input}
                      onChange={(e) => setInput(e.target.value)}
                    />
                  </div>
                  <Button type="submit" variant="outline">
                    검색
                  </Button>
                </form>
              </fieldset>
              {domains.isError && (
                <div
                  role="alert"
                  className="text-destructive flex items-center gap-2 px-4 pb-3 text-xs"
                >
                  도메인 필터를 불러오지 못했습니다.
                  <Button size="sm" variant="ghost" onClick={() => void domains.refetch()}>
                    다시 시도
                  </Button>
                </div>
              )}
            </section>

            <section aria-label="후보 목록" className="min-w-0 border-t px-6">
              <div className="flex min-h-16 flex-wrap items-center justify-between gap-3 py-4">
                <div>
                  <h2 className="text-sm font-semibold">
                    {STATUS_LABEL[status]} 목록{" "}
                    <span className="text-muted-foreground ml-1 font-normal">
                      {query.data?.total.toLocaleString() ?? "—"}건
                    </span>
                    {jobId !== undefined && (
                      <span className="text-muted-foreground ml-3 font-normal">Job #{jobId}</span>
                    )}
                  </h2>
                </div>
                {selectedRows.length > 0 && (
                  <div className="flex items-center gap-1.5">
                    <span className="text-muted-foreground mr-1 text-xs">
                      {selectedRows.length}건 선택
                    </span>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={locked}
                      onClick={() => void openBatch("REJECTED")}
                    >
                      선택 반려
                    </Button>
                    <Button size="sm" disabled={locked} onClick={() => void openBatch("ACTIVE")}>
                      선택 승인
                    </Button>
                  </div>
                )}
              </div>
              {query.isError ? (
                <div role="alert" className="space-y-3 p-6 text-sm">
                  <p>{query.error.message}</p>
                  <Button variant="outline" onClick={() => void query.refetch()}>
                    다시 시도
                  </Button>
                </div>
              ) : (
                <>
                  <DataTable
                    rows={rows}
                    rowKey={candidateKey}
                    columnCount={7}
                    className="[&_tbody_td]:py-2"
                    flush
                    isPending={query.isPending}
                    empty={
                      <div className="py-10">
                        <ClipboardCheck className="mx-auto mb-3 size-8 opacity-40" />
                        <p className="font-medium">
                          {q || domain || jobId !== undefined || kind !== "ALL"
                            ? "조건에 맞는 후보가 없습니다."
                            : `${STATUS_LABEL[status]} 후보가 없습니다.`}
                        </p>
                        <p className="mt-1 text-xs">다른 상태나 검색 조건을 확인해 보세요.</p>
                      </div>
                    }
                    rowProps={(item) => ({
                      selected: focused !== null && candidateKey(focused) === candidateKey(item),
                      className: "cursor-pointer",
                      onClick: () => void choose(item),
                    })}
                    head={
                      <>
                        <TableHead className="w-10">
                          {status === "CANDIDATE" && (
                            <Checkbox
                              aria-label="현재 페이지 후보 전체 선택"
                              disabled={locked || !pending.length}
                              checked={
                                pending.length > 0 && selectedRows.length === pending.length
                                  ? true
                                  : selectedRows.length
                                    ? "indeterminate"
                                    : false
                              }
                              onCheckedChange={(checked) =>
                                setSelected(new Set(checked ? pending.map(candidateKey) : []))
                              }
                            />
                          )}
                        </TableHead>
                        <TableHead>제안 내용</TableHead>
                        <TableHead className="whitespace-nowrap">유형</TableHead>
                        <TableHead>도메인</TableHead>
                        <TableHead className="whitespace-nowrap">근거</TableHead>
                        <TableHead className="whitespace-nowrap">제안일자</TableHead>
                      </>
                    }
                    renderRow={(item) => (
                      <>
                        <TableCell onClick={(e) => e.stopPropagation()}>
                          {item.status === "CANDIDATE" && (
                            <Checkbox
                              aria-label={`${item.discovered_text} 선택`}
                              disabled={locked}
                              checked={selected.has(candidateKey(item))}
                              onCheckedChange={(checked) =>
                                toggle(candidateKey(item), checked === true)
                              }
                            />
                          )}
                        </TableCell>
                        <TableCell className="max-w-md">
                          <button
                            className="block max-w-full truncate text-left text-sm font-medium underline-offset-4 hover:underline focus-visible:underline"
                            disabled={busy}
                            title={item.discovered_text}
                            onClick={(e) => {
                              e.stopPropagation();
                              void choose(item);
                            }}
                          >
                            {item.discovered_text}
                          </button>
                          <p
                            className="text-muted-foreground truncate text-xs"
                            title={item.job_ids.map((id) => `작업 #${id}`).join(", ")}
                          >
                            {item.job_ids.length
                              ? item.job_ids.map((id) => `작업 #${id}`).join(" · ")
                              : "Job 미연결"}
                          </p>
                        </TableCell>
                        <TableCell className="whitespace-nowrap">
                          <Badge variant="secondary">{KIND_LABEL[item.candidate_type]}</Badge>
                        </TableCell>
                        <TableCell className="max-w-48">
                          <p
                            className="truncate text-xs"
                            title={getDomainLabel(domains.data, item.domain_cd)}
                          >
                            {domains.data?.find((entry) => entry.code === item.domain_cd)?.name ??
                              item.domain_cd}
                          </p>
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-xs tabular-nums">
                          {item.evidence_count.toLocaleString()}건
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-xs tabular-nums">
                          {formatWhen(item.proposed_at, {
                            precision: "minute",
                            fallback: "미기록",
                          })}
                        </TableCell>
                      </>
                    )}
                  />
                  <div className="border-t py-4">
                    <Pagination
                      page={page}
                      pageSize={size}
                      total={query.data?.total ?? 0}
                      onPage={(value) => void changeView(() => setPage(value))}
                      onPageSize={(value) => void changeView(() => setSize(value))}
                      disabled={locked}
                      jumpable={false}
                    />
                  </div>
                </>
              )}
            </section>
          </Card>
        </TabsContent>
      </Tabs>

      {focused && (
        <CandidateDetailDialog
          key={candidateKey(focused)}
          item={focused}
          onClose={() => setFocused(null)}
          onReviewed={() => {
            setSelected((previous) => {
              const value = new Set(previous);
              value.delete(candidateKey(focused));
              return value;
            });
            setFocused(null);
          }}
        />
      )}

      <Dialog
        open={batch !== null}
        onOpenChange={(open) => {
          if (!open && !busy) setBatch(null);
        }}
      >
        <DialogContent
          showCloseButton={!busy}
          onEscapeKeyDown={(e) => {
            if (busy) e.preventDefault();
          }}
          onInteractOutside={(e) => {
            if (busy) e.preventDefault();
          }}
        >
          <DialogHeader>
            <DialogTitle>
              선택 후보 {batch?.items.length}건 {batch?.decision === "ACTIVE" ? "승인" : "반려"}
            </DialogTitle>
            <DialogDescription>
              선택한 검토필요 후보에 같은 의견을 남깁니다. 항목별로 처리하며, 실패한 항목만 다시
              시도할 수 있습니다.
            </DialogDescription>
          </DialogHeader>
          <ul className="bg-muted/40 max-h-40 space-y-2 overflow-y-auto rounded-lg border p-3 text-sm">
            {batch?.items.map((item) => (
              <li key={candidateKey(item)} className="flex gap-2">
                <Badge variant="outline">{KIND_LABEL[item.candidate_type]}</Badge>
                <span className="min-w-0 break-words">{item.discovered_text}</span>
              </li>
            ))}
          </ul>
          {batch?.decision === "ACTIVE" &&
            batch.items.some(
              (item) => item.target_term_id && item.target_term_status !== "ACTIVE",
            ) && (
              <p className="text-status-review text-xs">
                대상 용어가 활성 상태가 아닌 항목이 있습니다. 관련 용어도 승인해야 판정에
                사용됩니다.
              </p>
            )}
          <div className="space-y-2">
            <Label htmlFor="batch-review-comment">
              검토 의견 {batch?.decision === "REJECTED" ? "(필수)" : "(선택)"}
            </Label>
            <Textarea
              id="batch-review-comment"
              value={comment}
              disabled={busy}
              onChange={(e) => setComment(e.target.value)}
              placeholder="선택한 후보의 공통 검토 사유를 입력하세요."
            />
          </div>
          {failures.length > 0 && (
            <ul role="alert" className="text-destructive max-h-36 space-y-2 overflow-auto text-xs">
              {failures.map(({ item, message }) => (
                <li key={candidateKey(item)}>
                  {item.discovered_text}: {message}
                </li>
              ))}
            </ul>
          )}
          <DialogFooter>
            <Button variant="outline" disabled={busy} onClick={() => setBatch(null)}>
              닫기
            </Button>
            <Button
              disabled={busy || (batch?.decision === "REJECTED" && !comment.trim())}
              onClick={() => void submitBatch()}
            >
              {batch?.decision === "ACTIVE" ? (
                <Check className="size-4" />
              ) : (
                <X className="size-4" />
              )}
              {busy
                ? "처리 중…"
                : failures.length
                  ? "실패 항목 재시도"
                  : `${batch?.items.length}건 ${batch?.decision === "ACTIVE" ? "승인" : "반려"}`}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
