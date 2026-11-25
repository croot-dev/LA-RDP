import { Suspense } from "react";

import { BrandLoading } from "@/components/ardp/brand-loading";

import { PerformanceDashboard } from "../performance-comparison";

export default function PerformanceChartPage() {
  return (
    <Suspense fallback={<BrandLoading variant="page" delayed />}>
      <PerformanceDashboard chartPage />
    </Suspense>
  );
}
