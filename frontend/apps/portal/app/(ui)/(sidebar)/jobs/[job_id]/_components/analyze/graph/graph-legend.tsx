import { Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { itemTypeColor, type MeaningGroup } from "../data/types";

interface Props {
  groups: MeaningGroup[];
  hiddenTypes: string[];
  onToggleType: (type: string) => void;
}
export function GraphLegend({ groups, hiddenTypes, onToggleType }: Props) {
  if (!groups.length) return null;
  return (
    <div
      role="group"
      aria-label="의미 항목 범례"
      className="text-muted-foreground pointer-events-none absolute inset-x-3 top-3 z-20 flex flex-wrap justify-end gap-1.5"
    >
      {groups.map((group) => {
        const visible = !hiddenTypes.includes(group.type),
          color = itemTypeColor(group.type);
        return (
          <Button
            key={group.type}
            type="button"
            variant="outline"
            size="sm"
            aria-label={`${group.label} 표시`}
            aria-pressed={visible}
            title={`${group.label} ${visible ? "숨기기" : "표시하기"} · 전체 ${group.total.toLocaleString()}개`}
            className={cn(
              "pointer-events-auto flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-[11px] shadow-none backdrop-blur-sm",
              !visible && "text-muted-foreground border-dashed",
            )}
            style={
              visible ? { borderColor: `${color}60`, backgroundColor: `${color}18` } : undefined
            }
            onClick={() => onToggleType(group.type)}
          >
            <span
              aria-hidden="true"
              className="size-2 shrink-0 rounded-full"
              style={{ backgroundColor: color, opacity: visible ? 1 : 0.35 }}
            />
            {group.label}
            <span className="tabular-nums opacity-65">{group.total.toLocaleString()}</span>
            <Check aria-hidden="true" className={cn("size-3", !visible && "invisible")} />
          </Button>
        );
      })}
      {hiddenTypes.length > 0 && (
        <Button
          variant="ghost"
          size="xs"
          className="pointer-events-auto h-7 text-[11px]"
          onClick={() => hiddenTypes.forEach(onToggleType)}
        >
          모두 표시
        </Button>
      )}
    </div>
  );
}
