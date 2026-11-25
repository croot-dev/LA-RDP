import { Suspense } from "react";

import { BrandLoading } from "@/components/ardp/brand-loading";

import { PerformanceDashboard } from "./performance-comparison";

export default function PerformancePage() {
  return (
    <Suspense fallback={<BrandLoading variant="page" delayed />}>
      <PerformanceDashboard />
    </Suspense>
  );
}
