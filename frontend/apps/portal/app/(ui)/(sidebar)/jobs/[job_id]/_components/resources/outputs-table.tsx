"use client";

import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useEffect, useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Pagination } from "@/components/ardp/pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { TableCell, TableHead } from "@/components/ui/table";
import { DEFAULT_PAGE_SIZE } from "@/lib/pagination";
import { stageOutputsQueryOptions } from "@/lib/queries/jobs";

import {
  RUN_STATUSES,
  SETTLED_STATUS,
  stageIdOf,
  statusColor,
  statusLabel,
} from "../overview/pipeline-data";

const SEARCH_DEBOUNCE_MS = 500;

//: 「전체」를 나타내는 값. Select 는 빈 문자열을 항목 값으로 받지 못해 따로 둔다.
const ALL_STATUSES = "all";

export function JobStepOutputs({ jobId, stepId }: { jobId: string; stepId: string }) {
  const [keyword, setKeyword] = useState("");
  const [settledKeyword, setSettledKeyword] = useState("");
  const [status, setStatus] = useState<string>(ALL_STATUSES);
  const [page, setPage] = useState(1);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSettledKeyword(keyword);
      setPage(1);
    }, SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [keyword]);

  const outputsQuery = useQuery(
    stageOutputsQueryOptions(Number(jobId), stageIdOf(stepId), {
      q: settledKeyword,
      status: status === ALL_STATUSES ? "" : status,
      page,
      size: DEFAULT_PAGE_SIZE,
    }),
  );
  const outputs = outputsQuery.data?.items ?? [];
  const total = outputsQuery.data?.total ?? 0;
  //: 걸러서 0건인지 원래 없는지를 가른다. 상태만 좁혀도 「없다」가 아니라 「안 맞는다」다.
  const isFiltering = keyword.trim() !== "" || status !== ALL_STATUSES;

  return (
    <Card className="h-[32rem] gap-0 overflow-hidden">
      <CardHeader className="border-b">
        <CardTitle>STEP 산출물</CardTitle>
        <CardDescription>선택한 STEP에서 처리한 항목과 현재 상태입니다.</CardDescription>
      </CardHeader>

      <CardContent className="flex min-h-0 flex-1 flex-col gap-3 pt-4">
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <div className="relative min-w-0 flex-1 sm:max-w-sm">
            <Search className="text-muted-foreground pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2" />
            <Input
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="산출물 이름 검색"
              aria-label="STEP 산출물 검색"
              className="pl-9"
            />
          </div>

          <Select
            value={status}
            onValueChange={(next) => {
              setStatus(next);
              setPage(1);
            }}
          >
            <SelectTrigger className="w-32" aria-label="상태 필터">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL_STATUSES}>상태 전체</SelectItem>
              {RUN_STATUSES.map((code) => (
                <SelectItem key={code} value={code}>
                  {statusLabel(code)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {outputsQuery.isError ? (
          <div className="flex min-h-40 flex-col items-center justify-center gap-3 rounded-lg border border-dashed px-4 text-center">
            <p className="text-status-error text-sm">산출물을 불러오지 못했습니다.</p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void outputsQuery.refetch()}
            >
              다시 시도
            </Button>
          </div>
        ) : (
          <DataTable
            rows={outputs}
            rowKey={(output) => output.run_id}
            columnCount={3}
            isPending={outputsQuery.isPending}
            empty={isFiltering ? "조건에 맞는 산출물이 없습니다." : "산출물이 없습니다."}
            className="min-h-0 flex-1 overflow-y-auto [&_[data-slot=table-header]]:sticky [&_[data-slot=table-header]]:top-0 [&_[data-slot=table-header]]:z-10 [&_td]:py-2"
            head={
              <>
                <TableHead>산출물</TableHead>
                <TableHead className="w-px">상태</TableHead>
                <TableHead className="w-px text-right">크기</TableHead>
              </>
            }
            renderRow={(output) => {
              const settled = SETTLED_STATUS.has(output.status);

              return (
                <>
                  <TableCell className="min-w-56 max-w-0 py-2">
                    <p className="truncate font-medium" title={output.name}>
                      {output.name}
                    </p>
                    <p
                      className="text-muted-foreground mt-0.5 truncate font-mono text-xs"
                      title={output.input_uri}
                    >
                      {output.input_uri}
                    </p>
                  </TableCell>
                  <TableCell className="w-px py-2">
                    <Badge variant="outline" className="gap-1.5 font-normal">
                      <span
                        aria-hidden="true"
                        className="size-2 rounded-full border-2"
                        style={
                          settled
                            ? { background: statusColor(output.status), borderColor: "transparent" }
                            : { borderColor: statusColor(output.status) }
                        }
                      />
                      {statusLabel(output.status)}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-muted-foreground w-px py-2 text-right text-xs tabular-nums">
                    {output.size_text ?? "-"}
                  </TableCell>
                </>
              );
            }}
          />
        )}

        {!outputsQuery.isPending && !outputsQuery.isError ? (
          <Pagination
            page={page}
            pageSize={DEFAULT_PAGE_SIZE}
            total={total}
            jumpable={false}
            onPage={setPage}
            className="shrink-0"
          />
        ) : null}
      </CardContent>
    </Card>
  );
}
