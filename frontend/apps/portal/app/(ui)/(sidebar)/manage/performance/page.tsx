import { Suspense } from "react";

import { BrandLoading } from "@/components/ardp/brand-loading";

import { JobList } from "./job-list";

export default function PerformancePage() {
  return (
    <Suspense fallback={<BrandLoading variant="page" delayed />}>
      <JobList />
    </Suspense>
  );
}
