import { Suspense } from "react";

import { BrandLoading } from "@/components/ardp/brand-loading";
import { PageHeader } from "@/components/ardp/page-header";

import { RelationExplorer } from "./_components/relation-explorer";

export default function RelationsPage() {
  return (
    <>
      <PageHeader
        title="관계 탐색"
        description="도메인별 표준용어와 변형표현, 적용 규칙을 연결해 관계를 확인합니다."
        path={[{ label: "Governance" }, { label: "관계 탐색" }]}
      />
      <Suspense fallback={<BrandLoading variant="page" delayed />}>
        <RelationExplorer />
      </Suspense>
    </>
  );
}
