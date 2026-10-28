import { ListPageContainer } from "@/components/ardp/list-page-container";
import { CandidateWorkspace } from "./_components/candidate-workspace";

export default function CandidatesPage() {
  return (
    <ListPageContainer
      title="후보 관리"
      description="Domain Agent가 제안한 용어·표현·규칙의 근거를 확인하고 검토 결과를 반영합니다."
      path={[{ label: "Governance" }, { label: "후보 관리" }]}
    >
      <CandidateWorkspace />
    </ListPageContainer>
  );
}
