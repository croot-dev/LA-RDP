import { Suspense } from "react";

import { BrandLoading } from "@/components/ardp/brand-loading";

import { JobAnalysis } from "../job-analysis";

export default function PerformanceChartPage() {
  return (
    <Suspense fallback={<BrandLoading variant="page" delayed />}>
      <JobAnalysis />
    </Suspense>
  );
}
