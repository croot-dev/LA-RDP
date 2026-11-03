"use client";

import { ChevronRight } from "lucide-react";
import { itemTypeColor, itemTypeLabel, type MeaningItem } from "../data/types";

export function MeaningRows({
  items,
  onSelect,
}: {
  items: MeaningItem[];
  onSelect: (id: string) => void;
}) {
  return (
    <ul className="divide-y">
      {items.map((item) => (
        <li key={item.id}>
          <button
            className="hover:bg-muted/50 flex w-full items-start gap-2 rounded px-1 py-2.5 text-left"
            onClick={() => onSelect(item.id)}
          >
            <span
              className="mt-1.5 size-1.5 shrink-0 rounded-full"
              style={{ backgroundColor: itemTypeColor(item.type) }}
            />
            <span className="min-w-0 flex-1">
              <span className="text-muted-foreground text-[10px]">{itemTypeLabel(item.type)}</span>
              <span className="mt-0.5 line-clamp-2 break-words text-xs leading-5">{item.text}</span>
            </span>
            <ChevronRight className="text-muted-foreground mt-1 size-3 shrink-0" />
          </button>
        </li>
      ))}
    </ul>
  );
}
