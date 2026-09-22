import { ListPageContainer } from "@/components/ardp/list-page-container";

import { ConnectionTable } from "./_components/connection-table";

export const dynamic = "force-dynamic";

export default function ConnectionsPage() {
  return (
    <ListPageContainer
      title="Connection 목록"
      description="Source와 Destination에 사용할 연결을 관리합니다."
      path={[{ label: "Connection 관리" }, { label: "Connection 목록" }]}
    >
      <ConnectionTable />
    </ListPageContainer>
  );
}
