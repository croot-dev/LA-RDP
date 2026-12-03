"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { pageTabsListClassName, pageTabsTriggerClassName } from "@/components/ardp/page-tabs";
import { StatusBadge } from "@/components/ardp/status-badge";
import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { TableCell, TableHead } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useConfirm } from "@/hooks/use-confirm";
import { detailOf } from "@/lib/api/client";
import { GdGroupError, type GdGroup } from "@/lib/api/gd-groups";
import { formatWhen } from "@/lib/format";
import {
  gdGroupsQueryOptions,
  useCancelGdGroup,
  useDeleteGdGroup,
  useRebuildGdGroup,
} from "@/lib/queries/gd-groups";

import { useKnowledgeCreate } from "./create-controls";
import { LanceViewer } from "./data-viewer";
import { GD_STATUS } from "./gd-status";
import { GdGroupDetailDialog } from "./group-detail-dialog";
import { GdReportDialog } from "./report-dialog";
import { KnowledgeUploadZone } from "./upload-zone";

type View = "groups" | "all";

export function KnowledgeWorkspace({
  embeddingModel,
  outputUri,
}: {
  embeddingModel: string;
  outputUri: string;
}) {
  const { open, setOpen } = useKnowledgeCreate();
  const { toast } = useToast();
  const confirm = useConfirm();
  const groups = useQuery(gdGroupsQueryOptions());
  const cancel = useCancelGdGroup();
  const rebuild = useRebuildGdGroup();
  const remove = useDeleteGdGroup();
  const [view, setView] = useState<View>("groups");
  const [reportOf, setReportOf] = useState<GdGroup | null>(null);
  /** 상세를 연 그룹. 목록 폴링으로 바뀐 상태가 상세에도 보이도록 id 만 보관. */
  const [detailId, setDetailId] = useState<number | null>(null);
  const detail = groups.data?.find((group) => group.id === detailId) ?? null;

  const busy = (group: GdGroup) =>
    [cancel, rebuild, remove].some(
      (mutation) => mutation.isPending && mutation.variables === group.id,
    );

  const fail = (title: string) => (cause: unknown) => {
    const jobs = cause instanceof GdGroupError ? cause.jobs : [];
    toast({
      type: "error",
      title,
      description: jobs.length
        ? `${detailOf(cause)} — 작업 ${jobs.map((job) => `#${job.job_id}`).join(", ")}`
        : detailOf(cause),
    });
  };

  async function cancelGroup(group: GdGroup) {
    const ok = await confirm({
      title: "지식 생성을 취소할까요?",
      description: `${group.name} · 진행 중인 단계가 끝날 때까지 취소 중으로 표시되고, 취소가 끝나면 실패 상태가 되어 재생성할 수 있습니다.`,
      confirmLabel: "생성 취소",
    });
    if (ok) cancel.mutate(group.id, { onError: fail("생성을 취소하지 못했습니다") });
  }

  async function deleteGroup(group: GdGroup) {
    const ok = await confirm({
      title: "지식 그룹을 삭제할까요?",
      description: `${group.name} 그룹의 지식 데이터가 삭제되고 새 작업에서 선택할 수 없습니다. 이 그룹을 쓰는 작업이 있으면 삭제되지 않습니다.`,
      confirmLabel: "삭제",
      tone: "destructive",
    });
    if (!ok) return;
    remove.mutate(group.id, {
      onSuccess: () =>
        toast({ type: "success", title: "지식 그룹을 삭제했습니다.", description: group.name }),
      onError: fail("지식 그룹을 삭제하지 못했습니다"),
    });
  }

  return (
    <>
      <KnowledgeUploadZone
        embeddingModel={embeddingModel}
        outputUri={outputUri}
        open={open}
        onOpenChange={setOpen}
      >
        <Tabs
          value={view}
          onValueChange={(value) => setView(value as View)}
          className="min-w-0 gap-5"
        >
          <div className="overflow-x-auto border-b">
            <TabsList variant="line" className={pageTabsListClassName} aria-label="지식 보기">
              <TabsTrigger value="groups" className={pageTabsTriggerClassName}>
                지식 그룹 <span className="text-xs tabular-nums">{groups.data?.length ?? "?"}</span>
              </TabsTrigger>
              <TabsTrigger value="all" className={pageTabsTriggerClassName}>
                전체 지식
              </TabsTrigger>
            </TabsList>
          </div>
          {/* 다른 목록 화면 · `전체 지식` 탭과 같은 카드. 회색 페이지 바탕에 표가 바로 놓이지 않게 */}
          <TabsContent value="groups" className="bg-card min-w-0 space-y-2 rounded-xl border p-5">
            {groups.isError && (
              <p role="alert" className="text-destructive text-sm">
                {detailOf(groups.error)}
              </p>
            )}
            <DataTable
              rows={groups.data ?? []}
              rowKey={(group) => group.id}
              columnCount={4}
              isPending={groups.isPending}
              empty="등록된 지식 그룹이 없습니다."
              rowProps={(group) => ({
                className: "cursor-pointer",
                onClick: () => setDetailId(group.id),
              })}
              head={
                <>
                  <TableHead>이름</TableHead>
                  <TableHead>상태</TableHead>
                  <TableHead>생성</TableHead>
                  <TableHead className="text-right">동작</TableHead>
                </>
              }
              renderRow={(group) => {
                const status = GD_STATUS[group.status];
                const disabled = busy(group);
                return (
                  <>
                    <TableCell className="max-w-96 whitespace-normal">
                      <button
                        type="button"
                        className="text-left font-medium underline-offset-4 hover:underline focus-visible:underline"
                        onClick={(event) => {
                          event.stopPropagation();
                          setDetailId(group.id);
                        }}
                      >
                        {group.name}
                      </button>
                      <p className="text-muted-foreground break-all font-mono text-xs">
                        {group.gdb_job_id ?? "job_id 없음"}
                      </p>
                      {group.status_msg && (
                        <p className="text-destructive text-xs">{group.status_msg}</p>
                      )}
                    </TableCell>
                    <TableCell>
                      <StatusBadge tone={status.tone}>{status.label}</StatusBadge>
                    </TableCell>
                    <TableCell className="text-muted-foreground tabular-nums">
                      {formatWhen(group.created_at, { precision: "minute" })}
                    </TableCell>
                    <TableCell>
                      {/* 행 클릭은 상세를 연다. 동작 버튼은 그 클릭과 분리. */}
                      <div
                        className="flex justify-end gap-2"
                        onClick={(event) => event.stopPropagation()}
                      >
                        {group.report_uri && (
                          <Button size="sm" variant="outline" onClick={() => setReportOf(group)}>
                            결과
                          </Button>
                        )}
                        {group.status === "CREATING" && group.gdb_job_id && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={disabled}
                            onClick={() => void cancelGroup(group)}
                          >
                            취소
                          </Button>
                        )}
                        {group.status === "FAILED" && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={disabled}
                            onClick={() =>
                              rebuild.mutate(group.id, { onError: fail("재생성하지 못했습니다") })
                            }
                          >
                            재생성
                          </Button>
                        )}
                        {["READY", "FAILED", "DELETING"].includes(group.status) && (
                          <Button
                            size="sm"
                            variant="destructive"
                            disabled={disabled}
                            onClick={() => void deleteGroup(group)}
                          >
                            삭제
                          </Button>
                        )}
                      </div>
                    </TableCell>
                  </>
                );
              }}
            />
          </TabsContent>
          <TabsContent value="all" className="min-w-0">
            <LanceViewer />
          </TabsContent>
        </Tabs>
      </KnowledgeUploadZone>
      {/* 드롭 영역 밖에 둔다. 포털이어도 React 이벤트는 감싼 요소로 전파되어 업로드 창이 열림. */}
      <GdReportDialog group={reportOf} onClose={() => setReportOf(null)} />
      <GdGroupDetailDialog group={detail} onClose={() => setDetailId(null)} />
    </>
  );
}
