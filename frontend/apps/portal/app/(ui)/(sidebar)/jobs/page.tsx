import Link from "next/link";

import { ListPageContainer } from "@/components/ardp/list-page-container";
import { Button } from "@/components/ui/button";

import { JobList } from "./_components/job-list";

export const dynamic = "force-dynamic";

export default function JobsPage() {
  return (
    <ListPageContainer
      title="Job 목록"
      description="파일이 Pipeline을 통과하는 현황과 지금 필요한 조치를 확인합니다."
      path={[{ label: "Job 관리" }, { label: "Job 목록" }]}
      actions={
        <Button asChild>
          <Link href="/jobs/new">+ Job 생성</Link>
        </Button>
      }
    >
      <JobList />
    </ListPageContainer>
  );
}
