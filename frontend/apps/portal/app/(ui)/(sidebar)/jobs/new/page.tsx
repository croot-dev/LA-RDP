import { PageHeader } from "@/components/ardp/page-header";
import { StepProgress } from "@/components/ardp/step-progress";

import { SourceStep } from "./_components/source-step";

export const dynamic = "force-dynamic";

// 2·3 단계는 담당 컴포넌트가 붙을 때 열린다.
const STEPS = [
  { id: "source", label: "Source 설정", state: "current" as const },
  // { id: "options", label: "분석 옵션", description: "준비 중", state: "waiting" as const },
  {
    id: "destination",
    label: "Destination 설정",
    description: "준비 중",
    state: "waiting" as const,
  },
];

export default function JobsNewPage() {
  return (
    <>
      <PageHeader
        title="Job 생성"
        description="원천에서 수집할 파일을 확정합니다. 확정한 목록이 곧 수집 대상입니다."
        path={[{ label: "Job" }, { label: "Job 생성" }]}
      />

      <div className="px-2 py-1">
        <StepProgress steps={STEPS} />
      </div>

      <SourceStep />
    </>
  );
}
