"use client";

import { ChevronDown } from "lucide-react";
import { useId, type ReactNode } from "react";
import { cn } from "@/lib/utils";

/** Keep hidden content mounted so folding never discards an in-progress block edit. */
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
          className="bg-primary/5 hover:bg-primary/10 focus-visible:ring-ring flex w-full items-center gap-2 px-3 py-2.5 text-left text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset"
        >
          <ChevronDown
            aria-hidden="true"
            className={cn("size-4 shrink-0", collapsed && "-rotate-90")}
          />
          <span className="min-w-0 flex-1 break-words font-medium">{title}</span>
          {metadata && <span className="shrink-0 text-xs">{metadata}</span>}
        </button>
      </h4>
      <div id={contentId} hidden={collapsed} className={contentClassName}>
        {children}
      </div>
    </section>
  );
}
