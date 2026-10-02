"use client";

import {
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FileText,
  RotateCcw,
  Search,
} from "lucide-react";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Pagination } from "@/components/ardp/pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleTrigger, CollapsibleContent } from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { TableCell, TableHead } from "@/components/ui/table";
import { cn } from "@/lib/utils";

// Review 시안용 데이터. 이 화면의 조작은 현재 브라우저 상태에만 반영된다.
const examples = [
  {
    id: "CAND-000184",
    kind: "RULE",
    pii: true,
    title: "휴대전화 번호 마스킹",
    description: "휴대전화 형식 탐지 후 가운데 4자리 부분 마스킹",
    domain: "통신",
    count: 3,
    file: "customer_master.csv",
    date: "2026. 09. 08",
    time: "10:37",
    status: "pending",
    target: "휴대전화 번호",
    operation: "부분 마스킹",
    sample: "010-****-5432",
  },
  {
    id: "CAND-000183",
    kind: "TERM",
    pii: false,
    title: "거래처 → 고객사",
    description: "신규 표준용어 후보 · 기존 표현을 고객사로 정규화",
    domain: "일반",
    count: 12,
    file: "consultation_guide.pdf",
    date: "2026. 09. 08",
    time: "09:14",
    status: "pending",
    target: "거래처",
    operation: "표준용어 등록",
    sample: "고객사",
  },
  {
    id: "CAND-000182",
    kind: "EXPRESSION",
    pii: false,
    title: "계약해지 → 계약 해지",
    description: "띄어쓰기 변형 표현 후보 · 표준용어 ‘계약 해지’에 연결",
    domain: "일반",
    count: 4,
    file: "contract_faq.docx",
    date: "2026. 09. 08",
    time: "08:51",
    status: "pending",
    target: "계약해지",
    operation: "변형 표현 연결",
    sample: "계약 해지",
  },
  {
    id: "CAND-000181",
    kind: "RULE",
    pii: false,
    title: "계약일 형식 검증",
    description: "계약일 날짜 형식 검증 규칙",
    domain: "일반",
    count: 5,
    file: "contract_sample.xlsx",
    date: "2026. 09. 07",
    time: "16:22",
    status: "approved",
    target: "계약일",
    operation: "날짜 형식 검증",
    sample: "2026-09-07",
  },
  {
    id: "CAND-000180",
    kind: "TERM",
    pii: false,
    title: "금액 → 계약금액",
    description: "금액 관련 표준용어",
    domain: "금융",
    count: 8,
    file: "pricing_guide.pdf",
    date: "2026. 09. 07",
    time: "14:11",
    status: "approved",
    target: "금액",
    operation: "표준용어 등록",
    sample: "계약금액",
  },
  {
    id: "CAND-000179",
    kind: "RULE",
    pii: false,
    title: "이메일 형식 검증",
    description: "이메일 주소 형식 검증 규칙",
    domain: "일반",
    count: 6,
    file: "user_policy.docx",
    date: "2026. 09. 07",
    time: "11:03",
    status: "ignored",
    target: "이메일",
    operation: "이메일 형식 검증",
    sample: "user@example.com",
  },
];

const statusLabels: Record<string, string> = {
  pending: "검토 대기",
  approved: "승인",
  ignored: "무시",
};

function KindBadge({ kind }: { kind: string }) {
  return (
    <Badge
      variant="secondary"
      className={cn(
        "inline-flex rounded-md px-2 py-1 text-[10px] font-semibold",
        kind === "RULE"
          ? "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-200"
          : kind === "TERM"
            ? "bg-teal-100 text-teal-800 dark:bg-teal-950 dark:text-teal-200"
            : "bg-violet-100 text-violet-800 dark:bg-violet-950 dark:text-violet-200",
      )}
    >
      {kind}
    </Badge>
  );
}

export function JobReview({ jobId }: { jobId: string }) {
  const [items, setItems] = useState(examples);
  const [selectedId, setSelectedId] = useState(examples[0].id);
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState("all");
  const [domain, setDomain] = useState("all");
  const [status, setStatus] = useState("all");
  const [sort, setSort] = useState("recent");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [message, setMessage] = useState("");
  const filtered = items
    .filter(
      (item) =>
        (kind === "all" || item.kind === kind) &&
        (domain === "all" || item.domain === domain) &&
        (status === "all" || item.status === status) &&
        `${item.title} ${item.description} ${item.file}`
          .toLowerCase()
          .includes(search.toLowerCase()),
    )
    .sort((a, b) => (sort === "count" ? b.count - a.count : b.id.localeCompare(a.id)));
  const currentPage = Math.min(page, Math.max(1, Math.ceil(filtered.length / pageSize)));
  const pageItems = filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize);
  const selected = pageItems.find((item) => item.id === selectedId) ?? pageItems[0];
  const index = selected ? filtered.findIndex((item) => item.id === selected.id) : -1;

  function selectCandidate(nextIndex: number) {
    setSelectedId(filtered[nextIndex].id);
    setPage(Math.floor(nextIndex / pageSize) + 1);
  }

  function decide(nextStatus: string) {
    if (!selected) return;
    setItems((current) =>
      current.map((item) => (item.id === selected.id ? { ...item, status: nextStatus } : item)),
    );
    setMessage(`${selected.title} 후보를 ${statusLabels[nextStatus]} 처리했습니다. (시안)`);
  }

  return (
    <section aria-label="Job 검토" className="space-y-4">
      <div className="text-muted-foreground flex flex-wrap items-center justify-between gap-3 text-xs">
        <p>
          Job {jobId}
          <span className="text-border mx-2">/</span>발견된 용어·표현·규칙을 검토합니다.
        </p>
        <span className="bg-muted rounded px-2 py-1">미리보기 · 예시 데이터</span>
      </div>

      <div className="bg-card overflow-hidden rounded-xl border">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b px-5 py-3">
          <div className="flex flex-wrap items-center gap-1" aria-label="검토 상태 필터">
            {[
              ["all", "전체"],
              ["pending", "검토 대기"],
              ["approved", "승인"],
              ["ignored", "무시"],
            ].map(([value, label]) => (
              <Button
                variant="ghost"
                key={value}
                type="button"
                onClick={() => {
                  setStatus(value);
                  setPage(1);
                }}
                aria-pressed={status === value}
                className={cn(
                  "focus-visible:ring-ring flex items-center gap-2 rounded-md px-3 py-2 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2",
                  status === value
                    ? "bg-primary/10 text-primary font-semibold"
                    : "text-muted-foreground hover:bg-muted",
                )}
              >
                {label}
                <span
                  className={cn(
                    "text-xs tabular-nums",
                    value === "pending" && "rounded bg-amber-100 px-1.5 py-0.5 text-amber-800",
                  )}
                >
                  {value === "all"
                    ? items.length
                    : items.filter((item) => item.status === value).length}
                </span>
              </Button>
            ))}
          </div>
          <span className="text-muted-foreground text-xs">
            자동 반영 <strong className="text-foreground ml-1 font-medium">98</strong>
            <span className="ml-2 hidden sm:inline">· 검토 대상 제외</span>
          </span>
        </div>

        <div className="grid min-w-0 xl:grid-cols-[minmax(0,1.55fr)_minmax(360px,1fr)]">
          <div className="min-w-0">
            <div className="space-y-4 p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-base font-semibold">
                  검토 후보{" "}
                  <span className="text-muted-foreground ml-1 font-normal">{filtered.length}</span>
                </h2>
                <div className="relative w-full sm:w-64">
                  <Search className="text-muted-foreground absolute left-3 top-2.5 size-4" />
                  <Input
                    aria-label="후보 검색"
                    placeholder="후보명, 설명, 파일명 검색"
                    value={search}
                    onChange={(event) => {
                      setSearch(event.target.value);
                      setPage(1);
                    }}
                    className="pl-9 text-xs"
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Select
                  value={kind}
                  onValueChange={(value) => {
                    setKind(value);
                    setPage(1);
                  }}
                >
                  <SelectTrigger aria-label="유형" className="min-w-28 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">유형 전체</SelectItem>
                    {["RULE", "TERM", "EXPRESSION"].map((value) => (
                      <SelectItem key={value} value={value}>
                        {value}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Select
                  value={domain}
                  onValueChange={(value) => {
                    setDomain(value);
                    setPage(1);
                  }}
                >
                  <SelectTrigger aria-label="도메인" className="min-w-28 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">도메인 전체</SelectItem>
                    {["통신", "일반", "금융"].map((value) => (
                      <SelectItem key={value} value={value}>
                        {value}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Select
                  value={sort}
                  onValueChange={(value) => {
                    setSort(value);
                    setPage(1);
                  }}
                >
                  <SelectTrigger aria-label="정렬" className="min-w-32 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="recent">최근 생성순</SelectItem>
                    <SelectItem value="count">발견 수 많은순</SelectItem>
                  </SelectContent>
                </Select>
                <Button
                  variant="ghost"
                  size="sm"
                  className="text-muted-foreground text-xs"
                  onClick={() => {
                    setSearch("");
                    setKind("all");
                    setDomain("all");
                    setStatus("all");
                    setSort("recent");
                    setPage(1);
                  }}
                >
                  <RotateCcw />
                  초기화
                </Button>
              </div>
            </div>
            <DataTable
              flush
              rows={pageItems}
              rowKey={(item) => item.id}
              columnCount={5}
              className="[&_table]:min-w-[620px] [&_table]:text-xs [&_td]:whitespace-normal"
              empty={
                <>
                  조건에 맞는 후보가 없습니다.
                  <p className="mt-2 text-xs">검색어나 필터를 변경해 주세요.</p>
                </>
              }
              rowProps={(item) => ({
                selected: selected?.id === item.id,
                onClick: () => setSelectedId(item.id),
                className: "cursor-pointer data-[state=selected]:bg-primary/5",
              })}
              head={
                <>
                  <TableHead className="py-3 pl-5 pr-3 font-medium">유형</TableHead>
                  <TableHead className="px-3 font-medium">후보명 / 요약 설명</TableHead>
                  <TableHead className="px-3 font-medium">도메인</TableHead>
                  <TableHead className="px-3 text-right font-medium">발견 수</TableHead>
                  <TableHead className="pl-3 pr-5 font-medium">주요 파일</TableHead>
                </>
              }
              renderRow={(item) => (
                <>
                  <TableCell
                    className={cn(
                      "border-l-2 py-5 pl-[18px] pr-3 align-top",
                      selected?.id === item.id ? "border-l-primary" : "border-l-transparent",
                    )}
                  >
                    <div className="flex flex-col items-start gap-1.5">
                      <KindBadge kind={item.kind} />
                      {item.pii && (
                        <Badge
                          variant="secondary"
                          className="bg-amber-100 text-[10px] text-amber-800"
                        >
                          PII
                        </Badge>
                      )}
                    </div>
                  </TableCell>
                  <TableCell className="min-w-[215px] px-3 py-4">
                    <Button
                      variant="link"
                      type="button"
                      aria-pressed={selected?.id === item.id}
                      onClick={() => setSelectedId(item.id)}
                      className="text-foreground h-auto justify-start whitespace-normal p-0 text-left text-xs font-semibold leading-5"
                    >
                      {item.title}
                    </Button>
                    <p className="text-muted-foreground mt-1 max-w-64 text-[11px] leading-relaxed">
                      {item.description}
                    </p>
                    <span className="text-muted-foreground mt-1.5 inline-block text-[10px]">
                      {statusLabels[item.status]}
                    </span>
                  </TableCell>
                  <TableCell className="text-muted-foreground whitespace-nowrap px-3">
                    {item.domain}
                  </TableCell>
                  <TableCell className="text-muted-foreground px-3 text-right tabular-nums">
                    {item.count}
                  </TableCell>
                  <TableCell className="text-muted-foreground max-w-40 pl-3 pr-5">
                    <span className="block truncate" title={item.file}>
                      {item.file}
                    </span>
                    <span className="mt-1 block text-[10px]">{item.date}</span>
                  </TableCell>
                </>
              )}
            />
            <Pagination
              className="px-5 py-4"
              page={currentPage}
              pageSize={pageSize}
              total={filtered.length}
              unit="건"
              onPage={setPage}
              onPageSize={setPageSize}
            />
          </div>

          <aside
            aria-label="후보 상세"
            className="bg-muted/15 min-w-0 border-t xl:border-l xl:border-t-0"
          >
            {selected ? (
              <div className="flex h-full flex-col">
                <div className="text-muted-foreground flex items-center justify-between border-b px-5 py-2 text-xs">
                  <span>
                    후보 {index + 1} / {filtered.length}
                  </span>
                  <div className="flex gap-1">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label="이전 후보"
                      disabled={index <= 0}
                      onClick={() => selectCandidate(index - 1)}
                    >
                      <ChevronLeft />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label="다음 후보"
                      disabled={index >= filtered.length - 1}
                      onClick={() => selectCandidate(index + 1)}
                    >
                      <ChevronRight />
                    </Button>
                  </div>
                </div>
                <div className="flex-1 space-y-6 p-5">
                  <div>
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div className="flex gap-2">
                        <KindBadge kind={selected.kind} />
                        {selected.pii && (
                          <Badge
                            variant="secondary"
                            className="bg-amber-100 text-[10px] text-amber-800"
                          >
                            PII
                          </Badge>
                        )}
                      </div>
                      <Badge
                        variant="secondary"
                        className={cn(
                          "rounded-full px-2.5 py-1 text-[11px] font-medium",
                          selected.status === "pending"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-muted text-muted-foreground",
                        )}
                      >
                        {statusLabels[selected.status]}
                      </Badge>
                    </div>
                    <h3 className="text-xl font-semibold tracking-tight">{selected.title}</h3>
                    <p className="text-muted-foreground mt-1 text-[10px]">{selected.id}</p>
                    <p className="text-muted-foreground mt-3 text-sm leading-relaxed">
                      {selected.description} 후보입니다.
                    </p>
                  </div>
                  <section>
                    <h4 className="mb-2 text-sm font-semibold">
                      {selected.kind === "RULE" ? "제안 규칙" : "제안 내용"}
                    </h4>
                    <dl className="divide-y border-y text-xs">
                      {[
                        ["대상", selected.target],
                        ["처리", selected.operation],
                        ["적용 예시", selected.sample],
                      ].map(([label, value]) => (
                        <div key={label} className="grid grid-cols-[80px_1fr] gap-3 py-3">
                          <dt className="text-muted-foreground">{label}</dt>
                          <dd className="font-medium">{value}</dd>
                        </div>
                      ))}
                    </dl>
                  </section>
                  <section>
                    <h4 className="mb-3 text-sm font-semibold">
                      발견 근거{" "}
                      <span className="text-muted-foreground ml-1 font-normal">
                        {selected.count}건
                      </span>
                    </h4>
                    <Collapsible key={selected.id} defaultOpen className="group">
                      <CollapsibleTrigger asChild>
                        <Button
                          variant="ghost"
                          className="text-primary h-auto w-full justify-start px-0 text-xs"
                        >
                          <ChevronDown className="size-3.5 transition-transform group-data-[state=closed]:-rotate-90" />
                          <span className="ml-1 inline-flex max-w-full items-center gap-2 align-middle">
                            <FileText className="size-3.5 shrink-0" />
                            <span className="break-all font-medium">{selected.file}</span>
                          </span>
                        </Button>
                      </CollapsibleTrigger>
                      <CollapsibleContent>
                        <div className="mt-3 overflow-x-auto rounded-md bg-slate-900 p-3 font-mono text-[11px] leading-7 text-slate-300">
                          {selected.pii ? (
                            <>
                              <div className="whitespace-nowrap">
                                <span className="mr-3 text-slate-500">86</span>이영희, 010-****-1234
                              </div>
                              <div className="-mx-1 whitespace-nowrap rounded bg-sky-900/60 px-1 text-sky-100">
                                <span className="mr-3 text-amber-300">88</span>김철수, 010-****-5432
                              </div>
                              <div className="whitespace-nowrap">
                                <span className="mr-3 text-slate-500">92</span>박민수, 010-****-2222
                              </div>
                            </>
                          ) : (
                            <>
                              <div className="text-slate-500">발견된 표현</div>
                              <div>{selected.target}</div>
                              <div className="mt-1 border-t border-slate-700 pt-1 text-sky-200">
                                → {selected.sample}
                              </div>
                            </>
                          )}
                        </div>
                      </CollapsibleContent>
                    </Collapsible>
                  </section>
                </div>
                <div className="bg-card sticky bottom-0 space-y-3 border-t p-5">
                  <p className="text-muted-foreground text-[11px]">
                    승인한 항목은 다음 분석부터 적용됩니다.
                  </p>
                  <div className="grid grid-cols-2 gap-3">
                    <Button
                      variant="outline"
                      disabled={selected.status !== "pending"}
                      onClick={() => decide("ignored")}
                    >
                      무시
                    </Button>
                    <Button
                      disabled={selected.status !== "pending"}
                      onClick={() => decide("approved")}
                    >
                      <Check />
                      승인
                    </Button>
                  </div>
                </div>
              </div>
            ) : (
              <div className="text-muted-foreground flex min-h-64 items-center justify-center p-8 text-sm">
                표시할 후보가 없습니다.
              </div>
            )}
          </aside>
        </div>
      </div>
      <p role="status" className="text-muted-foreground min-h-4 text-xs">
        {message || "검토 결과는 이 시안에서만 유지됩니다."}
      </p>
    </section>
  );
}
