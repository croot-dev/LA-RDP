import { knowledgeEmbeddingModel, knowledgeOutputUri } from "@/lib/api/client";

import { KnowledgeWorkspace } from "./workspace";

export const dynamic = "force-dynamic";

export default function KnowledgePage() {
  const embeddingModel = knowledgeEmbeddingModel();
  const outputUri = knowledgeOutputUri();

  return <KnowledgeWorkspace outputUri={outputUri} embeddingModel={embeddingModel} />;
}
