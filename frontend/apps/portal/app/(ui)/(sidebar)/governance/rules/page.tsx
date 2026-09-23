import { ListPageContainer } from "@/components/ardp/list-page-container";
import { RuleList } from "./_components/rule-list";

export default function RulesPage() {
  return (
    <ListPageContainer title="규칙 관리" path={[{ label: "Governance" }, { label: "규칙 관리" }]}>
      <RuleList />
    </ListPageContainer>
  );
}
