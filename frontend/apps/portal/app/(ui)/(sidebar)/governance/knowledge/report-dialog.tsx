"use client";

import { useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";

import { StatusBadge, type StatusBadgeProps } from "@/components/ardp/status-badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { detailOf } from "@/lib/api/client";
import type { GdGroup } from "@/lib/api/gd-groups";
import { formatWhen } from "@/lib/format";
import { gdReportQueryOptions } from "@/lib/queries/gd-groups";

/** GDB 문서별 결과 표시. 모르는 값은 원문 그대로 대기 색으로 표시. */
const DOCUMENT_STATUS: Record<string, { label: string; tone: StatusBadgeProps["tone"] }> = {
  built: { label: "완료", tone: "success" },
  partial: { label: "일부 실패", tone: "review" },
  empty: { label: "추출 없음", tone: "waiting" },
  failed: { label: "실패", tone: "error" },
};

/**
 * 지식 그룹 생성 결과. GDB `report.json` 의 문서별 결과.
 *
 * @remarks
 * GDB 가 `completed` 여도 문서 단위로 `partial` · `failed` 가 섞일 수 있어 그룹 상태만으로는
 * 알 수 없다 (설계 §3).
 */
export function GdReportDialog({ group, onClose }: { group: GdGroup | null; onClose: () => void }) {
  const report = useQuery({
    ...gdReportQueryOptions(group?.id ?? 0),
    enabled: group !== null,
  });
  const job = report.data?.job;
  const documents = job?.result?.documents ?? [];

  return (
    <Dialog open={group !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>생성 결과 · {group?.name}</DialogTitle>
          <DialogDescription>
            {formatWhen(job?.started_at, { precision: "minute" })} ~{" "}
            {formatWhen(job?.ended_at, { precision: "minute", fallback: "진행 중" })}
          </DialogDescription>
        </DialogHeader>
        {report.isPending && (
          <p role="status" className="text-muted-foreground flex items-center gap-2 text-sm">
            <Loader2 aria-hidden="true" className="size-4 animate-spin" />
            결과를 불러오는 중입니다
          </p>
        )}
        {report.isError && (
          <p role="alert" className="text-destructive text-sm">
            {detailOf(report.error)}
          </p>
        )}
        {job && (
          <div className="min-w-0 space-y-3">
            <dl className="bg-muted/40 grid grid-cols-3 gap-3 rounded-lg px-3 py-2.5 text-sm">
              {[
                ["지식", job.result?.knowledge_rows],
                ["용어", job.result?.term_rows],
                ["거부", job.result?.rejected],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-muted-foreground text-xs">{label}</dt>
                  <dd className="font-medium tabular-nums">{value ?? "-"}</dd>
                </div>
              ))}
            </dl>
            {job.error?.message && (
              <p role="alert" className="text-destructive text-sm">
                {job.error.message}
              </p>
            )}
            <div className="max-h-96 overflow-auto rounded-lg border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>문서</TableHead>
                    <TableHead>결과</TableHead>
                    <TableHead className="text-right">섹션</TableHead>
                    <TableHead className="text-right">지식</TableHead>
                    <TableHead className="text-right">용어</TableHead>
                    <TableHead className="text-right">거부</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {documents.map((document) => {
                    const status = DOCUMENT_STATUS[document.status];
                    return (
                      <TableRow key={document.name}>
                        <TableCell className="max-w-64 whitespace-normal">
                          <p className="break-all">{document.name}</p>
                          {document.warnings.map((warning) => (
                            <p key={warning} className="text-muted-foreground text-xs">
                              {warning}
                            </p>
                          ))}
                        </TableCell>
                        <TableCell>
                          <StatusBadge tone={status?.tone ?? "waiting"}>
                            {status?.label ?? document.status}
                          </StatusBadge>
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {document.sections}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {document.knowledge}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">{document.terms}</TableCell>
                        <TableCell className="text-right tabular-nums">
                          {document.rejected}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                  {documents.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={6} className="text-muted-foreground text-center">
                        문서별 결과가 없습니다.
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
