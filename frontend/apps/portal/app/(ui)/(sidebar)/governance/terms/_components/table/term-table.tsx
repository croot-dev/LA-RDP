"use client";

import { useQuery } from "@tanstack/react-query";
import { SearchIcon } from "lucide-react";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { DomainSelect } from "@/components/ardp/domain-select";
import { MultiSelect } from "@/components/ardp/multi-select";
import { Pagination } from "@/components/ardp/pagination";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead } from "@/components/ui/table";
import type { TermStatus } from "@/lib/api/terms";
import { availableDomains, getDomainLabel } from "@/lib/domains";
import { domainsQueryOptions } from "@/lib/queries/domains";
import { termsQueryOptions } from "@/lib/queries/terms";
import { typography } from "@/lib/ui-presets";

import { TermDetailSheet } from "../detail/term-detail-sheet";
import {
  STATUS_OPTIONS,
  getStatusLabel,
  originTone,
  statusTone,
  type EditableTermStatus,
} from "../term-ui";

const ALL_STATUSES = STATUS_OPTIONS.map((option) => option.code);

export function TermTable() {
  const [keyword, setKeyword] = useState("");
  const [query, setQuery] = useState("");
  const [domain, setDomain] = useState<string | null>(null);
  const [statuses, setStatuses] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [openId, setOpenId] = useState<number | null>(null);

  const domains = useQuery(domainsQueryOptions);

  const { data, isPending } = useQuery(
    termsQueryOptions({
      q: query,
      domain_cd: domain ?? "",
      // 미선택도 전체 상태를 명시. 생략하면 후보까지 조회되기 때문.
      status: statuses.length ? (statuses as EditableTermStatus[]) : ALL_STATUSES,
      page,
      size,
    }),
  );

  const rows = data?.items ?? [];

  const search = () => {
    setQuery(keyword);
    setPage(1);
  };

  return (
    <>
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <DomainSelect
              domains={availableDomains(domains.data, data?.domain_cds)}
              value={domain}
              isPending={domains.isPending || isPending}
              disabled={domains.isError}
              onValueChange={(next) => {
                setDomain(next);
                setPage(1);
              }}
            />

            <div className="w-56">
              <MultiSelect
                options={STATUS_OPTIONS}
                value={statuses}
                onValueChange={(next) => {
                  setStatuses(next);
                  setPage(1);
                }}
                getOptionValue={(item) => item.code}
                getOptionLabel={(item) => item.name}
                placeholder="상태 전체"
                showSearch={false}
                applyOnConfirm
                maxVisibleTags={2}
              />
            </div>
            <div className="relative w-full max-w-72">
              <SearchIcon className="text-muted-foreground pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2" />
              <Input
                value={keyword}
                onChange={(event) => setKeyword(event.target.value)}
                onKeyDown={(event) => event.key === "Enter" && search()}
                onBlur={search}
                placeholder="용어명 또는 표현 검색"
                className="pl-8"
              />
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          <DataTable
            rows={rows}
            rowKey={(term) => term.term_id}
            columnCount={7}
            isPending={isPending}
            empty="조회된 표준용어가 없습니다."
            rowProps={(term) => ({
              className: "cursor-pointer",
              onClick: () => setOpenId(term.term_id),
            })}
            head={
              <>
                <TableHead>용어명</TableHead>
                <TableHead>설명</TableHead>
                <TableHead>Domain</TableHead>
                <TableHead>상태</TableHead>
                <TableHead className="text-right">표현 수</TableHead>
                <TableHead>출처</TableHead>
                <TableHead>수정일</TableHead>
              </>
            }
            renderRow={(term) => (
              <>
                <TableCell>
                  <span className="font-medium">{term.term_nm}</span>
                  {term.matched_expressions.length > 0 && (
                    <span className={`block ${typography.meta}`}>
                      매칭 표현 · {term.matched_expressions.join(", ")}
                    </span>
                  )}
                </TableCell>
                <TableCell className="max-w-72 truncate">{term.description}</TableCell>
                <TableCell>{getDomainLabel(domains.data, term.domain_cd)}</TableCell>
                <TableCell>
                  <StatusBadge tone={statusTone(term.status)}>
                    {getStatusLabel(term.status)}
                  </StatusBadge>
                </TableCell>
                <TableCell className="text-right">{term.expression_count}</TableCell>
                <TableCell>
                  <StatusBadge tone={originTone(term.origin)} dot={false}>
                    {term.origin}
                  </StatusBadge>
                </TableCell>
                <TableCell>{term.updated_at.slice(0, 10)}</TableCell>
              </>
            )}
          />

          <Pagination
            page={page}
            pageSize={size}
            total={data?.total ?? 0}
            onPage={setPage}
            onPageSize={(next) => {
              setSize(next);
              setPage(1);
            }}
          />
        </CardContent>
      </Card>

      <TermDetailSheet termId={openId} onClose={() => setOpenId(null)} />
    </>
  );
}
