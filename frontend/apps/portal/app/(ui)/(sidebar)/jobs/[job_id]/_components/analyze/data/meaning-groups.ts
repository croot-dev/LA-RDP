import {
  isMeaning,
  ITEM_TYPE_ORDER,
  itemNodeId,
  itemTypeLabel,
  type MeaningGroup,
  type MeaningItem,
} from "./types";

const typeRank = (type: string) => {
  const index = ITEM_TYPE_ORDER.indexOf(type);
  return index < 0 ? ITEM_TYPE_ORDER.length : index;
};

/** 유형별 전체 건수를 보존하고, 연결 수·산출물 순서로 각 유형에서 고르게 선택한다. */
export function selectMeaningItems(items: MeaningItem[], limit: number) {
  const meanings = [...new Map(items.filter(isMeaning).map((item) => [item.id, item])).values()];
  const byId = new Map(meanings.map((item) => [item.id, item]));
  const degree = new Map<string, number>();
  for (const item of meanings)
    for (const target of new Set(
      item.relations
        .filter((r) => r.targetType === "item" && byId.has(r.targetId) && r.targetId !== item.id)
        .map((r) => r.targetId),
    )) {
      degree.set(item.id, (degree.get(item.id) ?? 0) + 1);
      degree.set(target, (degree.get(target) ?? 0) + 1);
    }
  const types = [...new Set(meanings.map((item) => item.type))].sort(
    (a, b) => typeRank(a) - typeRank(b) || a.localeCompare(b),
  );
  const lists = types.map((type) =>
    meanings
      .filter((item) => item.type === type)
      .sort((a, b) => (degree.get(b.id) ?? 0) - (degree.get(a.id) ?? 0)),
  );
  const groups: MeaningGroup[] = types.map((type, i) => ({
    type,
    label: itemTypeLabel(type),
    total: lists[i].length,
    nodeIds: [],
  }));
  const shown: MeaningItem[] = [];
  for (let row = 0; shown.length < Math.max(0, limit) && row < meanings.length; row++) {
    let found = false;
    for (let col = 0; col < lists.length && shown.length < limit; col++) {
      const item = lists[col][row];
      if (!item) continue;
      found = true;
      shown.push(item);
      groups[col].nodeIds.push(itemNodeId(item.id));
    }
    if (!found) break;
  }
  return { groups, shown, total: meanings.length };
}
