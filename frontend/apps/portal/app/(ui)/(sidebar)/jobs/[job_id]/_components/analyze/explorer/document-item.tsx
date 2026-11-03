import { StatusBadge } from "@/components/ardp/status-badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { documentAnalysisAvailability } from "../data/document-availability";
import type { AnalysisDocument } from "../data/types";
import styles from "./document-list.module.css";

interface Props {
  document: AnalysisDocument;
  status: ReturnType<typeof documentAnalysisAvailability>;
  selected: boolean;
  onSelect: (id: string) => void;
}

export function DocumentItem({ document, status, selected, onSelect }: Props) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          className={styles.document}
          data-selected={selected}
          aria-pressed={selected}
          onClick={() => onSelect(document.id)}
        >
          <span className={cn(styles.name, status.available !== true && "text-muted-foreground")}>
            {document.name}
          </span>
          <StatusBadge tone={status.tone} className="h-4 text-[10px]">
            {status.label}
          </StatusBadge>
        </button>
      </TooltipTrigger>
      <TooltipContent side="right" sideOffset={8} className="max-w-xs">
        <p className="break-words font-medium">{document.name}</p>
        <p className="mt-1 break-all text-[10px] opacity-75">{document.lineage.source_path}</p>
      </TooltipContent>
    </Tooltip>
  );
}
