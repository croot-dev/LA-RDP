import { ListPageContainer } from "@/components/ardp/list-page-container";
import { knowledgeEmbeddingModel, knowledgeOutputUri } from "@/lib/api/client";

import { KnowledgeCreateButton, KnowledgeCreateProvider } from "./create-controls";
import { KnowledgeWorkspace } from "./workspace";

export const dynamic = "force-dynamic";

export default function KnowledgePage() {
  const embeddingModel = knowledgeEmbeddingModel();
  const outputUri = knowledgeOutputUri();

  return (
    <KnowledgeCreateProvider>
      <ListPageContainer
        title="지식 목록"
        description="생성된 지식과 용어를 등록하고 조회합니다."
        path={[{ label: "Governance" }, { label: "지식 목록" }]}
        actions={<KnowledgeCreateButton />}
      >
        <KnowledgeWorkspace outputUri={outputUri} embeddingModel={embeddingModel} />
      </ListPageContainer>
    </KnowledgeCreateProvider>
  );
}
