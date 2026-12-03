import { Suspense } from "react";

import { BrandLoading } from "@/components/ardp/brand-loading";

import { DocumentCompare } from "../document-compare";

export default function PerformanceComparePage() {
  return (
    <Suspense fallback={<BrandLoading variant="page" delayed />}>
      <DocumentCompare />
    </Suspense>
  );
}
