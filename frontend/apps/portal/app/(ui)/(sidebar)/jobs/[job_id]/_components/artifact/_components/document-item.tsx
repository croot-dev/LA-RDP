"use client";

import type { HTMLAttributes, ReactNode } from "react";
import { statusBadgeVariants, type StatusBadgeProps } from "@/components/ardp/status-badge";
import { cn } from "@/lib/utils";

export const documentListClassName = "space-y-0.5 p-3";

/** 추출 블록과 의미분석 섹션의 공통 문서 행. */
export function DocumentItem({
  selected,
  header,
  actions,
  children,
  className,
  onSelectItem,
  ...props
}: HTMLAttributes<HTMLDivElement> & {
  selected: boolean;
  header: ReactNode;
  actions?: ReactNode;
  onSelectItem?: () => void;
}) {
  return (
    <div
      {...props}
      role={onSelectItem ? "group" : props.role}
      tabIndex={onSelectItem ? 0 : props.tabIndex}
      onClick={(event) => {
        props.onClick?.(event);
        if (!onSelectItem || event.defaultPrevented) return;
        const target = event.target as HTMLElement;
        if (!event.currentTarget.contains(target)) return;
        const control = target.closest(
          'button, a, input, textarea, select, summary, [role="button"], [role="dialog"], [contenteditable="true"], [data-document-interactive]',
        );
        if (control && control !== event.currentTarget && event.currentTarget.contains(control))
          return;
        onSelectItem();
      }}
      onKeyDown={(event) => {
        props.onKeyDown?.(event);
        if (!onSelectItem || event.defaultPrevented || event.target !== event.currentTarget) return;
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onSelectItem();
        }
      }}
      className={cn(
        "hover:bg-muted/80 mb-2 grid grid-cols-[minmax(0,1fr)_auto] items-start rounded-md border border-transparent px-1 py-1 text-sm leading-6",
        selected && "bg-primary/7",
        onSelectItem && "focus-visible:ring-ring cursor-pointer outline-none focus-visible:ring-2",
        className,
      )}
    >
      <div className="flex min-w-0 flex-wrap items-center gap-2">{header}</div>
      {actions && <div className="flex items-center gap-0.5">{actions}</div>}
      <div className="col-span-2 min-w-0 space-y-2">{children}</div>
    </div>
  );
}

/** 식별자와 선택 동작을 한 버튼으로 제공한다. 상태의 의미는 화면에서 결정한다. */
export function DocumentLabel({
  label,
  tone,
  selected,
  onSelect,
  ariaLabel,
  title,
}: {
  label: string;
  tone: StatusBadgeProps["tone"];
  selected: boolean;
  onSelect: () => void;
  ariaLabel: string;
  title?: string;
}) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      aria-label={ariaLabel}
      title={title}
      onClick={onSelect}
      className={cn(
        statusBadgeVariants({ tone, emphasis: "subtle" }),
        "focus-visible:ring-ring h-auto min-h-5 min-w-0 max-w-full shrink cursor-pointer rounded-md px-2 py-1 text-left font-mono outline-none hover:brightness-95 focus-visible:ring-2",
      )}
    >
      <span className="whitespace-normal break-all">{label}</span>
    </button>
  );
}

export function DocumentText({ children }: { children: ReactNode }) {
  return <span className="block whitespace-pre-wrap break-words leading-6">{children}</span>;
}
