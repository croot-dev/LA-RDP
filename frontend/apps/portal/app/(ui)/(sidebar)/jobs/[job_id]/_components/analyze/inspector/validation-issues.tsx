"use client";
import { useState } from "react";
import { Button } from "@/components/ui/button";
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
import type { Validation } from "../data/types";
import { fullscreenContainer } from "../use-workspace";

/** {@link ValidationIssues} 의 props. */
interface Props {
  documentName: string;
  validation: Validation;
  /** 상세로 이동 가능한 의미 항목 ID. 그 외 ID는 텍스트로만 표시 */
  itemIds: ReadonlySet<string>;
  onSelectItem: (id: string) => void;
}

/** 검증 이슈 요약 한 줄과 이슈 목록 모달. */
export function ValidationIssues({ documentName, validation, itemIds, onSelectItem }: Props) {
  const [open, setOpen] = useState(false);
  const { issues } = validation;
  return (
    <>
      <div className="border-status-review-border bg-status-review-subtle flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3 text-xs">
        <p>
          <span className="font-medium">검증 이슈 {issues.length.toLocaleString()}건</span>
          <span className="text-muted-foreground ml-2 tabular-nums">
            유효 {validation.valid ?? "-"} · 무효 {validation.invalid ?? "-"}
          </span>
        </p>
        {issues.length > 0 && (
          <Button variant="outline" size="xs" onClick={() => setOpen(true)}>
            보기
          </Button>
        )}
      </div>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent
          container={fullscreenContainer()}
          className="flex max-h-[85dvh] flex-col sm:max-w-3xl"
        >
          <DialogHeader>
            <DialogTitle>검증 이슈 {issues.length.toLocaleString()}건</DialogTitle>
            <DialogDescription className="break-all">{documentName}</DialogDescription>
          </DialogHeader>
          <div className="min-h-0 overflow-y-auto">
            <Table className="text-xs">
              <TableHeader>
                <TableRow>
                  <TableHead>사유</TableHead>
                  <TableHead className="w-48">항목 ID</TableHead>
                  <TableHead className="w-32">코드</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {issues.map((issue, index) => {
                  const target = issue.itemId && itemIds.has(issue.itemId) ? issue.itemId : null;
                  return (
                    <TableRow key={index}>
                      <TableCell className="whitespace-normal">{issue.reason}</TableCell>
                      <TableCell className="whitespace-normal break-all font-mono">
                        {target ? (
                          <button
                            type="button"
                            className="text-primary text-left underline-offset-2 hover:underline"
                            onClick={() => {
                              setOpen(false);
                              onSelectItem(target);
                            }}
                          >
                            {target}
                          </button>
                        ) : (
                          (issue.itemId ?? "-")
                        )}
                      </TableCell>
                      <TableCell className="text-muted-foreground break-all font-mono">
                        {issue.code}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
