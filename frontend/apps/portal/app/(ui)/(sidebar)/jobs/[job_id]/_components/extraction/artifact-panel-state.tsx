"use client";

import { RotateCw, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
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
    const status = query.error instanceof ArtifactError ? query.error.status : null;
    return (
      <div
        role="alert"
        className="flex h-full min-h-64 flex-col items-center justify-center gap-4 p-6 text-center"
      >
        <div className="bg-status-error-subtle text-status-error flex size-11 items-center justify-center rounded-full">
          <TriangleAlert className="size-5" aria-hidden />
        </div>
        <div className="max-w-md space-y-1.5">
          <p className="text-sm font-semibold">산출물을 불러오지 못했습니다</p>
          <p className="text-muted-foreground break-words text-xs leading-relaxed">
            {query.error?.message ?? "알 수 없는 오류가 발생했습니다."}
          </p>
          {status ? (
            <p className="text-muted-foreground/80 font-mono text-[11px]">HTTP {status}</p>
          ) : null}
        </div>
        <Button type="button" variant="outline" size="sm" onClick={() => void query.refetch()}>
          <RotateCw />
          다시 시도
        </Button>
      </div>
    );
  }
  return children;
}
