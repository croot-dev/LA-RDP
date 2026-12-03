import { ListPageContainer } from "@/components/ardp/list-page-container";
import { RuleList } from "./_components/rule-list";

export default function RulesPage() {
  return (
    <ListPageContainer
      title="규칙 관리"
      description="용어와 표현에 적용할 규칙을 등록하고 관리합니다."
      path={[{ label: "Governance" }, { label: "규칙 관리" }]}
    >
      <RuleList />
    </ListPageContainer>
  );
}
