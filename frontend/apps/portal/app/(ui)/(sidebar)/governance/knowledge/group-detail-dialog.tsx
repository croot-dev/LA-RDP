"use client";

import { StatusBadge } from "@/components/ardp/status-badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { GdGroup } from "@/lib/api/gd-groups";
import { formatWhen } from "@/lib/format";

import { LanceViewer } from "./data-viewer";
import { GD_STATUS } from "./gd-status";

/**
 * 지식 그룹 상세. 그 그룹(GDB 빌드 `job_id`)에 속한 Lance 행만 표시.
 *
 * @remarks
 * `gdb_job_id` 가 없으면 빌드가 시작되지 않은 그룹이라 보여줄 행이 없다.
 */
export function GdGroupDetailDialog({
  group,
  onClose,
}: {
  group: GdGroup | null;
  onClose: () => void;
}) {
  return (
    <Dialog open={group !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-6xl">
        {group && (
          <>
            <DialogHeader>
              <DialogTitle className="flex items-center gap-2">
                {group.name}
                <StatusBadge tone={GD_STATUS[group.status].tone}>
                  {GD_STATUS[group.status].label}
                </StatusBadge>
              </DialogTitle>
              <DialogDescription>이 지식 그룹이 만든 지식·용어·출처입니다.</DialogDescription>
            </DialogHeader>
            <dl className="bg-muted/40 grid min-w-0 grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1.5 rounded-lg px-3 py-2.5 text-xs">
              <dt className="text-muted-foreground">job_id</dt>
              <dd className="break-all font-mono">{group.gdb_job_id ?? "없음"}</dd>
              <dt className="text-muted-foreground">입력 경로</dt>
              <dd className="break-all font-mono">{group.input_uri}</dd>
              <dt className="text-muted-foreground">생성</dt>
              <dd>{formatWhen(group.created_at)}</dd>
              <dt className="text-muted-foreground">상태 변경</dt>
              <dd>{formatWhen(group.updated_at)}</dd>
              {group.status_msg && (
                <>
                  <dt className="text-muted-foreground">메시지</dt>
                  <dd className="text-destructive break-all">{group.status_msg}</dd>
                </>
              )}
            </dl>
            {group.gdb_job_id ? (
              <LanceViewer groupId={group.id} embedded />
            ) : (
              <p className="text-muted-foreground text-sm">
                빌드가 시작되지 않아 이 그룹에 속한 지식이 없습니다.
              </p>
            )}
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
