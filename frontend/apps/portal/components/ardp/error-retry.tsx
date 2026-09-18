"use client";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** {@link ErrorRetry} 의 props. */
export interface ErrorRetryProps {
  /** 표시할 실패 사유. `lib/api` 가 던진 문구를 그대로 넘긴다 */
  message: string;
  onRetry: () => void;
  /**
   * `block` 은 영역을 대신하는 상자, `inline` 은 다른 내용 위에 얹는 한 줄.
   *
   * @defaultValue `"block"`
   */
  variant?: "block" | "inline";
  className?: string;
}

/**
 * 조회 실패와 다시 시도 버튼.
 *
 * @remarks
 * 화면마다 따로 만들면 같은 실패가 색도 크기도 다르게 나온다. 실제로 Job 상세 한 곳에서
 * 네 가지 모양이 나왔다.
 */
export function ErrorRetry({ message, onRetry, variant = "block", className }: ErrorRetryProps) {
  return (
    <div
      role="alert"
      className={cn(
        "text-status-error",
        variant === "block"
          ? "border-status-error-border bg-status-error-subtle flex flex-col items-start gap-2 rounded-lg border p-4 text-sm"
          : "flex items-baseline gap-1 text-xs",
        className,
      )}
    >
      <span className="min-w-0 break-words">{message}</span>
      <Button
        type="button"
        variant={variant === "block" ? "outline" : "link"}
        size={variant === "block" ? "sm" : "xs"}
        onClick={onRetry}
      >
        다시 시도
      </Button>
    </div>
  );
}
