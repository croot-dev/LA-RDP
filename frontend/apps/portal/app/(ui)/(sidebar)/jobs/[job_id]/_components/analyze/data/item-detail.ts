import { isMeaning, type AnalysisDocument, type MeaningItem } from "./types";

/** 현재 의미 실행의 실제 입력과 일치하는 추출 산출물만 근거로 연결한다. */
export function itemSourceRun(document: AnalysisDocument) {
  const input = document.semanticRun?.input_uri;
  if (!input) return null;
  const runs = document.lineage.chain.filter(
    (run) => run.stage_id === "extract" && run.status === "COMPLETED" && run.output_uri === input,
  );
  return runs.length === 1 ? runs[0] : null;
}

export function itemConnections(selected: MeaningItem, items: MeaningItem[]) {
  const meanings = items.filter((item) => item.docId === selected.docId && isMeaning(item));
  const index = new Map(meanings.map((item) => [item.id, item]));
  const connections = new Map<
    string,
    {
      item: MeaningItem;
      predicate: string;
      incoming: boolean;
    }
  >();
  if (!index.has(selected.id)) return [];
  for (const source of meanings) {
    for (const relation of source.relations) {
      if (relation.targetType !== "item" || source.id === relation.targetId) continue;
      const incoming = relation.targetId === selected.id;
      if (source.id !== selected.id && !incoming) continue;
      const target = index.get(incoming ? source.id : relation.targetId);
      if (!target) continue;
      connections.set(`${source.id}:${relation.predicate}:${relation.targetId}`, {
        item: target,
        predicate: relation.predicate,
        incoming,
      });
    }
  }
  return [...connections.values()];
}
