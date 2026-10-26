import { CreatePageContainer } from "@/components/ardp/create-page-container";
import { JobWizard } from "./_components/job-wizard";

export const dynamic = "force-dynamic";

export default function JobsNewPage() {
  return (
    <CreatePageContainer
      title="작업 생성"
      description="수집할 파일, 분석 옵션과 산출물을 저장할 위치를 설정합니다."
      path={[{ label: "Project" }, { label: "작업 목록", href: "/jobs" }, { label: "작업 생성" }]}
    >
      <JobWizard />
    </CreatePageContainer>
  );
}
