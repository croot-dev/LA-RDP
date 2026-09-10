"use client";

/* eslint-disable @typescript-eslint/no-explicit-any */

import { useQuery } from "@tanstack/react-query";
import { FileArchive, Search } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { Pagination } from "@/components/ardp/pagination";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { listJobOutputs } from "@/lib/api/job-outputs";

const OUTPUT_PAGE_SIZE = 5;

export function JobStepOutputs({ jobId, stepId }: { jobId: string; stepId: string }) {
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const deferredKeyword = useDeferredValue(keyword);
  const outputsQuery = useQuery({
    queryKey: ["job-outputs", jobId, stepId, deferredKeyword, page, OUTPUT_PAGE_SIZE],
    queryFn: () =>
      listJobOutputs(jobId, {
        step: stepId,
        q: deferredKeyword,
        page,
        size: OUTPUT_PAGE_SIZE,
      }),
  });
  const outputs = outputsQuery.data?.items ?? [];
  const total = outputsQuery.data?.total ?? 0;

  return (
    <Card>
      <CardHeader>
        <CardTitle>STEP 산출물</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="relative">
          <Search className="text-muted-foreground pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2" />
          <Input
            value={keyword}
            onChange={(event) => {
              setKeyword(event.target.value);
              setPage(1);
            }}
            placeholder="산출물 이름 검색"
            aria-label="STEP 산출물 검색"
            className="pl-9"
          />
        </div>

        <div className="max-h-80 space-y-2 overflow-y-auto pr-1">
          {outputs.map((output: any) => (
            <div key={output.outputId} className="flex w-full items-center gap-3 rounded-lg border p-3">
              <span className="bg-muted flex size-9 shrink-0 items-center justify-center rounded-md">
                <FileArchive className="size-4" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium">{output.name}</span>
                <span className="text-muted-foreground text-xs">{output.size}</span>
              </span>
              <span className="text-status-success text-xs font-semibold">{output.status}</span>
            </div>
          ))}
          {!outputs.length ? (
            <p className="text-muted-foreground py-10 text-center text-sm">
              {outputsQuery.isPending ? "산출물을 불러오는 중입니다." : "검색 결과가 없습니다."}
            </p>
          ) : null}
        </div>

        <Pagination
          page={page}
          pageSize={OUTPUT_PAGE_SIZE}
          total={total}
          onPage={setPage}
          unit="개"
        />
      </CardContent>
    </Card>
  );
}
