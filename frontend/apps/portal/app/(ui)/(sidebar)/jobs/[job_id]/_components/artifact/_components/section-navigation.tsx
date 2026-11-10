"use client";

import { FoldVertical, List, UnfoldVertical, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

export interface SectionNavigationItem<Id extends string | number> {
  id: Id;
  title: string;
  description: ReactNode;
}

/** The portal must remain inside the artifact dialog's scroll-lock boundary. */
export function SectionNavigation<Id extends string | number>({
  items,
  selectedId,
  onSelect,
  container,
  label,
}: {
  items: readonly SectionNavigationItem<Id>[];
  selectedId: Id | null;
  onSelect: (id: Id) => void;
  container: HTMLElement | null;
  label: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button size="icon-xs" variant="outline" aria-label="섹션 목록 열기" title="섹션 목록">
          <List aria-hidden="true" />
        </Button>
      </PopoverTrigger>
      <PopoverContent
        container={container ?? undefined}
        align="start"
        side="bottom"
        sideOffset={8}
        aria-label={label}
        className="flex max-h-[min(65vh,var(--radix-popover-content-available-height))] w-80 max-w-[calc(100vw-2rem)] flex-col overflow-hidden p-0 shadow-xl"
      >
        <div className="flex shrink-0 items-center justify-between border-b px-3 py-2">
          <h4 className="text-sm font-semibold">섹션 {items.length}개</h4>
          <Button
            size="icon-xs"
            variant="ghost"
            aria-label="섹션 목록 닫기"
            onClick={() => setOpen(false)}
          >
            <X aria-hidden="true" />
          </Button>
        </div>
        <nav aria-label={label} className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-1.5">
          {items.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-current={item.id === selectedId ? "location" : undefined}
              onClick={() => {
                onSelect(item.id);
                setOpen(false);
              }}
              className={`focus-visible:ring-ring mb-1 w-full rounded-md px-2 py-2 text-left text-xs leading-5 focus-visible:outline-none focus-visible:ring-2 ${item.id === selectedId ? "bg-primary/10 text-primary" : "hover:bg-muted"}`}
            >
              <span className="line-clamp-3 font-medium">{item.title}</span>
              <span className="text-muted-foreground mt-1 block text-[11px]">
                {item.description}
              </span>
            </button>
          ))}
          {!items.length && (
            <p className="text-muted-foreground p-2 text-xs">표시할 섹션이 없습니다.</p>
          )}
        </nav>
      </PopoverContent>
    </Popover>
  );
}

export function SectionControls({
  onExpandAll,
  onCollapseAll,
}: {
  onExpandAll: () => void;
  onCollapseAll: () => void;
}) {
  return (
    <div className="flex shrink-0 items-center gap-1">
      <Button
        size="icon-xs"
        variant="ghost"
        onClick={onExpandAll}
        aria-label="모두 펼치기"
        title="모두 펼치기"
      >
        <UnfoldVertical aria-hidden="true" />
      </Button>
      <Button
        size="icon-xs"
        variant="ghost"
        onClick={onCollapseAll}
        aria-label="모두 접기"
        title="모두 접기"
      >
        <FoldVertical aria-hidden="true" />
      </Button>
    </div>
  );
}
