"use client";

import { useQuery } from "@tanstack/react-query";
import { SearchIcon } from "lucide-react";
import { useDeferredValue, useMemo, useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { DomainSelect } from "@/components/ardp/domain-select";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Pagination } from "@/components/ardp/pagination";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Collapsible, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { TableCell, TableHead } from "@/components/ui/table";
import { typography } from "@/lib/ui-presets";
import { cn } from "@/lib/utils";

import { domainsQueryOptions } from "../../_lib/domains";
import { axisLabel, axisOf, axisOptions, filterDomains } from "./domain-filter";

/** Radix Select 는 빈 문자열 값을 허용하지 않아 전체 · 접두사 없음에 별도 값 사용. */
const ALL_AXES = "__all__";
const NO_AXIS = "__none__";
/** 이 길이 이하의 한 줄 설명은 줄이지 않음. 대략 설명 칸 한 줄 분량. */
const SHORT_DESCRIPTION = 60;

/** 도메인 코드표 목록. 축 · 검색어 필터와 페이지 나눔은 화면에서 처리. */
export function DomainTable() {
  const [axis, setAxis] = useState(ALL_AXES);
  const [domainCode, setDomainCode] = useState<string | null>(null);
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(20);
  const query = useQuery(domainsQueryOptions);
  // 3천 행 필터가 입력마다 막지 않도록 지연 값으로 계산
  const deferredKeyword = useDeferredValue(keyword);

  const domains = useMemo(() => query.data ?? [], [query.data]);
  const axes = useMemo(() => axisOptions(domains), [domains]);
  const domainOptions = useMemo(
    () =>
      filterDomains(domains, {
        axis: axis === ALL_AXES ? null : axis === NO_AXIS ? "" : axis,
        keyword: "",
      }),
    [domains, axis],
  );
  const filtered = useMemo(
    () =>
      filterDomains(domains, {
        axis: axis === ALL_AXES ? null : axis === NO_AXIS ? "" : axis,
        keyword: deferredKeyword,
        domainCode,
      }),
    [domains, axis, deferredKeyword, domainCode],
  );
  const rows = filtered.slice((page - 1) * size, page * size);

  if (query.isError) {
    return <ErrorRetry message={query.error.message} onRetry={() => void query.refetch()} />;
  }

  return (
    <>
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <DomainSelect
              domains={domainOptions}
              value={domainCode}
              onValueChange={(next) => {
                setDomainCode(next);
                setPage(1);
              }}
              isPending={query.isPending}
            />
            <div className="relative w-full max-w-72">
              <SearchIcon className="text-muted-foreground pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2" />
              <Input
                value={keyword}
                onChange={(event) => {
                  setKeyword(event.target.value);
                  setPage(1);
                }}
                placeholder="코드 또는 이름 검색"
                aria-label="코드 또는 이름 검색"
                className="pl-8"
              />
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          <DataTable
            rows={rows}
            rowKey={(domain) => domain.code}
            columnCount={4}
            isPending={query.isPending}
            empty="조회된 도메인이 없습니다."
            head={
              <>
                <TableHead className="w-24">구분</TableHead>
                <TableHead className="w-40">코드</TableHead>
                <TableHead>이름</TableHead>
                <TableHead>설명</TableHead>
              </>
            }
            renderRow={(domain) => (
              <>
                <TableCell>
                  <StatusBadge tone="waiting" dot={false}>
                    {axisLabel(axisOf(domain.code))}
                  </StatusBadge>
                </TableCell>
                <TableCell className={typography.mono}>{domain.code}</TableCell>
                <TableCell className="font-medium">{domain.name}</TableCell>
                <TableCell className="max-w-xl whitespace-normal">
                  <DomainDescription text={domain.description} />
                </TableCell>
              </>
            )}
          />

          <Pagination
            page={page}
            pageSize={size}
            total={filtered.length}
            onPage={setPage}
            onPageSize={(next) => {
              setSize(next);
              setPage(1);
            }}
          />
        </CardContent>
      </Card>
    </>
  );
}

/**
 * 한 줄로 줄였다가 펼치는 설명.
 *
 * @remarks
 * 분류표 설명은 수십 줄짜리도 있어 펼친 높이를 제한하고 그 안에서 스크롤.
 * 짧은 한 줄 설명은 펼칠 것이 없어 버튼 미표시.
 */
function DomainDescription({ text }: { text: string }) {
  const [expanded, setExpanded] = useState(false);
  if (!text) return <span className="text-muted-foreground">-</span>;
  const long = text.includes("\n") || text.length > SHORT_DESCRIPTION;
  return (
    <Collapsible open={expanded} onOpenChange={setExpanded} className="space-y-1">
      <p
        className={cn(
          "text-muted-foreground whitespace-pre-wrap break-words",
          expanded ? "max-h-64 overflow-y-auto" : "line-clamp-1",
        )}
      >
        {text}
      </p>
      {long && (
        <CollapsibleTrigger asChild>
          <Button type="button" variant="link" size="xs" className="h-auto p-0">
            {expanded ? "접기" : "더보기"}
          </Button>
        </CollapsibleTrigger>
      )}
    </Collapsible>
  );
}
