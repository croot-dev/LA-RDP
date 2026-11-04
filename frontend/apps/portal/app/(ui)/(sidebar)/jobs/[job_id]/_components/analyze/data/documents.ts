import type { AnalysisDocument } from "./types";

const indexes = new WeakMap<AnalysisDocument[], Map<string, AnalysisDocument>>();
export function documentIndex(documents: AnalysisDocument[]) {
  let index = indexes.get(documents);
  if (!index) {
    index = new Map(documents.map((document) => [document.id, document]));
    indexes.set(documents, index);
  }
  return index;
}
