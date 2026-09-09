"use client";

import { useQuery } from "@tanstack/react-query";
import { LoaderCircle, Plus, TriangleAlert } from "lucide-react";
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
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useFormSubmit } from "@/hooks/use-form-submit";
import { testSavedConnection, type ConnectionRow } from "@/lib/api/connections";
import { connectionsQueryOptions } from "@/lib/queries/connections";

import { ConnectionSheet } from "../../../connections/_components/connection-sheet";
import { defaultPathFor, pathPrefixOf, usesSchemaPath } from "./job-source";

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

/**
 * 등록 드로어를 여는 선택지의 값.
 *
 * @remarks
 * `connection_id` 는 숫자를 문자열로 넘기므로 충돌 불가.
 */
const REGISTER_OPTION = "register";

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
  /** Connection 등록 드로어 열림 여부. */
  const [registering, setRegistering] = useState(false);

  /** 등록 직후 목록 갱신 전까지 선택을 유지하는 자리. */
  const [justCreated, setJustCreated] = useState<ConnectionRow | null>(null);

  const { data, isPending } = useQuery({
    ...connectionsQueryOptions({ size: 100 }),
    enabled: open,
  });
  // 등록한 행이 목록에 아직 없으면 앞에 세운다. 무효화 후 재조회가 끝나면 목록 쪽이 이긴다.
  const fetched = data?.items ?? [];
  const connections =
    justCreated && !fetched.some((row) => row.connection_id === justCreated.connection_id)
      ? [...fetched, justCreated]
      : fetched;
  const picked = connections.find((row) => String(row.connection_id) === connectionId) ?? null;

  /** 과거 실패 기록. 복구되었을 수 있어 선택 미차단. */
  const lastFailed = picked ? lastAttemptFailed(picked) : false;
  const isSchema = picked ? usesSchemaPath(picked.connection_type) : false;
  /** 커넥션의 `base_path`. 서버가 부착하므로 표시 전용. */
  const prefix = picked ? pathPrefixOf(picked) : "";

  const isDuplicate = picked ? duplicate(connectionId, path) : false;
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
    const probe = await testSavedConnection(picked.connection_id, path || undefined);
    if (!probe.connected) {
      setProbeFailure(probe.detail || PROBE_MESSAGES[probe.code] || PROBE_MESSAGES.unknown);
      return;
    }

    onAdd(picked, path);
    onOpenChange(false);
  });

  useEffect(() => {
    if (open) return;
    setConnectionId("");
    setPath("");
    setProbeFailure("");
    setRegistering(false);
    setJustCreated(null);
    clearError();
  }, [open, clearError]);

  /**
   * Connection 선택 시 유형별 기본 경로 자동 입력.
   *
   * @param id - 선택한 `connection_id`
   * @param from - 찾을 목록. 등록 직후에는 갱신된 목록을 직접 전달
   */
  function pick(id: string, from: ConnectionRow[] = connections) {
    setConnectionId(id);
    setProbeFailure("");
    clearError();
    const found = from.find((row) => String(row.connection_id) === id);
    // 접두사가 있으면 하위 경로를 적는 자리.
    setPath(found && !pathPrefixOf(found) ? defaultPathFor(found.connection_type) : "");
  }

  /**
   * Select 선택 처리. 등록 선택지는 값을 바꾸지 않고 드로어만 연다.
   *
   * @param value - 선택한 `connection_id` 또는 {@link REGISTER_OPTION}
   */
  function choose(value: string) {
    if (value === REGISTER_OPTION) setRegistering(true);
    else pick(value);
  }

  /** 등록 직후 그 Connection 을 선택 상태로 전환. */
  function afterRegister(created: ConnectionRow) {
    setRegistering(false);
    setJustCreated(created);
    pick(String(created.connection_id), [created]);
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
    <>
      {/* 등록 드로어를 열 때 닫는다. Dialog 위에 Sheet 를 겹치면 포커스 트랩이 중첩. */}
      <Dialog open={open && !registering} onOpenChange={handleOpenChange}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Source 추가</DialogTitle>
            <DialogDescription>수집할 원천과 경로를 선택해 주세요.</DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="source-connection">Connection</Label>
              <Select value={connectionId} onValueChange={choose} disabled={isPending}>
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
                  {connections.length > 0 ? <SelectSeparator /> : null}
                  <SelectItem value={REGISTER_OPTION}>
                    <span className="flex items-center gap-2">
                      <Plus className="size-4" />새 Connection 등록
                    </span>
                  </SelectItem>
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

      {/* Connection 목록 화면과 동일한 등록 폼. 닫으면 Source 선택으로 복귀. */}
      <ConnectionSheet
        open={registering}
        row={null}
        onClose={() => setRegistering(false)}
        onSaved={afterRegister}
      />
    </>
  );
}
