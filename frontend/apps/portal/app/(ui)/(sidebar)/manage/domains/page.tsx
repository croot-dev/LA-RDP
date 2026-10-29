import { ListPageContainer } from "@/components/ardp/list-page-container";
import { DomainTable } from "./_components/domain-table";

export const dynamic = "force-dynamic";

export default function GovernanceDomainsPage() {
  return (
    <ListPageContainer
      title="도메인 관리"
      description="용어와 규칙이 쓰는 도메인 코드표(산업 · 기술 · 기능 분류)를 조회한다."
      path={[{ label: "Governance" }, { label: "도메인 관리" }]}
    >
      <DomainTable />
    </ListPageContainer>
  );
}
