import { StepProgress } from "@/components/ardp/step-progress";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { SourceStep } from "@/features/jobs/source-step";
import { ardpTypography } from "@/lib/ardp-design-tokens";

export const dynamic = "force-dynamic";

// 마법사의 단계. ②③ 은 담당 컴포넌트(외주 파싱·임베딩, Destination)가 붙을 때 열린다.
//
// 지금 못 하는 것을 «누를 수 있게» 두지 않는다. 눌러서 아무 일도 안 일어나면
// 고객은 자기가 잘못한 줄 알고, 그 상태로 지원 문의가 온다.
const STEPS = [
  { id: "source", label: "Source 설정", state: "current" },
  { id: "options", label: "분석 옵션", description: "준비 중", state: "waiting" },
  { id: "destination", label: "Destination 설정", description: "준비 중", state: "waiting" },
] as const;

export default function NewJobPage() {
  return (
    <>
      <h1 className={ardpTypography.pageTitle}>Job 생성</h1>

      <Card>
        <CardContent className="px-8 py-7">
          <StepProgress steps={[...STEPS]} />
        </CardContent>
      </Card>

      <SourceStep />

      <Card>
        <CardHeader>
          <CardTitle>다음 단계</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">
            분석 옵션과 Destination 설정은 담당 컴포넌트가 붙을 때 열린다. 지금은 확정한 목록이 수집
            대상이 되고, 수집은 오케스트레이터가 파일 단위로 요청한다.
          </p>
        </CardContent>
      </Card>
    </>
  );
}
