import { ListPageContainer } from "@/components/ardp/list-page-container";
import { Button } from "@/components/ui/button";

import { TermTable } from "./_components/term-table";

export const dynamic = "force-dynamic";

export default function GovernanceTermsPage() {
  return (
    <ListPageContainer
      title="용어 관리"
      description="도메인별 표준용어와 동의어·변형표현을 등록하고 관리한다."
      path={[{ label: "Governance" }, { label: "용어 관리" }]}
      actions={<Button type="button">+ 용어 등록</Button>}
    >
      <TermTable />
    </ListPageContainer>
  );
}
