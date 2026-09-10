import { Suspense } from "react";

import { JobDetailView } from "./_components/job-detail-view";

export default async function JobDetailPage({
  params,
}: {
  params: Promise<{ job_id: string }>;
}) {
  const { job_id: jobId } = await params;

  // `JobDetailView` 가 `?step=` 을 읽으므로 경계가 필요하다. 없으면 빌드가 이 라우트
  // 전체를 클라이언트 렌더링으로 내린다.
  return (
    <Suspense>
      <JobDetailView jobId={jobId} />
    </Suspense>
  );
}
