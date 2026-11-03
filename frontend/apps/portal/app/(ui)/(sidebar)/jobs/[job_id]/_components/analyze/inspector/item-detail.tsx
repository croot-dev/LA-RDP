"use client";
import { ArrowLeft, ArrowRight, Focus } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { itemConnections } from "../data/item-detail";
import { ITEM_RELATION_LABELS, type AnalysisDocument, type MeaningItem } from "../data/types";
import { Disclosure } from "./disclosure";
import { ItemEvidence } from "./item-evidence";
import { MeaningDetail } from "./meaning-detail";
import { MeaningRows } from "./meaning-rows";

export function ItemDetail({
  jobId,
  document,
  item,
  items,
  relatedItems,
  focused,
  onFocus,
  onSelect,
}: {
  jobId: number;
  document: AnalysisDocument;
  item: MeaningItem;
  items: MeaningItem[];
  relatedItems: MeaningItem[];
  focused: boolean;
  onFocus: (id: string) => void;
  onSelect: (id: string) => void;
}) {
  const [visible, setVisible] = useState(10);
  const connections = itemConnections(item, items);
  const directIds = new Set(connections.map(({ item }) => item.id));
  const indirect = focused
    ? relatedItems.filter((related) => related.id !== item.id && !directIds.has(related.id))
    : [];
  return (
    <div className="space-y-4">
      <MeaningDetail item={item} showSources={false} />
      {!focused && (
        <Button variant="outline" size="sm" className="w-full" onClick={() => onFocus(item.id)}>
          <Focus /> 이 항목 중심으로
        </Button>
      )}
      <ItemEvidence jobId={jobId} document={document} item={item} />
      {!connections.length && (
        <p className="text-muted-foreground text-xs">연결된 의미 항목이 없습니다.</p>
      )}
      {connections.length > 0 && (
        <Disclosure title={`직접 관계 ${connections.length.toLocaleString()}개`}>
          <ul className="divide-y">
            {connections.slice(0, visible).map(({ item: related, predicate, incoming }) => (
              <li key={`${related.id}:${predicate}:${incoming}`}>
                <button
                  className="hover:text-primary flex w-full items-start gap-2 py-2.5 text-left text-xs"
                  onClick={() => onSelect(related.id)}
                >
                  {incoming ? (
                    <ArrowLeft
                      className="mt-0.5 size-3.5 shrink-0"
                      aria-label="선택 항목으로 향하는 관계"
                    />
                  ) : (
                    <ArrowRight
                      className="mt-0.5 size-3.5 shrink-0"
                      aria-label="선택 항목에서 나가는 관계"
                    />
                  )}
                  <span className="min-w-0 flex-1 break-words">{related.text}</span>
                  <span className="text-muted-foreground shrink-0">
                    {ITEM_RELATION_LABELS[predicate] ?? predicate}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {visible < connections.length && (
            <Button variant="ghost" size="xs" onClick={() => setVisible((value) => value + 20)}>
              더 보기 · {visible} / {connections.length}
            </Button>
          )}
        </Disclosure>
      )}
      {indirect.length > 0 && (
        <Disclosure title={`현재 그래프의 간접 연결 ${indirect.length}개`}>
          <MeaningRows items={indirect} onSelect={onSelect} />
        </Disclosure>
      )}
    </div>
  );
}
