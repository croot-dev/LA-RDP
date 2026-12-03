"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { CircleAlert, Loader2 } from "lucide-react";

import { StatusBadge } from "@/components/ardp/status-badge";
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { detailOf } from "@/lib/api/client";
import type { GdFile, GdGroup } from "@/lib/api/gd-groups";
import { formatBytes, formatWhen } from "@/lib/format";
import { gdFilesQueryOptions } from "@/lib/queries/gd-groups";

import { LanceViewer } from "./data-viewer";
import { GD_STATUS } from "./gd-status";

/**
 * 지식 그룹 상세 대화상자. 올린 문서와 그 그룹(GDB 빌드 `job_id`)의 Lance 행을 탭으로 표시.
 *
 * @remarks
 * Lance 표는 그 탭을 열 때 조회한다. 비활성 탭은 그려지지 않으므로 문서만 볼 때 표 조회가 없다.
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
              <DialogDescription>
                {group.gdb_job_id ?? "빌드 전"} ·{" "}
                {formatWhen(group.created_at, { precision: "minute" })} 생성
              </DialogDescription>
            </DialogHeader>
            {group.status_msg && (
              <p
                role="alert"
                className="border-destructive/30 bg-destructive/5 text-destructive flex items-start gap-2 rounded-lg border px-3 py-2 text-sm"
              >
                <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                <span className="min-w-0 break-all">{group.status_msg}</span>
              </p>
            )}
            {/* 그룹마다 첫 탭부터 시작하도록 key 로 분리 */}
            <GroupTabs key={group.id} group={group} />
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

function GroupTabs({ group }: { group: GdGroup }) {
  return (
    <div className="min-w-0">
      <Tabs defaultValue="files" className="min-w-0 gap-3">
        <TabsList variant="line" aria-label="지식 그룹 상세">
          <TabsTrigger value="files">문서</TabsTrigger>
          <TabsTrigger value="knowledge" disabled={!group.gdb_job_id}>
            지식 데이터
          </TabsTrigger>
        </TabsList>
        <TabsContent value="files" className="min-w-0">
          <GroupFiles groupId={group.id} inputUri={group.input_uri} />
        </TabsContent>
        <TabsContent value="knowledge" className="min-w-0">
          {group.gdb_job_id && <LanceViewer groupId={group.id} embedded />}
        </TabsContent>
      </Tabs>
    </div>
  );
}

/** 윗줄 배치는 `지식 데이터` 탭(`LanceViewer`)과 같다 — 왼쪽 요약, 오른쪽 S3 경로. */
function GroupFiles({ groupId, inputUri }: { groupId: number; inputUri: string }) {
  const files = useQuery(gdFilesQueryOptions(groupId));
  const total = files.data?.reduce((sum, file) => sum + file.size, 0) ?? 0;

  return (
    <section className="min-w-0 space-y-4">
      <div className="flex flex-wrap items-center gap-3 pb-1">
        <p className="text-muted-foreground text-sm tabular-nums">
          {files.data ? `${files.data.length}개 · ${formatBytes(total)}` : " "}
        </p>
        <p className="text-muted-foreground ml-auto max-w-full truncate text-xs" title={inputUri}>
          {inputUri}
        </p>
      </div>
      <FileTable files={files} />
    </section>
  );
}

function FileTable({ files }: { files: UseQueryResult<GdFile[]> }) {
  if (files.isPending) {
    return (
      <p role="status" className="text-muted-foreground flex items-center gap-2 text-sm">
        <Loader2 aria-hidden="true" className="size-4 animate-spin" />
        문서 목록을 불러오는 중입니다
      </p>
    );
  }
  if (files.isError) {
    return (
      <p role="alert" className="text-destructive text-sm">
        {detailOf(files.error)}
      </p>
    );
  }
  return (
    <div className="bg-card max-h-72 overflow-auto rounded-lg border">
      <Table>
        <TableHeader>
          {/* `DataTable` 과 같은 열 머리 배경 */}
          <TableRow className="bg-muted/70 hover:bg-muted/70">
            <TableHead>이름</TableHead>
            <TableHead className="w-40">올린 시각</TableHead>
            <TableHead className="w-24 text-right">크기</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {files.data.map((file) => (
            <TableRow key={file.name}>
              <TableCell className="max-w-0 truncate" title={file.name}>
                {file.name}
              </TableCell>
              <TableCell className="text-muted-foreground tabular-nums">
                {formatWhen(file.uploaded_at, { precision: "minute" })}
              </TableCell>
              <TableCell
                className="text-muted-foreground text-right tabular-nums"
                title={`${file.size.toLocaleString()} bytes`}
              >
                {formatBytes(file.size)}
              </TableCell>
            </TableRow>
          ))}
          {files.data.length === 0 && (
            <TableRow>
              <TableCell colSpan={3} className="text-muted-foreground text-center">
                올린 문서가 없습니다.
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    </div>
  );
}
