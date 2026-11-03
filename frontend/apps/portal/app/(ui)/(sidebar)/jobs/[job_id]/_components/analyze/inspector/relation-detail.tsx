import { ArrowDown, ArrowUpRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { itemNodeId, type AnalysisDocument, type GraphEdge, type MeaningItem } from "../data/types";
import { Disclosure } from "./disclosure";
import { ItemEvidence } from "./item-evidence";
import { MeaningDetail } from "./meaning-detail";
import { Empty } from "./shared";

export function RelationDetail({
  jobId,
  document,
  edge,
  items,
  onSelect,
}: {
  jobId: number;
  document: AnalysisDocument;
  edge: GraphEdge;
  items: MeaningItem[];
  onSelect: (id: string) => void;
}) {
  const source = items.find((item) => itemNodeId(item.id) === edge.source);
  const target = items.find((item) => itemNodeId(item.id) === edge.target);
  if (!source || !target) return <Empty>연결된 항목을 찾을 수 없습니다.</Empty>;
  return (
    <div className="space-y-4">
      {[source, target].map((item, index) => (
        <div key={item.id} className="space-y-2">
          {index === 1 && (
            <div className="text-primary flex items-center justify-center gap-2 py-1 text-xs font-semibold">
              <ArrowDown aria-label="시작 항목에서 대상 항목으로 향하는 관계" /> {edge.label}
            </div>
          )}
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground text-[11px]">
              {index ? "대상 항목" : "시작 항목"}
            </span>
            <Button variant="ghost" size="xs" onClick={() => onSelect(item.id)}>
              항목 보기 <ArrowUpRight />
            </Button>
          </div>
          <MeaningDetail item={item} showSources={false} />
        </div>
      ))}
      <Disclosure title="시작 항목의 원문 근거">
        <ItemEvidence jobId={jobId} document={document} item={source} />
      </Disclosure>
      <Disclosure title="대상 항목의 원문 근거">
        <ItemEvidence jobId={jobId} document={document} item={target} />
      </Disclosure>
    </div>
  );
}
