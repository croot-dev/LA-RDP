"use client";

import type { LucideIcon } from "lucide-react";

import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";

/** 라벨·설명·여백을 함께 눌러 전환할 수 있는 옵션. 키보드 포커스는 Switch 하나만 갖는다. */
export function AnalysisToggle({
  id,
  icon: Icon,
  label,
  description,
  checked,
  onCheckedChange,
}: {
  id: string;
  icon: LucideIcon;
  label: string;
  description: string;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
}) {
  return (
    <Label
      htmlFor={id}
      className="hover:bg-accent/50 has-focus-visible:bg-accent/50 flex cursor-pointer items-start gap-3 rounded-md px-3 py-4 leading-normal transition-colors"
    >
      <Icon aria-hidden="true" className="text-primary mt-0.5 size-4 shrink-0" />
      <span className="min-w-0 flex-1 space-y-1">
        <span id={`${id}-label`} className="block text-sm font-medium">
          {label}
        </span>
        <span
          id={`${id}-description`}
          className="text-muted-foreground block text-xs font-normal leading-5"
        >
          {description}
        </span>
      </span>
      <Switch
        id={id}
        aria-labelledby={`${id}-label`}
        aria-describedby={`${id}-description`}
        checked={checked}
        onCheckedChange={onCheckedChange}
        className="mt-0.5"
      />
    </Label>
  );
}
