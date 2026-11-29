import { Suspense } from "react";

import { BrandLoading } from "@/components/ardp/brand-loading";

import { JobCompare } from "../job-compare";

export default function PerformanceJobComparePage() {
  return (
    <Suspense fallback={<BrandLoading variant="page" delayed />}>
      <JobCompare />
    </Suspense>
  );
}
