import type { Domain, MeaningItem } from "./types";

interface DomainMembership extends Domain {
  itemCount: number;
}

export function itemDomains(items: MeaningItem[]): DomainMembership[] {
  const domains = new Map<string, DomainMembership>();
  for (const item of items)
    for (const domain of new Map(item.domains.map((domain) => [domain.id, domain])).values()) {
      const current = domains.get(domain.id) ?? { ...domain, itemCount: 0 };
      current.itemCount++;
      domains.set(domain.id, current);
    }
  return [...domains.values()].sort(
    (a, b) => b.itemCount - a.itemCount || a.id.localeCompare(b.id),
  );
}
