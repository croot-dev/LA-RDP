import { ListPageContainer } from "@/components/ardp/list-page-container";

import { ConnectionTable } from "./_components/connection-table";
import { ConnectionCreateButton } from "./_components/create-button";

export const dynamic = "force-dynamic";

export default function ConnectionsPage() {
  return (
    <ListPageContainer
      title="Connection 목록"
      description="Source와 Destination에 사용할 연결을 관리합니다."
      path={[{ label: "Connection" }, { label: "Connection 목록" }]}
      actions={<ConnectionCreateButton />}
    >
      <ConnectionTable />
    </ListPageContainer>
  );
}
