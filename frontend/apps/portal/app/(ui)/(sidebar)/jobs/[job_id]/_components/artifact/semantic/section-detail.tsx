import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { DomainAxis, SemanticSection } from "./model";

const SOURCE_LABEL: Record<string, string> = {
  block: "블록",
  de_term: "전문가 용어",
  de_knowledge: "전문가 지식",
  gm_term: "거버넌스 용어",
};

/** 섹션의 도메인과 근거. */
export function SectionDetail({ section }: { section: SemanticSection }) {
  return (
    <div className="space-y-5 p-4 text-sm">
      <section aria-label="도메인" className="space-y-2">
        <h4 className="text-muted-foreground text-xs font-semibold">도메인</h4>
        {section.domains.length === 0 ? (
          <p className="text-muted-foreground text-xs">판정된 도메인이 없습니다.</p>
        ) : (
          <dl className="space-y-1.5">
            {section.domains.map((axis) => (
              <DomainRow key={axis.axis} axis={axis} />
            ))}
          </dl>
        )}
      </section>
      {section.sources.length > 0 && (
        <section aria-label="근거" className="space-y-2">
          <h4 className="text-muted-foreground text-xs font-semibold">근거</h4>
          <ul className="flex flex-wrap gap-1.5">
            {section.sources.map((source) => (
              <li key={source.type + ":" + source.id}>
                <Badge variant="outline" className="font-normal">
                  <span className="text-muted-foreground">
                    {SOURCE_LABEL[source.type] ?? source.type}
                  </span>
                  <span className="font-mono">{source.id}</span>
                </Badge>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function DomainRow({ axis }: { axis: DomainAxis }) {
  return (
    <div className="flex items-start gap-3">
      <dt className="text-muted-foreground w-10 shrink-0 pt-0.5 text-xs">{axis.label}</dt>
      <dd className="flex min-w-0 flex-wrap gap-1.5">
        {axis.leaves.map((leaf) => (
          <Tooltip key={leaf.code}>
            <TooltipTrigger asChild>
              <Badge variant="outline" tabIndex={0} className="cursor-default font-mono">
                {leaf.code}
              </Badge>
            </TooltipTrigger>
            <TooltipContent>{leaf.path.join(" › ")}</TooltipContent>
          </Tooltip>
        ))}
      </dd>
    </div>
  );
}
