"use client";

import { Info } from "lucide-react";
import { useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import {
  DocumentItem,
  DocumentLabel,
  DocumentText,
  documentListClassName,
} from "../_components/document-item";
import { PanelHeader } from "../_components/panel-header";
import type { DomainAxis, SemanticModel, SemanticSection } from "./model";

const SOURCE_LABEL: Record<string, string> = {
  block: "블록",
  de_term: "전문가 용어",
  de_knowledge: "전문가 지식",
  gm_term: "거버넌스 용어",
};

/** 원문과 의미 보강을 같은 섹션 순서로 이어 읽는 문서 화면. */
export function SemanticView({ model }: { model: SemanticModel }) {
  const [line, setLine] = useState<number | null>(null);
  const sourceRef = useRef<HTMLDivElement>(null);
  const enrichmentRef = useRef<HTMLDivElement>(null);
  const selectSection = (next: number, target: "source" | "enrichment") => {
    setLine(next);
    const container = target === "source" ? sourceRef.current : enrichmentRef.current;
    const section = container?.querySelector<HTMLElement>(`[data-semantic-section="${next}"]`);
    if (!container || !section) return;
    const offset =
      section.getBoundingClientRect().top -
      container.getBoundingClientRect().top -
      container.clientTop;
    if (offset < 8 || offset + section.offsetHeight > container.clientHeight - 8) {
      container.scrollTo({ top: container.scrollTop + offset - 8, behavior: "instant" });
    }
  };
  const selected =
    model.sections.find((section) => section.line === line) ?? model.sections[0] ?? null;

  return (
    <>
      {model.warnings.length > 0 && (
        <ul role="status" className="text-status-review border-b px-4 py-2 text-xs">
          {model.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
      <ResizablePanelGroup orientation="horizontal" className="min-h-0 flex-1">
        <ResizablePanel
          id="semantic-text"
          defaultSize="45%"
          minSize="25%"
          className="flex min-h-0 min-w-0 flex-col"
        >
          <PanelHeader title="원문">
            <span className="text-muted-foreground ml-auto text-xs">
              섹션 {model.sections.length}개
            </span>
          </PanelHeader>
          <div ref={sourceRef} className={`min-h-0 flex-1 overflow-auto ${documentListClassName}`}>
            {model.sections.length === 0 ? (
              <p className="text-muted-foreground p-1 text-sm">표시할 섹션이 없습니다.</p>
            ) : (
              model.sections.map((section) => (
                <DocumentItem
                  key={section.line}
                  data-semantic-section={section.line}
                  selected={section === selected}
                  onSelectItem={() => selectSection(section.line, "enrichment")}
                  aria-label={`${section.secId ?? `#${section.line}`} 원문`}
                  header={
                    <DocumentLabel
                      label={section.secId ?? `#${section.line}`}
                      tone={section.success ? "success" : "error"}
                      selected={section === selected}
                      onSelect={() => selectSection(section.line, "enrichment")}
                      ariaLabel={`${section.secId ?? `#${section.line}`} 의미 보강으로 이동`}
                    />
                  }
                >
                  <DocumentText>{section.text}</DocumentText>
                </DocumentItem>
              ))
            )}
          </div>
        </ResizablePanel>
        <ResizableHandle withHandle aria-label="원문과 의미 보강 영역 너비 조절" />
        <ResizablePanel
          id="semantic-enrichment"
          defaultSize="55%"
          minSize="30%"
          className="flex min-h-0 min-w-0 flex-col"
        >
          <PanelHeader title="의미 보강">
            <span className="text-muted-foreground ml-auto text-xs">
              섹션 {model.sections.length}개
            </span>
          </PanelHeader>
          <div
            ref={enrichmentRef}
            className={`min-h-0 flex-1 overflow-auto ${documentListClassName}`}
          >
            {model.sections.length === 0 ? (
              <p className="text-muted-foreground p-1 text-sm">표시할 섹션이 없습니다.</p>
            ) : (
              model.sections.map((section) => (
                <DocumentItem
                  key={section.line}
                  data-semantic-section={section.line}
                  selected={section === selected}
                  aria-label={`${section.secId ?? `#${section.line}`} 의미 보강`}
                  onSelectItem={() => selectSection(section.line, "source")}
                  className="group/section"
                  header={
                    <>
                      <DocumentLabel
                        label={section.secId ?? `#${section.line}`}
                        tone={section.success ? "success" : "error"}
                        selected={section === selected}
                        onSelect={() => selectSection(section.line, "source")}
                        ariaLabel={`${section.secId ?? `#${section.line}`} 원문으로 이동`}
                      />
                      {section.expansionRatio !== null && (
                        <span className="text-muted-foreground text-xs opacity-0 transition-opacity duration-200 group-focus-within/section:opacity-100 group-hover/section:opacity-100 motion-reduce:transition-none [@media(hover:none)]:opacity-100">
                          원문 대비 {section.expansionRatio.toFixed(1)}배
                        </span>
                      )}
                    </>
                  }
                  actions={
                    <Popover>
                      <PopoverTrigger asChild>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon-xs"
                          aria-label={`${section.secId ?? `#${section.line}`} 도메인 · 근거 상세`}
                          title="도메인 · 근거 상세"
                          className="text-muted-foreground opacity-0 transition-opacity duration-200 group-focus-within/section:opacity-100 group-hover/section:opacity-100 data-[state=open]:opacity-100 motion-reduce:transition-none [@media(hover:none)]:opacity-100"
                        >
                          <Info aria-hidden="true" />
                        </Button>
                      </PopoverTrigger>
                      <PopoverContent
                        align="end"
                        aria-label={`${section.secId ?? `#${section.line}`} 도메인 · 근거 상세`}
                        className="max-h-96 w-96 max-w-[calc(100vw-2rem)] overflow-auto p-0"
                      >
                        <SectionDetail section={section} />
                      </PopoverContent>
                    </Popover>
                  }
                >
                  {!section.success && (
                    <p role="alert" className="text-status-error mb-2">
                      의미 분석에 실패한 섹션입니다.{section.error ? ` ${section.error}` : ""}
                    </p>
                  )}
                  <DocumentText>{section.enrichment || "보강 내용이 없습니다."}</DocumentText>
                </DocumentItem>
              ))
            )}
          </div>
        </ResizablePanel>
      </ResizablePanelGroup>
    </>
  );
}

function SectionDetail({ section }: { section: SemanticSection }) {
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
