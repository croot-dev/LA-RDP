"use client";

import { useCallback, useState } from "react";

export function useSectionDisclosure<Id extends string | number>() {
  const [collapsed, setCollapsed] = useState<ReadonlySet<Id>>(() => new Set());
  const reveal = useCallback(
    (id: Id) =>
      setCollapsed((previous) => {
        if (!previous.has(id)) return previous;
        const next = new Set(previous);
        next.delete(id);
        return next;
      }),
    [],
  );
  const toggle = useCallback(
    (id: Id) =>
      setCollapsed((previous) => {
        const next = new Set(previous);
        if (next.has(id)) next.delete(id);
        else next.add(id);
        return next;
      }),
    [],
  );
  const expandAll = useCallback(() => setCollapsed(new Set()), []);
  const collapseAll = useCallback((ids: readonly Id[]) => setCollapsed(new Set(ids)), []);
  return { collapsed, reveal, toggle, expandAll, collapseAll };
}
