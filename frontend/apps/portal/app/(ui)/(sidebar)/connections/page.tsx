import { ListPageContainer } from "@/components/ardp/list-page-container";

import { ConnectionTable } from "./_components/connection-table";

export const dynamic = "force-dynamic";

export default function ConnectionsPage() {
  return (
    <ListPageContainer
      title="Connection 목록"
      description="고객 원천을 등록하고 관리한다. 수집할 파일을 고르는 것은 Job 생성에서 한다."
      path={[{ label: "Connection" }, { label: "Connection 목록" }]}
    >
      <ConnectionTable />
    </ListPageContainer>
  );
}
