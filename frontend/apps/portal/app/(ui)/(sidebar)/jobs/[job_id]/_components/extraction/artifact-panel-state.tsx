"use client";

import type { ReactNode } from "react";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Skeleton } from "@/components/ui/skeleton";
import { ArtifactError } from "@/lib/api/artifacts";

export interface ArtifactState {
  isPending: boolean;
  isError: boolean;
  error: Error | null;
  refetch: () => Promise<unknown>;
}

export function ArtifactPanelState({
  query,
  optional = false,
  children,
}: {
  query: ArtifactState;
  optional?: boolean;
  children: ReactNode;
}) {
  if (query.isPending)
    return (
      <div role="status" className="space-y-3 p-4">
        <p className="text-muted-foreground text-xs">산출물을 불러오는 중입니다.</p>
        <Skeleton className="h-32 w-full" />
      </div>
    );
  if (query.isError) {
    if (optional && query.error instanceof ArtifactError && query.error.missing) {
      return (
        <p className="text-muted-foreground p-4 text-sm">
          이 실행에는 MD 산출물이 없습니다. Blocks에서 추출 내용을 확인해 주세요.
        </p>
      );
    }
    return (
      <div className="p-4">
        <ErrorRetry
          message={query.error?.message ?? "산출물 조회 실패"}
          onRetry={() => void query.refetch()}
        />
      </div>
    );
  }
  return children;
}
