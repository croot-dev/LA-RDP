"use client";

import { useQuery } from "@tanstack/react-query";
import { TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { listConnections, type ConnectionRow } from "@/lib/api/connections";

/**
 * 마지막 연결 테스트가 실패한 Connection 인지.
 *
 * @remarks
 * `status` 는 자유 문자열이라 값을 추측하지 않고 `last_error` 로 판단한다.
 */
function isUnreachable(connection: ConnectionRow) {
  return Boolean(connection.last_error);
}

/** Source 하나를 고르는 대화상자. Connection 과 경로를 받는다. */
export function SourceAddDialog({
  open,
  onOpenChange,
  onAdd,
  duplicate,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAdd: (connection: ConnectionRow, path: string) => void;
  duplicate: (connectionId: string, path: string) => boolean;
}) {
  const [connectionId, setConnectionId] = useState("");
  const [path, setPath] = useState("");

  const { data, isPending } = useQuery({
    queryKey: ["connections", "for-source"],
    queryFn: () => listConnections({ size: 100 }),
    enabled: open,
  });
  const connections = data?.items ?? [];
  const picked = connections.find((row) => String(row.connection_id) === connectionId) ?? null;

  const unreachable = picked ? isUnreachable(picked) : false;
  const isDuplicate = picked ? duplicate(connectionId, path) : false;
  const canAdd = Boolean(picked) && !unreachable && !isDuplicate;

  useEffect(() => {
    if (open) return;
    setConnectionId("");
    setPath("");
  }, [open]);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!picked || !canAdd) return;
    onAdd(picked, path);
    onOpenChange(false);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Source 추가</DialogTitle>
          <DialogDescription>수집할 원천과 경로를 선택해 주세요.</DialogDescription>
        </DialogHeader>

        <form onSubmit={submit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="source-connection">Connection</Label>
            <Select value={connectionId} onValueChange={setConnectionId} disabled={isPending}>
              <SelectTrigger id="source-connection" className="w-full">
                <SelectValue
                  placeholder={isPending ? "불러오는 중…" : "Connection 을 선택해 주세요"}
                />
              </SelectTrigger>
              <SelectContent>
                {connections.map((row) => (
                  <SelectItem key={row.connection_id} value={String(row.connection_id)}>
                    <span className="flex items-center gap-2">
                      {row.name}
                      {isUnreachable(row) ? (
                        <span className="text-status-review text-xs">연결 오류</span>
                      ) : null}
                    </span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {unreachable ? (
            <div role="alert" className="flex items-center gap-3 rounded-md border p-3 text-sm">
              <TriangleAlert className="text-status-review size-5 shrink-0" />
              <span>연결 상태에 오류가 있습니다. Connection 을 먼저 점검해 주세요.</span>
            </div>
          ) : (
            <div className="space-y-2">
              <Label htmlFor="source-path">경로</Label>
              <Input
                id="source-path"
                value={path}
                onChange={(event) => setPath(event.target.value)}
                placeholder="예: /ardp/output"
              />
              {isDuplicate ? (
                <p role="alert" className="text-status-error text-xs">
                  이미 추가된 경로입니다.
                </p>
              ) : null}
            </div>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              취소
            </Button>
            <Button type="submit" disabled={!canAdd}>
              선택
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
