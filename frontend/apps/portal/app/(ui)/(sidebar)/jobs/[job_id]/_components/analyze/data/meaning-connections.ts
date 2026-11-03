import { isMeaning, type MeaningItem } from "./types";

/** 실제 문서 내 연결을 따라 순서를 정한다. 분류는 순위나 경로를 바꾸지 않는다. */
export function meaningConnections(items: MeaningItem[]) {
  const meanings = [...new Map(items.filter(isMeaning).map((item) => [item.id, item])).values()];
  const index = new Map(meanings.map((item) => [item.id, item]));
  const adjacent = new Map(meanings.map((item) => [item.id, new Set<string>()]));
  for (const item of meanings) {
    for (const relation of item.relations) {
      const target = index.get(relation.targetId);
      if (
        relation.targetType !== "item" ||
        !target ||
        target.id === item.id ||
        target.docId !== item.docId
      )
        continue;
      adjacent.get(item.id)!.add(target.id);
      adjacent.get(target.id)!.add(item.id);
    }
  }
  const ranked = [...meanings].sort((a, b) => adjacent.get(b.id)!.size - adjacent.get(a.id)!.size);
  const rank = new Map(ranked.map((item, index) => [item.id, index]));
  const visited = new Set<string>();
  const parents = new Map<string, string>();
  const roots: string[] = [];
  const connected: MeaningItem[] = [];
  for (const seed of ranked) {
    if (visited.has(seed.id) || !adjacent.get(seed.id)!.size) continue;
    roots.push(seed.id);
    visited.add(seed.id);
    const queue = [seed.id];
    for (let offset = 0; offset < queue.length; offset++) {
      const id = queue[offset];
      connected.push(index.get(id)!);
      const neighbors = [...adjacent.get(id)!].sort((a, b) => rank.get(a)! - rank.get(b)!);
      for (const neighbor of neighbors) {
        if (visited.has(neighbor)) continue;
        visited.add(neighbor);
        parents.set(neighbor, id);
        queue.push(neighbor);
      }
    }
  }
  const isolated = meanings.filter((item) => !adjacent.get(item.id)!.size);
  return { ordered: [...connected, ...isolated], connected, isolated, adjacent, parents, roots };
}
