"use client";

import type { HTMLAttributes, ReactNode } from "react";
import { statusBadgeVariants, type StatusBadgeProps } from "@/components/ardp/status-badge";
import { cn } from "@/lib/utils";
import styles from "./document.module.css";

export const documentListClassName = styles.list;

/** 원본과 결과의 본문 크기·줄 간격·표/코드 표시를 동일하게 유지한다. */
export const documentTextClassName = styles.text;
export const documentMarkdownClassName = styles.markdown;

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
  header?: ReactNode;
  actions?: ReactNode;
  onSelectItem?: () => void;
}) {
  return (
    <div
      {...props}
      role={onSelectItem ? "group" : props.role}
      tabIndex={onSelectItem ? 0 : props.tabIndex}
      data-selected={selected}
      data-has-header={header != null}
      data-selectable={Boolean(onSelectItem)}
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
      className={cn(styles.item, className)}
    >
      {header != null && <div className={styles.identifier}>{header}</div>}
      <div className={styles.body}>{children}</div>
      {actions && <div className={styles.actions}>{actions}</div>}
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
        "h-auto min-h-3 min-w-0 max-w-full shrink rounded px-1.5 py-1",
        "text-left font-mono text-[11px]",
        "focus-visible:ring-ring cursor-pointer outline-none hover:brightness-95 focus-visible:ring-2",
      )}
    >
      <span className="whitespace-normal break-all leading-none">{label}</span>
    </button>
  );
}

export function DocumentText({ children }: { children: ReactNode }) {
  return <span className={cn("block", documentTextClassName)}>{children}</span>;
}
