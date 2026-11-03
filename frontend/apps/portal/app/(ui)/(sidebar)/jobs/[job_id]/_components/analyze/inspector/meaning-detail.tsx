import { itemTypeLabel, type MeaningItem } from "../data/types";
import { Disclosure } from "./disclosure";

export function MeaningDetail({
  item,
  showSources = true,
}: {
  item: MeaningItem;
  showSources?: boolean;
}) {
  return (
    <article className="bg-muted/30 space-y-2 rounded-lg border p-3 text-xs">
      <div className="text-muted-foreground flex flex-wrap gap-2">
        <span>{itemTypeLabel(item.type)}</span>
        {item.section && <span>{item.section}</span>}
        {[
          ...new Set(item.sources.flatMap((source) => (source.page !== null ? [source.page] : []))),
        ].map((page) => (
          <span key={page}>p. {page}</span>
        ))}
      </div>
      <p className="whitespace-pre-wrap leading-relaxed">{item.text}</p>
      {item.description && (
        <Disclosure title="추가 설명">
          <p className="text-muted-foreground whitespace-pre-wrap leading-relaxed">
            {item.description}
          </p>
        </Disclosure>
      )}
      {showSources && item.sources.length > 0 && (
        <p className="text-muted-foreground break-all text-[10px]">
          {item.sources.map((source) => source.id).join(" · ")}
        </p>
      )}
    </article>
  );
}
