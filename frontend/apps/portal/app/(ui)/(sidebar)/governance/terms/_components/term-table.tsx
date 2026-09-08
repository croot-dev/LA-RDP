"use client";

import { useQuery } from "@tanstack/react-query";
import { SearchIcon } from "lucide-react";
import { useState } from "react";

import { MultiSelect } from "@/components/ardp/multi-select";
import { Pagination } from "@/components/ardp/pagination";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { TermStatus } from "@/lib/api/terms";
import { termsQueryOptions } from "@/lib/queries/terms";
import { typography } from "@/lib/ui-presets";

import { TermDetailSheet } from "./term-detail-sheet";
import {
  DOMAIN_OPTIONS,
  STATUS_OPTIONS,
  getDomainLabel,
  getStatusLabel,
  originTone,
  statusTone,
} from "./term-ui";

const ALL_DOMAINS = "__all__";

export function TermTable() {
  const [keyword, setKeyword] = useState("");
  const [query, setQuery] = useState("");
  const [domain, setDomain] = useState(ALL_DOMAINS);
  const [statuses, setStatuses] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [openId, setOpenId] = useState<number | null>(null);

  // 백엔드가 status 를 하나만 받는다. 여러 개를 고르면 필터를 걸지 않고 받아서
  // 화면에서 좁힌다. 계약이 배열을 받게 되면 이 분기는 사라진다.
  const singleStatus = statuses.length === 1 ? statuses[0] : "";

  const { data, isPending } = useQuery(
    termsQueryOptions({
      q: query,
      domain_cd: domain === ALL_DOMAINS ? "" : domain,
      status: singleStatus,
      page,
      size,
    }),
  );

  const rows = (data?.items ?? []).filter(
    (term) => statuses.length <= 1 || statuses.includes(term.status),
  );

  const search = () => {
    setQuery(keyword);
    setPage(1);
  };

  return (
    <>
      <Card>
        <CardHeader className="gap-4">
          <div className="flex flex-wrap items-center gap-2">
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

            <Select
              value={domain}
              onValueChange={(next) => {
                setDomain(next);
                setPage(1);
              }}
            >
              <SelectTrigger className="w-44">
                <SelectValue placeholder="Domain 전체" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL_DOMAINS}>Domain 전체</SelectItem>
                {DOMAIN_OPTIONS.map((item) => (
                  <SelectItem key={item.code} value={item.code}>
                    {getDomainLabel(item.code)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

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
          </div>

          <CardTitle>표준용어 목록</CardTitle>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="overflow-hidden rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow className="bg-muted/70 hover:bg-muted/70">
                  <TableHead>용어명</TableHead>
                  <TableHead>Domain</TableHead>
                  <TableHead>설명</TableHead>
                  <TableHead className="text-right">표현 수</TableHead>
                  <TableHead>상태</TableHead>
                  <TableHead>출처</TableHead>
                  <TableHead>수정일</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {isPending ? (
                  <TableRow>
                    <TableCell colSpan={7} className="py-8">
                      <Skeleton className="h-6 w-full" />
                    </TableCell>
                  </TableRow>
                ) : rows.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={7} className="text-muted-foreground py-10 text-center">
                      조회된 표준용어가 없습니다.
                    </TableCell>
                  </TableRow>
                ) : (
                  rows.map((term) => (
                    <TableRow
                      key={term.term_id}
                      onClick={() => setOpenId(term.term_id)}
                      className="cursor-pointer"
                    >
                      <TableCell>
                        <span className="font-medium">{term.term_nm}</span>
                        {term.matched_expressions.length > 0 && (
                          <span className={`block ${typography.meta}`}>
                            매칭 표현 · {term.matched_expressions.join(", ")}
                          </span>
                        )}
                      </TableCell>
                      <TableCell>{getDomainLabel(term.domain_cd)}</TableCell>
                      <TableCell className="max-w-72 truncate">{term.description}</TableCell>
                      <TableCell className="text-right">{term.expression_count}</TableCell>
                      <TableCell>
                        <StatusBadge tone={statusTone(term.status)}>
                          {getStatusLabel(term.status)}
                        </StatusBadge>
                      </TableCell>
                      <TableCell>
                        <StatusBadge tone={originTone(term.origin)} dot={false}>
                          {term.origin}
                        </StatusBadge>
                      </TableCell>
                      <TableCell>{term.updated_at.slice(0, 10)}</TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>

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
