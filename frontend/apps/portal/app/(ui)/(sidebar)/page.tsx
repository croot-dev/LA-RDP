import { Badge } from "@/components/ui/badge";

import { DashboardWidgets } from "./_components/dashboard-widgets";

export default function DashboardPage() {
  return (
    <>
      <div className="flex items-center justify-end gap-2 -mt-4">
        <Badge variant="secondary">오늘</Badge>
        <span className="text-muted-foreground text-sm">08월 28일 09:30 기준</span>
      </div>
      <DashboardWidgets />
    </>
  );
}
