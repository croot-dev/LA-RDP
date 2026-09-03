import { JobDetailView } from "./_components/job-detail-view";

export default async function JobDetailPage({
  params,
}: {
  params: Promise<{ job_id: string }>;
}) {
  const { job_id: jobId } = await params;

  return <JobDetailView jobId={jobId} />;
}
