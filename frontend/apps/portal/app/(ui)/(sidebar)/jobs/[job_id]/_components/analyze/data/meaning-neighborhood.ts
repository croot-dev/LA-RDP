import { isMeaning, type MeaningItem } from "./types";

/** 방향은 원래 관계에 남기고, 탐색 거리는 들어오고 나가는 연결을 모두 센다. */
export function meaningNeighborhood(
  selected: MeaningItem,
  items: MeaningItem[],
  depth: number,
  hiddenTypes: string[] = [],
) {
  const index = new Map(
    items
      .filter(
        (item) =>
          item.docId === selected.docId &&
          isMeaning(item) &&
          (item.id === selected.id || !hiddenTypes.includes(item.type)),
      )
      .map((item) => [item.id, item]),
  );
  const adjacent = new Map<string, Set<string>>();
  for (const item of index.values()) {
    for (const relation of item.relations) {
      if (
        relation.targetType !== "item" ||
        relation.targetId === item.id ||
        !index.has(relation.targetId)
      )
        continue;
      for (const [source, target] of [
        [item.id, relation.targetId],
        [relation.targetId, item.id],
      ]) {
        if (!adjacent.has(source)) adjacent.set(source, new Set());
        adjacent.get(source)!.add(target);
      }
    }
  }
  const distances = new Map<string, number>([[selected.id, 0]]);
  const parents = new Map<string, string>();
  const queue = [selected.id];
  for (let offset = 0; offset < queue.length; offset++) {
    const source = queue[offset],
      distance = distances.get(source)!;
    if (distance >= depth) continue;
    for (const target of adjacent.get(source) ?? []) {
      if (distances.has(target)) continue;
      distances.set(target, distance + 1);
      parents.set(target, source);
      queue.push(target);
    }
  }
  return { distances, parents };
}
