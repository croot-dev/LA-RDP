"use client";

import type { ReactNode } from "react";

import {
  detailGrid,
  DetailRow,
  groupLabel,
  hostPortOf,
  JsonBlock,
} from "@/components/ardp/connection-detail";
import type { ConnectionRow } from "@/lib/api/connections";
import { useConnectionTypeLabel } from "@/lib/queries/connection-types";
import { cn } from "@/lib/utils";

/** {@link ConnectionInfo} 의 props. */
export interface ConnectionInfoProps {
  connection: ConnectionRow;
  /** 이름 옆에 붙일 것. 연결 확인 배지 등 */
  badge?: ReactNode;
  /** `config` 원문의 최대 높이 등 */
  jsonClassName?: string;
  className?: string;
}

/**
 * 고른 Connection 의 접속 정보.
 *
 * @remarks
 * Host 는 펴서 보이고 나머지 `config` 는 원문 그대로 아래에 붙인다. 키가 유형마다 달라
 * 전부 펴면 유형이 늘 때마다 이 화면을 고쳐야 한다.
 *
 * Source 추가 대화상자 · Destination 설정 · 등록 확인이 같은 것을 쓴다.
 */
export function ConnectionInfo({
  connection,
  badge,
  jsonClassName,
  className,
}: ConnectionInfoProps) {
  const labelOfType = useConnectionTypeLabel();
  const hostPort = hostPortOf(connection.config);

  return (
    <section
      className={cn("min-w-0 space-y-3 overflow-hidden rounded-lg border p-4", className)}
      aria-label="Connection 접속 정보"
    >
      <header className="min-w-0 space-y-1.5">
        <h3 className="break-words text-sm font-medium">{connection.name}</h3>
        {badge}
      </header>

      <dl className={cn(detailGrid, "border-t pt-3")}>
        <DetailRow label="유형" value={labelOfType(connection.connection_type)} />
        <DetailRow label="Host" value={hostPort || "—"} copyable={Boolean(hostPort)} />
      </dl>

      <div className="space-y-1.5 border-t pt-3">
        <h4 className={groupLabel}>상세 설정</h4>
        <JsonBlock
          label={`${connection.name} 상세 설정`}
          value={connection.config}
          className={jsonClassName}
        />
      </div>
    </section>
  );
}
