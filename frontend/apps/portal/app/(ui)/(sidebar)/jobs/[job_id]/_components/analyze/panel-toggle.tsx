import { PanelLeftClose, PanelLeftOpen, PanelRightClose, PanelRightOpen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import styles from "./workspace/analysis.module.css";

interface Props {
  side: "left" | "right";
  open: boolean;
  onToggle: () => void;
}

const LABELS = { left: "대상 문서", right: "Inspector" };
const ICONS = {
  left: { open: PanelLeftClose, closed: PanelLeftOpen },
  right: { open: PanelRightClose, closed: PanelRightOpen },
};

export function PanelToggle({ side, open, onToggle }: Props) {
  const Icon = ICONS[side][open ? "open" : "closed"];
  const label = `${LABELS[side]} ${open ? "접기" : "펼치기"}`;
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-sm"
      aria-label={label}
      title={label}
      aria-expanded={open}
      onClick={onToggle}
    >
      <Icon />
    </Button>
  );
}

export function CollapsedPanel({ side, onOpen }: { side: Props["side"]; onOpen: () => void }) {
  return (
    <aside
      aria-label={`${LABELS[side]} 접힘`}
      className={cn("bg-card w-10 shrink-0", side === "left" ? "border-r" : "border-l")}
    >
      <div className={cn(styles.panelHeader, "justify-center px-0")}>
        <PanelToggle side={side} open={false} onToggle={onOpen} />
      </div>
    </aside>
  );
}
