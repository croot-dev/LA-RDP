"use client";

import { useQuery } from "@tanstack/react-query";
import { SearchIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { DataTable } from "@/components/ardp/data-table";
import { DomainSelect } from "@/components/ardp/domain-select";
import { MultiSelect } from "@/components/ardp/multi-select";
import { Pagination } from "@/components/ardp/pagination";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { TableCell, TableHead } from "@/components/ui/table";
import type { RuleStatus } from "@/lib/api/rules";
import day from "@/lib/dayjs";
import { availableDomains, getDomainLabel } from "@/lib/domains";
import { domainsQueryOptions } from "@/lib/queries/domains";
import { ruleCodeOptions, rulesQueryOptions } from "@/lib/queries/rules";
import { RuleDetail } from "./rule-detail";
import { Retry, RuleBadge, STATUS_OPTIONS } from "./rule-ui";

export function RuleList() {
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  const [domain, setDomain] = useState<string | null>(null);
  const [policy, setPolicy] = useState("");
  const [type, setType] = useState("");
  const [status, setStatus] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [id, setId] = useState<number | null>(null);
  const query = useQuery(
    rulesQueryOptions({
      q,
      domain_cd: domain ?? "",
      rule_policy: policy,
      rule_type: type,
      // 미선택도 전체 상태를 명시. 생략하면 후보까지 조회되기 때문.
      status: status.length
        ? (status as RuleStatus[])
        : STATUS_OPTIONS.map((option) => option.code),
      page,
      size,
    }),
  );
  const domains = useQuery(domainsQueryOptions);
  const policies = useQuery(ruleCodeOptions("rule-policies"));
  const types = useQuery(ruleCodeOptions("rule-types"));
  const domainLabel = (code: string) => getDomainLabel(domains.data, code);
  useEffect(() => {
    if (query.data && page > query.data.total_pages) setPage(Math.max(1, query.data.total_pages));
  }, [query.data, page]);
  const search = () => {
    setQ(input.trim());
    setPage(1);
  };
  return (
    <>
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <div>
              <DomainSelect
                domains={availableDomains(domains.data, query.data?.domain_cds)}
                value={domain}
                onValueChange={(next) => {
                  setDomain(next);
                  setPage(1);
                }}
                isPending={domains.isPending || query.isPending}
                disabled={domains.isError}
              />
              {domains.isError && (
                <Retry error={domains.error} retry={() => void domains.refetch()} />
              )}
            </div>
            {[
              { label: "정책 분류", value: policy, set: setPolicy, query: policies },
              { label: "유형", value: type, set: setType, query: types },
            ].map((filter) => (
              <div key={filter.label}>
                <Select
                  value={filter.value || "__all"}
                  onValueChange={(value) => {
                    filter.set(value === "__all" ? "" : value);
                    setPage(1);
                  }}
                  disabled={filter.query.isPending || filter.query.isError}
                >
                  <SelectTrigger className="w-44" aria-label={filter.label}>
                    <SelectValue placeholder={filter.label} />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__all">{filter.label} 전체</SelectItem>
                    {filter.query.data?.map((item) => (
                      <SelectItem key={item.code} value={item.code}>
                        {item.code}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                {filter.query.isError && (
                  <Retry error={filter.query.error} retry={() => void filter.query.refetch()} />
                )}
              </div>
            ))}
            <div className="w-56">
              <MultiSelect
                options={STATUS_OPTIONS}
                value={status}
                onValueChange={(values) => {
                  setStatus(values);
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
                aria-label="규칙 검색"
                placeholder="규칙명, 설명, 대상 용어 검색"
                className="pl-8"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(event) => event.key === "Enter" && search()}
                onBlur={search}
              />
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {query.isError ? (
            <Retry error={query.error} retry={() => void query.refetch()} />
          ) : (
            <>
              <DataTable
                rows={query.data?.items ?? []}
                rowKey={(row) => row.rule_id}
                columnCount={6}
                isPending={query.isPending}
                empty="조회된 규칙이 없습니다."
                head={
                  <>
                    {["규칙명", "도메인", "정책 분류", "유형", "상태", "수정일"].map((label) => (
                      <TableHead key={label}>{label}</TableHead>
                    ))}
                  </>
                }
                renderRow={(row) => (
                  <>
                    <TableCell className="max-w-72">
                      <button
                        className="max-w-full truncate text-left font-medium underline-offset-4 hover:underline focus-visible:underline"
                        onClick={() => setId(row.rule_id)}
                        title={row.rule_nm}
                      >
                        {row.rule_nm}
                      </button>
                      <p className="text-muted-foreground truncate text-xs" title={row.term_nm}>
                        {row.term_nm}
                      </p>
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      {domainLabel(row.domain_cd)}
                    </TableCell>
                    <TableCell>{row.rule_policy}</TableCell>
                    <TableCell>{row.rule_type}</TableCell>
                    <TableCell>
                      <RuleBadge status={row.status} />
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      {day(row.updated_at).format("YYYY-MM-DD")}
                    </TableCell>
                  </>
                )}
              />
              <Pagination
                page={page}
                pageSize={size}
                total={query.data?.total ?? 0}
                onPage={setPage}
                onPageSize={(value) => {
                  setSize(value);
                  setPage(1);
                }}
                disabled={query.isFetching}
              />
            </>
          )}
        </CardContent>
      </Card>
      {id !== null && <RuleDetail key={id} id={id} onClose={() => setId(null)} />}
    </>
  );
}
