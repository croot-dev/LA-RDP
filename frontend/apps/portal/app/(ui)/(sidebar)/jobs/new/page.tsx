import { CreatePageContainer } from "@/components/ardp/create-page-container";
import { JobWizard } from "./_components/job-wizard";

export const dynamic = "force-dynamic";

export default function JobsNewPage() {
  return (
    <CreatePageContainer
      title="Job 생성"
      description="원천에서 수집할 파일을 확정합니다. 확정한 목록이 곧 수집 대상입니다."
      path={[{ label: "Job 관리" }, { label: "Job 목록", href: "/jobs" }, { label: "Job 생성" }]}
    >
      <JobWizard />
    </CreatePageContainer>
  );
}
