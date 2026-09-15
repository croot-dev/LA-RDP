import { Gauge } from "lucide-react";

import { typography } from "@/lib/ui-presets";

export default function DashboardPage() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 text-center">
      <span className="bg-muted text-muted-foreground flex size-14 items-center justify-center rounded-full">
        <Gauge className="size-7" />
      </span>
      <h1 className={typography.sectionTitle}>준비 중입니다.</h1>
      <p className="text-muted-foreground text-sm">대시보드는 현재 기획 중입니다.</p>
    </div>
  );
}
