"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Pagination } from "@/components/ardp/pagination";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { TableCell, TableHead } from "@/components/ui/table";
import { detailOf, requestKnowledge } from "@/lib/api/client";
import { formatWhen } from "@/lib/format";

import { readKnowledgeJson } from "./knowledge-api";
import type { BuildJob } from "./knowledge-model";

export function KnowledgeJobList() {
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(20);
  const [detail, setDetail] = useState<BuildJob | null>(null);
  const query = useQuery({
    queryKey: ["knowledge-build-jobs"],
    queryFn: ({ signal }) =>
      readKnowledgeJson<{ items: BuildJob[]; total: number }>(
        requestKnowledge("governance", "v1/knowledge_lance/jobs", { signal }),
      ),
    refetchInterval: 15000,
  });
  const rows = query.data?.items ?? [];
  return (
    <section className="bg-card space-y-4 rounded-xl border p-5">
      {query.error && (
        <p role="alert" className="text-destructive text-sm">
          {detailOf(query.error)}
        </p>
      )}
      <DataTable
        rows={rows.slice((page - 1) * size, page * size)}
        rowKey={(job) => job.job_id}
        columnCount={6}
        isPending={query.isPending}
        empty="저장된 작업 기록이 없습니다."
        rowProps={(job) => ({ className: "cursor-pointer", onClick: () => setDetail(job) })}
        head={
          <>
            <TableHead>job_id</TableHead>
            <TableHead>input_uri</TableHead>
            <TableHead>status</TableHead>
            <TableHead>step</TableHead>
            <TableHead>started_at</TableHead>
            <TableHead>ended_at</TableHead>
          </>
        }
        renderRow={(job) => (
          <>
            <TableCell className="font-mono text-xs">{job.job_id}</TableCell>
            <TableCell className="max-w-80 truncate" title={job.input_uri}>
              {job.input_uri}
            </TableCell>
            <TableCell>{job.status}</TableCell>
            <TableCell>{job.step ?? "—"}</TableCell>
            <TableCell className="whitespace-nowrap">{formatWhen(job.started_at)}</TableCell>
            <TableCell className="whitespace-nowrap">{formatWhen(job.ended_at)}</TableCell>
          </>
        )}
      />
      <Pagination
        page={page}
        pageSize={size}
        total={rows.length}
        onPage={setPage}
        onPageSize={(value) => {
          setSize(value);
          setPage(1);
        }}
      />
      <Dialog
        open={detail !== null}
        onOpenChange={(open) => {
          if (!open) setDetail(null);
        }}
      >
        <DialogContent className="max-h-[85dvh] overflow-auto sm:max-w-3xl">
          <DialogHeader>
            <DialogTitle>작업 상세</DialogTitle>
          </DialogHeader>
          <pre className="whitespace-pre-wrap break-all text-xs">
            {JSON.stringify(detail, null, 2)}
          </pre>
        </DialogContent>
      </Dialog>
    </section>
  );
}
