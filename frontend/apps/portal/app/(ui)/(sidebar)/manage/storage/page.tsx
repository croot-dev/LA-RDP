import { ListPageContainer } from "@/components/ardp/list-page-container";

import { StorageBrowser } from "./storage-browser";

export default function StoragePage() {
  return (
    <ListPageContainer
      title="Storage"
      description="저장된 폴더를 탐색하고 하위 파일을 ZIP으로 다운로드합니다."
      path={[{ label: "Storage" }]}
    >
      <StorageBrowser />
    </ListPageContainer>
  );
}
