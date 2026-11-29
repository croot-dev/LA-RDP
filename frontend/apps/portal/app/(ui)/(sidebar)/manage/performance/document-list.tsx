"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Pagination } from "@/components/ardp/pagination";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { TableCell, TableHead } from "@/components/ui/table";
import type { TimingDocument } from "@/lib/api/performance";
import { formatWhen } from "@/lib/format";
import { timingDocumentsQueryOptions } from "@/lib/queries/performance";

import { optionText } from "./job-labels";
import { duration } from "./timing-stats";

/** 한 번에 비교하는 문서 수. 넘으면 표 · 타임라인 열이 읽히지 않음. */
export const MAX_COMPARE = 6;

/** 비교 대상 하나의 URL 표기 `작업:문서`. */
export const compareKey = (doc: Pick<TimingDocument, "job_id" | "doc_id">) =>
  `${doc.job_id}:${doc.doc_id}`;

/** {@link DocumentList} 의 props. */
export interface DocumentListProps {
  from: string;
  to: string;
  enabled: boolean;
  /** 고른 작업 상태. 비어 있으면 전체. */
  statuses: readonly string[];
  /** 문서 이름 · 작업 번호 · 작업 이름 부분 일치. */
  search: string;
}

/**
 * 기간 안 작업들이 처리한 문서 목록. 같은 문서를 설정을 바꿔 돌린 작업들을 골라 비교로 이동.
 *
 * @remarks
 * 같은 문서인지는 사용자가 판단. 이름순이라 같은 이름의 문서가 붙어 나옴. 고른 문서는 URL `docs`.
 */
export function DocumentList({ from, to, enabled, statuses, search }: DocumentListProps) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(20);
  const query = useQuery({ ...timingDocumentsQueryOptions(from, to), enabled });
  const selected = (params.get("docs") ?? "").split(",").filter(Boolean);
  const keyword = search.toLocaleLowerCase();
  const documents = (query.data?.documents ?? []).filter(
    (doc) =>
      (!statuses.length || statuses.includes(doc.status)) &&
      `${doc.doc_name ?? ""} #${doc.job_id} ${doc.title}`.toLocaleLowerCase().includes(keyword),
  );
  const currentPage = Math.min(page, Math.max(1, Math.ceil(documents.length / size)));
  const select = (keys: string[]) => {
    const next = new URLSearchParams(params);
    if (keys.length) next.set("docs", keys.join(","));
    else next.delete("docs");
    router.replace(`${pathname}?${next}`, { scroll: false });
  };
  const compareHref = (() => {
    const next = new URLSearchParams(params);
    next.set("docs", selected.join(","));
    return `/manage/performance/compare?${next}`;
  })();
  const analysisHref = (doc: TimingDocument) => {
    const next = new URLSearchParams(params);
    next.delete("docs");
    next.set("job", String(doc.job_id));
    next.set("doc", doc.doc_id);
    return `/manage/performance/chart?${next}`;
  };

  return (
    <>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span>
          문서 {documents.length.toLocaleString()}개 · {selected.length}개 선택 (최대 {MAX_COMPARE}
          개)
        </span>
        {selected.length > 0 && (
          <Button variant="ghost" size="sm" onClick={() => select([])}>
            선택 해제
          </Button>
        )}
        <Button asChild={selected.length >= 2} className="ml-auto" disabled={selected.length < 2}>
          {selected.length >= 2 ? (
            <Link href={compareHref}>선택 문서 비교</Link>
          ) : (
            <span>2개 이상 고르면 비교</span>
          )}
        </Button>
      </div>
      {query.error && (
        <p role="alert" className="text-destructive text-sm">
          {query.error.message}
        </p>
      )}
      {query.data?.truncated && (
        <p role="status" className="text-muted-foreground text-sm">
          일부만 표시. 기간을 줄여 주세요.
        </p>
      )}
      <DataTable
        rows={documents.slice((currentPage - 1) * size, currentPage * size)}
        rowKey={compareKey}
        columnCount={7}
        isPending={enabled && query.isPending}
        empty="조건에 맞는 문서가 없습니다."
        head={
          <>
            <TableHead className="w-10" />
            <TableHead>문서</TableHead>
            <TableHead>작업</TableHead>
            <TableHead>작업 옵션</TableHead>
            <TableHead>시작 시각</TableHead>
            <TableHead>경과</TableHead>
            <TableHead>실패 시도</TableHead>
          </>
        }
        renderRow={(doc) => {
          const key = compareKey(doc);
          const on = selected.includes(key);
          const started = doc.started_at ? Date.parse(doc.started_at) : Number.NaN;
          const ended = doc.ended_at ? Date.parse(doc.ended_at) : Number.NaN;
          return (
            <>
              <TableCell>
                <Checkbox
                  aria-label={`${doc.doc_name ?? doc.doc_id} (#${doc.job_id}) 비교에 추가`}
                  checked={on}
                  disabled={!on && selected.length >= MAX_COMPARE}
                  onCheckedChange={(checked) =>
                    select(checked ? [...selected, key] : selected.filter((item) => item !== key))
                  }
                />
              </TableCell>
              <TableCell className="max-w-80">
                <Link
                  href={analysisHref(doc)}
                  className="block truncate font-medium hover:underline"
                  title={doc.doc_name ?? doc.doc_id}
                >
                  {doc.doc_name ?? doc.doc_id.slice(0, 8)}
                </Link>
              </TableCell>
              <TableCell className="max-w-64 truncate text-sm" title={doc.title}>
                #{doc.job_id} {doc.title}
              </TableCell>
              <TableCell className="max-w-56 truncate text-sm">
                {optionText(doc.parameters)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                {formatWhen(doc.started_at)}
              </TableCell>
              <TableCell className="whitespace-nowrap tabular-nums">
                {Number.isFinite(started) && Number.isFinite(ended)
                  ? duration(ended - started)
                  : "기록없음"}
              </TableCell>
              <TableCell
                className={doc.failed_attempts ? "text-destructive tabular-nums" : "tabular-nums"}
              >
                {doc.failed_attempts || "—"}
              </TableCell>
            </>
          );
        }}
      />
      <Pagination
        page={currentPage}
        pageSize={size}
        total={documents.length}
        onPage={setPage}
        onPageSize={(next) => {
          setSize(next);
          setPage(1);
        }}
      />
    </>
  );
}
