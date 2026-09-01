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

/** 마지막 연결 테스트 실패 여부. 현재 연결 가능 여부와 상이. */
function lastAttemptFailed(connection: ConnectionRow) {
  return Boolean(connection.last_error);
}

/**
 * 연결 테스트 `code` 별 안내 문구.
 *
 * @remarks
 * 값 추가 가능. 모르는 코드는 `unknown` 과 동일 처리.
 */
const PROBE_MESSAGES: Record<string, string> = {
  unreachable: "원천에 연결할 수 없습니다. 호스트와 포트를 확인해 주세요.",
  timeout: "연결 시간이 초과되었습니다.",
  auth_failed: "인증에 실패했습니다. Connection 의 계정 정보를 확인해 주세요.",
  database_not_found: "데이터베이스를 찾을 수 없습니다.",
  path_not_found: "경로를 찾을 수 없습니다.",
  unknown: "연결을 확인하지 못했습니다.",
};

/** Source 선택 대화상자. Connection 과 경로 입력. */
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
  /** 연결 테스트 실패 사유. 요청 예외와 구분해 별도 보관. */
  const [probeFailure, setProbeFailure] = useState("");

  const { data, isPending } = useQuery({
    queryKey: ["connections", "for-source"],
    queryFn: () => listConnections({ size: 100 }),
    enabled: open,
  });
  const connections = data?.items ?? [];
  const picked = connections.find((row) => String(row.connection_id) === connectionId) ?? null;

  /** 과거 실패 기록. 복구되었을 수 있어 선택 미차단. */
  const lastFailed = picked ? lastAttemptFailed(picked) : false;
  const isSchema = picked ? usesSchemaPath(picked.connection_type) : false;
  /** 커넥션의 `base_path`. 존재 시 입력 앞에 고정 표시. */
  const prefix = picked ? pathPrefixOf(picked) : "";
  /** 서버 전송값. 입력값은 접두사 하위 경로. */
  const fullPath = joinPath(prefix, path);

  const isDuplicate = picked ? duplicate(connectionId, fullPath) : false;
  const canAdd = Boolean(picked) && !isDuplicate;

  /**
   * 연결 확인 후 Source 추가. 실패 시 대화상자 유지.
   *
   * @remarks
   * 스캔은 접수만 하므로 연결 불가가 스캔 실패로만 드러남. 여기서 확인해 원인을 표시.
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

  /** Connection 선택 시 유형별 기본 경로 자동 입력. */
  function pick(id: string) {
    setConnectionId(id);
    setProbeFailure("");
    clearError();
    const found = connections.find((row) => String(row.connection_id) === id);
    // 접두사가 있으면 하위 경로를 적는 자리.
    setPath(found && !pathPrefixOf(found) ? defaultPathFor(found.connection_type) : "");
  }

  /** 경로 변경 시 직전 연결 테스트 결과 무효. */
  function changePath(value: string) {
    setPath(value);
    setProbeFailure("");
    clearError();
  }

  /** 연결 실패 사유와 요청 예외를 한 자리에 표시. */
  const failure = probeFailure || error;

  // 검증 중 닫기 미허용. 결과 표시 자리 필요.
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
                      {lastAttemptFailed(row) ? (
                        <span className="text-status-review text-xs">최근 연결 실패</span>
                      ) : null}
                    </span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {lastFailed ? (
            <div role="status" className="flex items-start gap-3 rounded-md border p-3 text-sm">
              <TriangleAlert className="text-status-review mt-0.5 size-5 shrink-0" />
              <span>
                마지막 연결이 실패한 Connection 입니다. 「선택」을 누르면 지금 상태로 다시
                확인합니다.
              </span>
            </div>
          ) : null}

          {picked ? (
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
          ) : null}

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
