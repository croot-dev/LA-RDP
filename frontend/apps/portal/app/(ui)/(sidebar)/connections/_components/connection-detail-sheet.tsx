"use client";

import { LoaderCircle, RefreshCw } from "lucide-react";
import { useEffect } from "react";

import { groupLabel, JsonBlock } from "@/components/ardp/connection-detail";
import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { ReadField } from "@/components/ardp/field";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { messageOf } from "@/hooks/use-form-submit";
import type { ConnectionRow } from "@/lib/api/connections";
import { connectionUriOf } from "@/lib/connection-uri";
import { formatWhen } from "@/lib/format";
import { useConnectionTypeLabel } from "@/lib/queries/connection-types";
import { useRetestConnection } from "@/lib/queries/connections";

import { ConnectionDirectionLabel } from "./connection-direction";
import { statusView } from "./connection-ui";

/** {@link ConnectionDetailSheet} 의 props. */
export interface ConnectionDetailSheetProps {
  /** 볼 대상. `null` 이면 닫힌 상태 */
  row: ConnectionRow | null;
  onClose: () => void;
}

/** 라벨·값 두 칸. 값이 길어도 눌리지 않도록 값 칸만 늘린다. */
const grid = "grid grid-cols-[5.5rem_minmax(0,1fr)] items-baseline gap-x-3 gap-y-2.5 text-sm";

/**
 * Connection 상세.
 *
 * @remarks
 * 읽기 전용이다. 등록한 Connection 은 고치지 않고, 바꿀 것이 있으면 지우고 다시 만든다.
 * `config` 는 키가 유형마다 달라 전부 펴지 않고 원문 그대로 붙인다 — 유형이 늘 때마다
 * 이 화면을 고치지 않기 위함.
 */
export function ConnectionDetailSheet({ row, onClose }: ConnectionDetailSheetProps) {
  const labelOfType = useConnectionTypeLabel();
  const retest = useRetestConnection();

  // 다른 Connection 을 열면 앞서 확인한 결과를 버린다. 남겨 두면 그 결과가 새 대상의
  // 것으로 읽힌다.
  const { reset } = retest;
  useEffect(() => reset(), [row?.connection_id, reset]);

  // 결과를 화면이 따로 들지 않는다. 서버가 커넥션에 기록하고, 무효화한 목록이 그것을
  // 실어 온다. 여기서 `connected` 로 다시 판정하면 느림의 기준(`warn_latency_ms`)이
  // 서버 설정이라 서버와 어긋난다.
  const status = row ? statusView(row.status) : null;

  return (
    <DetailPageContainer
      open={row !== null}
      onClose={onClose}
      title={row?.name ?? "Connection 상세"}
      description="등록된 접속 정보입니다. 바꾸려면 삭제한 뒤 다시 만들어 주세요."
      footer={
        <Button type="button" variant="outline" onClick={onClose}>
          닫기
        </Button>
      }
    >
      {row && status ? (
        <div className="min-w-0 space-y-5">
          <section className="space-y-2.5">
            <h3 className={groupLabel}>기본 정보</h3>
            <dl className={grid}>
              <ReadField label="용도">
                <ConnectionDirectionLabel value={row.direction_type} />
              </ReadField>
              <ReadField label="유형">{labelOfType(row.connection_type)}</ReadField>
              <ReadField label="접속 주소">
                <span className="break-all font-mono text-xs">
                  {connectionUriOf(row, { withScheme: true })}
                </span>
              </ReadField>
              <ReadField label="설명">{row.description}</ReadField>
            </dl>
          </section>

          <section className="space-y-2.5 border-t pt-5">
            <div className="flex items-center justify-between gap-4">
              <h3 className={groupLabel}>연결 상태</h3>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="shrink-0"
                disabled={retest.isPending}
                onClick={() => retest.mutate(row.connection_id)}
              >
                {retest.isPending ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
                {retest.isPending ? "확인 중…" : "다시 확인"}
              </Button>
            </div>
            <dl className={grid}>
              <ReadField label="상태">
                <StatusBadge tone={status.tone}>{status.label}</StatusBadge>
              </ReadField>
              <ReadField label="확인 시각">
                {row.last_tested_at ? formatWhen(row.last_tested_at, { seconds: true }) : null}
              </ReadField>
              <ReadField label="응답 시간">
                {row.last_latency_ms === null ? null : `${row.last_latency_ms.toLocaleString()}ms`}
              </ReadField>
              {row.last_error ? (
                <ReadField label="실패 사유">
                  <span className="text-status-error break-words">{row.last_error}</span>
                </ReadField>
              ) : null}
            </dl>
            {retest.isError ? (
              <p role="alert" className="text-destructive text-sm">
                {messageOf(retest.error)}
              </p>
            ) : null}
          </section>

          <section className="space-y-2.5 border-t pt-5">
            <h3 className={groupLabel}>접속 설정</h3>
            <JsonBlock label={`${row.name} 접속 설정`} value={row.config} className="max-h-80" />
          </section>

          <section className="space-y-2.5 border-t pt-5">
            <h3 className={groupLabel}>등록 정보</h3>
            <dl className={grid}>
              <ReadField label="생성">{formatWhen(row.created_at, { seconds: true })}</ReadField>
              <ReadField label="수정">{formatWhen(row.updated_at, { seconds: true })}</ReadField>
            </dl>
          </section>
        </div>
      ) : null}
    </DetailPageContainer>
  );
}
