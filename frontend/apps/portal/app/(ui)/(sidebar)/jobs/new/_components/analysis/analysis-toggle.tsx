"use client";

import type { LucideIcon } from "lucide-react";

import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";

/** 라벨·설명·여백을 함께 눌러 전환할 수 있는 옵션. 키보드 포커스는 Switch 하나만 갖는다. */
export function AnalysisToggle({
  id,
  icon: Icon,
  label,
  description,
  checked,
  disabled = false,
  onCheckedChange,
}: {
  id: string;
  icon: LucideIcon;
  label: string;
  description?: string;
  checked: boolean;
  disabled?: boolean;
  onCheckedChange: (checked: boolean) => void;
}) {
  return (
    <Label
      htmlFor={id}
      className={cn(
        "flex items-center gap-3 rounded-lg border p-4 leading-normal transition-colors",
        disabled
          ? "bg-muted/30 cursor-not-allowed opacity-50"
          : "hover:bg-accent/50 has-focus-visible:bg-accent/50 cursor-pointer",
        checked && !disabled && "border-primary/30 bg-primary/5",
      )}
    >
      <Icon aria-hidden="true" className="text-primary mt-0.5 size-4 shrink-0" />
      <span className="min-w-0 flex-1 space-y-1">
        <span id={`${id}-label`} className="block text-sm font-medium">
          {label}
        </span>
        {description && (
          <span
            id={`${id}-description`}
            className="text-muted-foreground block text-xs font-normal leading-5"
          >
            {description}
          </span>
        )}
      </span>
      <Switch
        id={id}
        aria-labelledby={`${id}-label`}
        aria-describedby={description ? `${id}-description` : undefined}
        disabled={disabled}
        checked={checked}
        onCheckedChange={onCheckedChange}
        className="mt-0.5"
      />
    </Label>
  );
}
