"use client";

import { useQuery } from "@tanstack/react-query";
import { ErrorRetry } from "@/components/ardp/error-retry";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import type { JobOutputStage } from "@/lib/api/jobs";
import { jobRunErrorQueryOptions } from "@/lib/queries/jobs";
import { ErrorMessage } from "../../../_components/job-error-message";
import { STAGE_LABEL } from "../../../_components/job-ui";

export function OutputErrorDialog({
  jobId,
  stage,
  inputName,
  live,
  onClose,
}: {
  jobId: number;
  stage: JobOutputStage;
  inputName: string;
  live: boolean;
  onClose: () => void;
}) {
  const query = useQuery({
    ...jobRunErrorQueryOptions(jobId, stage.id, stage.run_id ?? "", live),
    enabled: !!stage.run_id,
  });
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{STAGE_LABEL[stage.id] ?? stage.id} 오류</DialogTitle>
          <DialogDescription className="break-all">{inputName}</DialogDescription>
        </DialogHeader>
        {!stage.run_id ? (
          <p className="text-muted-foreground text-sm">Run ID가 없어 오류를 조회할 수 없습니다.</p>
        ) : query.isError ? (
          <ErrorRetry message={query.error.message} onRetry={() => void query.refetch()} />
        ) : query.isPending ? (
          <Skeleton className="h-24" />
        ) : query.data ? (
          <div className="min-w-0 text-sm">
            <ErrorMessage key={query.data.run_id} row={query.data} />
          </div>
        ) : (
          <p className="text-muted-foreground text-sm">
            현재 실패 오류를 찾을 수 없습니다. 재시도에 성공한 항목은 오류 목록에서 제외됩니다.
          </p>
        )}
      </DialogContent>
    </Dialog>
  );
}
