"use client";

import { useQuery } from "@tanstack/react-query";
import { LoaderCircle, TriangleAlert } from "lucide-react";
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
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
  InputGroupText,
} from "@/components/ui/input-group";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useFormSubmit } from "@/hooks/use-form-submit";
import { listConnections, testSavedConnection, type ConnectionRow } from "@/lib/api/connections";

import { defaultPathFor, joinPath, pathPrefixOf, usesSchemaPath } from "./job-source";

/** 마지막 연결 테스트가 실패한 Connection 인지. */
function isUnreachable(connection: ConnectionRow) {
  return Boolean(connection.last_error);
}

/**
 * 연결 테스트 `code` 별 안내 문구.
 *
 * @remarks
 * 값은 앞으로 늘어날 수 있으므로 모르는 코드는 `unknown` 과 동일하게 처리.
 */
const PROBE_MESSAGES: Record<string, string> = {
  unreachable: "원천에 연결할 수 없습니다. 호스트와 포트를 확인해 주세요.",
  timeout: "연결 시간이 초과되었습니다.",
  auth_failed: "인증에 실패했습니다. Connection 의 계정 정보를 확인해 주세요.",
  database_not_found: "데이터베이스를 찾을 수 없습니다.",
  path_not_found: "경로를 찾을 수 없습니다.",
  unknown: "연결을 확인하지 못했습니다.",
};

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
  /** 연결 테스트가 실패로 끝났을 때의 사유. 예외와 구분해 따로 담는다. */
  const [probeFailure, setProbeFailure] = useState("");

  const { data, isPending } = useQuery({
    queryKey: ["connections", "for-source"],
    queryFn: () => listConnections({ size: 100 }),
    enabled: open,
  });
  const connections = data?.items ?? [];
  const picked = connections.find((row) => String(row.connection_id) === connectionId) ?? null;

  const unreachable = picked ? isUnreachable(picked) : false;
  const isSchema = picked ? usesSchemaPath(picked.connection_type) : false;
  /** 커넥션에 적힌 `base_path`. 있으면 입력 앞에 붙박이로 보인다. */
  const prefix = picked ? pathPrefixOf(picked) : "";
  /** 서버로 가는 값. 사용자가 적은 것은 접두사 아래 경로다. */
  const fullPath = joinPath(prefix, path);

  const isDuplicate = picked ? duplicate(connectionId, fullPath) : false;
  const canAdd = Boolean(picked) && !unreachable && !isDuplicate;

  /**
   * 연결을 확인한 뒤 Source 추가.
   *
   * @remarks
   * 스캔은 접수만 하고 결과를 나중에 확인하므로, 연결 불가는 스캔 실패로만 드러남.
   * 대화상자를 닫기 전에 확인해 원인을 이 자리에서 표시.
   */
  const { submitting, error, handleSubmit, clearError } = useFormSubmit(async () => {
    if (!picked || !canAdd) return;

    setProbeFailure("");
    const probe = await testSavedConnection(picked.connection_id, fullPath || undefined);
    if (!probe.connected) {
      setProbeFailure(probe.detail || PROBE_MESSAGES[probe.code] || PROBE_MESSAGES.unknown);
      return;
    }

    onAdd(picked, fullPath);
    onOpenChange(false);
  });

  useEffect(() => {
    if (open) return;
    setConnectionId("");
    setPath("");
    setProbeFailure("");
    clearError();
  }, [open, clearError]);

  /** Connection 을 고르면 그 유형이 쓰는 경로를 채워 준다. */
  function pick(id: string) {
    setConnectionId(id);
    setProbeFailure("");
    clearError();
    const found = connections.find((row) => String(row.connection_id) === id);
    // 접두사가 있으면 그 아래를 적는 자리다.
    setPath(found && !pathPrefixOf(found) ? defaultPathFor(found.connection_type) : "");
  }

  /** 경로를 고치면 직전 연결 테스트 결과는 무효. */
  function changePath(value: string) {
    setPath(value);
    setProbeFailure("");
    clearError();
  }

  /** 연결 실패 사유와 요청 자체의 예외를 한 자리에 표시. */
  const failure = probeFailure || error;

  // 검증 중에는 닫지 않음. 결과를 표시할 자리 필요.
  const handleOpenChange = (next: boolean) => {
    if (!submitting) onOpenChange(next);
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Source 추가</DialogTitle>
          <DialogDescription>수집할 원천과 경로를 선택해 주세요.</DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="source-connection">Connection</Label>
            <Select value={connectionId} onValueChange={pick} disabled={isPending}>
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
              <Label htmlFor="source-path">{isSchema ? "스키마" : "경로"}</Label>
              {prefix ? (
                <InputGroup>
                  <InputGroupAddon>
                    <InputGroupText className="font-mono">{prefix}/</InputGroupText>
                  </InputGroupAddon>
                  <InputGroupInput
                    id="source-path"
                    value={path}
                    onChange={(event) => changePath(event.target.value)}
                    placeholder="예: output"
                  />
                </InputGroup>
              ) : (
                <Input
                  id="source-path"
                  value={path}
                  onChange={(event) => changePath(event.target.value)}
                  placeholder={isSchema ? "예: public" : "예: /ardp/output"}
                />
              )}
              {isDuplicate ? (
                <p role="alert" className="text-status-error text-xs">
                  이미 추가된 경로입니다.
                </p>
              ) : null}
              {failure ? (
                <p role="alert" className="text-status-error text-xs">
                  {failure}
                </p>
              ) : null}
            </div>
          )}

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              disabled={submitting}
              onClick={() => onOpenChange(false)}
            >
              취소
            </Button>
            <Button type="submit" disabled={!canAdd || submitting}>
              {submitting ? (
                <>
                  <LoaderCircle className="animate-spin" />
                  연결 확인 중…
                </>
              ) : (
                "선택"
              )}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
