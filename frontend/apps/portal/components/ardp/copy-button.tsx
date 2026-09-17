"use client";

import { Check, Copy } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { cn } from "@/lib/utils";

/** 복사 완료 표시를 유지하는 시간(ms). */
const FEEDBACK_DURATION = 1500;

/** {@link CopyButton} 의 props. */
export interface CopyButtonProps {
  /** 클립보드에 넣을 값. */
  value: string;
  /** 스크린리더용 대상 이름. `Host` 처럼 값이 무엇인지 알리는 라벨. */
  label: string;
  className?: string;
}

/**
 * 값 옆에 붙는 클립보드 복사 버튼.
 *
 * @remarks
 * 비보안 컨텍스트나 권한 거부로 `navigator.clipboard` 사용 불가 시 토스트로 실패를 알림.
 * 값 자체는 화면에 그대로 있으므로 실패해도 손으로 선택 가능.
 */
export function CopyButton({ value, label, className }: CopyButtonProps) {
  const [copied, setCopied] = useState(false);
  const { toast } = useToast();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  const copy = () => {
    navigator.clipboard.writeText(value).then(
      () => {
        setCopied(true);
        if (timer.current) clearTimeout(timer.current);
        timer.current = setTimeout(() => setCopied(false), FEEDBACK_DURATION);
      },
      () => toast({ type: "error", title: "복사하지 못했습니다.", description: value }),
    );
  };

  return (
    <button
      type="button"
      onClick={copy}
      aria-label={`${label} 복사`}
      className={cn(
        "text-muted-foreground hover:text-foreground hover:bg-muted focus-visible:ring-ring shrink-0 rounded p-0.5 opacity-0 transition focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 group-hover/copy:opacity-100",
        copied && "text-status-success opacity-100",
        className,
      )}
    >
      {copied ? (
        <Check className="size-3.5" aria-hidden="true" />
      ) : (
        <Copy className="size-3.5" aria-hidden="true" />
      )}
      <span className="sr-only" aria-live="polite">
        {copied ? "복사됨" : ""}
      </span>
    </button>
  );
}
