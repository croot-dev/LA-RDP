"use client";

import { useQuery } from "@tanstack/react-query";
import { LoaderCircle, Plus, TriangleAlert } from "lucide-react";
import { useEffect, useId, useState } from "react";

import { ConnectionInfo } from "@/components/ardp/connection-info";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
import { useConnectionTypeLabel } from "@/lib/queries/connection-types";
import { connectionsQueryOptions } from "@/lib/queries/connections";

import { badgeOf } from "../../../connections/_components/connection-ui";
import { ConnectionCreateSheet } from "../../../connections/_components/create/create-sheet";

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
  unreachable: "연결할 수 없습니다. 호스트와 포트를 확인해 주세요.",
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

/**
 * Connection 선택 대화상자. Source 추가와 Destination 지정이 함께 쓴다.
 *
 * @remarks
 * 경로·스키마는 입력받지 않는다. 수집 범위와 저장 위치는 Connection 이 이미 보유하므로
 * 여기서 다시 받으면 같은 값이 두 곳에 존재하게 된다.
 *
 * 「추가」를 누를 때 연결을 확인한다. 저장된 접속 정보가 지금도 유효한지는 여기서만
 * 드러나고, 넘기면 스캔 실패나 산출물 저장 실패로만 나타난다.
 */
export function ConnectionAddDialog({
  open,
  onOpenChange,
  onAdd,
  duplicate,
  title,
  description,
  direction,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAdd: (connection: ConnectionRow) => void;
  /** 이미 추가된 Connection 인지 여부. 미지정이면 중복을 막지 않는다 */
  duplicate?: (connectionId: string) => boolean;
  title: string;
  description: string;
  direction: "source" | "destination";
}) {
  // Source 와 Destination 의 대화상자가 함께 마운트되므로 id 가 겹치면 안 된다.
  const selectId = useId();
  const labelOfType = useConnectionTypeLabel();
  const [connectionId, setConnectionId] = useState("");
  /** 연결 테스트 실패 사유. 요청 예외와 구분해 별도 보관. */
  const [probeFailure, setProbeFailure] = useState("");
  /** Connection 등록 드로어 열림 여부. */
  const [registering, setRegistering] = useState(false);

  /** 등록 직후 목록 갱신 전까지 선택을 유지하는 위치. */
  const [justCreated, setJustCreated] = useState<ConnectionRow | null>(null);

  const { data, isPending } = useQuery({
    ...connectionsQueryOptions({ size: 100, direction_type: direction }),
    // 목록 화면의 keepPreviousData 를 끈다. 다른 용도의 Connection 이 잠깐 비친다.
    placeholderData: undefined,
    enabled: open,
  });
  // 등록한 행이 목록에 아직 없으면 뒤에 세운다. 무효화 후 재조회가 끝나면 목록 쪽이 이긴다.
  // 질의가 이미 용도로 좁히므로 목록은 다시 거르지 않고, 서버를 거치지 않은 이 행만 본다.
  const fetched = data?.items ?? [];
  const connections =
    justCreated &&
    justCreated.direction_type === direction &&
    !fetched.some((row) => row.connection_id === justCreated.connection_id)
      ? [...fetched, justCreated]
      : fetched;
  const picked = connections.find((row) => String(row.connection_id) === connectionId) ?? null;

  /** 과거 실패 기록. 복구되었을 수 있어 선택 미차단. */
  const lastFailed = picked ? lastAttemptFailed(picked) : false;

  const isDuplicate = picked ? (duplicate?.(connectionId) ?? false) : false;
  const canAdd = Boolean(picked) && !isDuplicate;

  /** 연결 확인 후 추가. 실패 시 대화상자 유지. */
  const { submitting, error, handleSubmit, clearError } = useFormSubmit(async () => {
    if (!picked || !canAdd) return;

    setProbeFailure("");
    const probe = await testSavedConnection(picked.connection_id);
    if (!probe.connected) {
      setProbeFailure(probe.detail || PROBE_MESSAGES[probe.code] || PROBE_MESSAGES.unknown);
      return;
    }

    onAdd(picked);
    onOpenChange(false);
  });

  useEffect(() => {
    if (open) return;
    setConnectionId("");
    setProbeFailure("");
    setRegistering(false);
    setJustCreated(null);
    clearError();
  }, [open, clearError]);

  /**
   * Select 선택 처리. 등록 선택지는 값을 바꾸지 않고 드로어만 연다.
   *
   * @param value - 선택한 `connection_id` 또는 {@link REGISTER_OPTION}
   */
  function choose(value: string) {
    if (value === REGISTER_OPTION) {
      setRegistering(true);
      return;
    }
    setConnectionId(value);
    setProbeFailure("");
    clearError();
  }

  /** 등록 직후 그 Connection 을 선택 상태로 전환. */
  function afterRegister(created: ConnectionRow) {
    setRegistering(false);
    setJustCreated(created);
    setConnectionId(String(created.connection_id));
    setProbeFailure("");
    clearError();
  }

  /** 연결 실패 사유와 요청 예외를 한 자리에 표시. */
  const failure = probeFailure || error;

  // 검증 중 닫기 미허용. 결과 표시 위치 필요.
  const handleOpenChange = (next: boolean) => {
    if (!submitting) onOpenChange(next);
  };

  return (
    <>
      {/* 등록 드로어를 열 때 닫는다. Dialog 위에 Sheet 를 겹치면 포커스 트랩이 중첩. */}
      <Dialog open={open && !registering} onOpenChange={handleOpenChange}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription>{description}</DialogDescription>
          </DialogHeader>

          {/* min-w-0 부재 시 긴 Host 가 DialogContent 그리드를 밀어 상자 밖으로 샌다. */}
          <form onSubmit={handleSubmit} className="min-w-0 space-y-4">
            <div className="space-y-2">
              <Label htmlFor={selectId}>Connection</Label>
              <Select value={connectionId} onValueChange={choose} disabled={isPending}>
                <SelectTrigger id={selectId} className="w-full">
                  <SelectValue
                    placeholder={isPending ? "불러오는 중…" : "Connection 을 선택해 주세요"}
                  />
                </SelectTrigger>
                <SelectContent>
                  {connections.map((row) => (
                    <SelectItem key={row.connection_id} value={String(row.connection_id)}>
                      <span className="flex items-center gap-2">
                        <Badge variant="outline" className={badgeOf(row.connection_type)}>
                          {labelOfType(row.connection_type)}
                        </Badge>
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
                      <Plus className="size-4" />새 Connection 생성
                    </span>
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>

            {picked ? <ConnectionInfo connection={picked} /> : null}

            {isDuplicate ? (
              <p role="alert" className="text-status-error text-xs">
                이미 추가된 Connection 입니다.
              </p>
            ) : null}
            {failure ? (
              <p role="alert" className="text-status-error text-xs">
                {failure}
              </p>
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
                  "추가"
                )}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Connection 목록 화면과 동일한 생성 폼. 닫으면 선택으로 복귀. */}
      <ConnectionCreateSheet
        fixedDirection={direction}
        open={registering}
        onClose={() => setRegistering(false)}
        onSaved={afterRegister}
      />
    </>
  );
}
