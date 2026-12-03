"use client";

import { ChevronDown } from "lucide-react";
import { useId, type ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * 접고 펼 수 있는 섹션 그룹. 헤더는 한 줄 고정.
 *
 * @remarks
 * 접은 섹션의 내용도 `hidden` 으로 마운트 유지. 펼칠 때 내용 상태 보존.
 * 제목이 문자열이면 잘린 부분을 `title` 로 표시.
 */
export function DocumentSection({
  title,
  metadata,
  collapsed,
  selected,
  onToggle,
  children,
  contentClassName,
  className,
  sectionId,
}: {
  title: ReactNode;
  metadata?: ReactNode;
  collapsed: boolean;
  selected?: boolean;
  onToggle: () => void;
  children?: ReactNode;
  contentClassName?: string;
  className?: string;
  sectionId?: string;
}) {
  const contentId = useId();
  return (
    <section
      data-document-section={sectionId}
      className={cn(
        "overflow-hidden rounded-lg border",
        selected && "border-primary/40",
        className,
      )}
    >
      <h4>
        <button
          type="button"
          aria-expanded={!collapsed}
          aria-controls={contentId}
          onClick={onToggle}
          className="bg-primary/5 hover:bg-primary/10 focus-visible:ring-ring flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset"
        >
          <ChevronDown
            aria-hidden="true"
            className={cn("size-4 shrink-0", collapsed && "-rotate-90")}
          />
          <span
            className="min-w-0 flex-1 truncate font-medium"
            title={typeof title === "string" ? title : undefined}
          >
            {title}
          </span>
          {metadata && <span className="shrink-0 text-xs">{metadata}</span>}
        </button>
      </h4>
      <div id={contentId} hidden={collapsed} className={contentClassName}>
        {children}
      </div>
    </section>
  );
}
