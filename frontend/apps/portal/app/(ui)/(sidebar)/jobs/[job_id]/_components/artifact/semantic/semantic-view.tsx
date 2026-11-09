"use client";

import { Info } from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { DocumentBody } from "../_components/document-body";
import { DocumentItem, DocumentText, documentListClassName } from "../_components/document-item";
import { DocumentModeToggle, type DocumentMode } from "../_components/document-mode-toggle";
import { scrollDocumentItem } from "../_components/document-scroll";
import { DocumentSection } from "../_components/document-section";
import { PanelHeader } from "../_components/panel-header";
import { SectionNavigation, SectionControls } from "../_components/section-navigation";
import { useSectionDisclosure } from "../_components/use-section-disclosure";
import type { DomainAxis, SemanticModel, SemanticSection } from "./model";

const SOURCE_LABEL: Record<string, string> = {
  block: "블록",
  de_term: "전문가 용어",
  de_knowledge: "전문가 지식",
  gm_term: "거버넌스 용어",
};

/** 원문과 의미 보강을 같은 섹션 순서로 이어 읽는 문서 화면. */
export function SemanticView({ model }: { model: SemanticModel }) {
  const [sourceMode, setSourceMode] = useState<DocumentMode>("rendered");
  const [line, setLine] = useState<number | null>(null);
  const {
    collapsed,
    reveal,
    toggle: toggleSection,
    expandAll,
    collapseAll,
  } = useSectionDisclosure<number>();
  const [layerContainer, setLayerContainer] = useState<HTMLDivElement | null>(null);
  const [navigation, setNavigation] = useState<{
    line: number;
    target: "source" | "enrichment" | "both";
  } | null>(null);
  const sourceRef = useRef<HTMLDivElement>(null);
  const enrichmentRef = useRef<HTMLDivElement>(null);
  const selectSection = (next: number, target: "source" | "enrichment" | "both") => {
    setLine(next);
    reveal(next);
    setNavigation({ line: next, target });
  };
  useLayoutEffect(() => {
    if (!navigation) return;
    const { line: next, target } = navigation;
    const containers =
      target === "both"
        ? [sourceRef.current, enrichmentRef.current]
        : [target === "source" ? sourceRef.current : enrichmentRef.current];
    for (const container of containers) {
      scrollDocumentItem(container, `[data-semantic-section="${next}"]`);
    }
  }, [navigation]);
  const selected =
    model.sections.find((section) => section.line === line) ?? model.sections[0] ?? null;

  return (
    <div ref={setLayerContainer} className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-wrap items-center gap-2 border-b px-3 py-2">
        <SectionNavigation
          container={layerContainer}
          label="의미분석 섹션 목록"
          items={model.sections.map((section) => ({
            id: section.line,
            title: sectionTitle(section),
            description: `${section.secId ?? `#${section.line}`} · ${section.success ? "성공" : "실패"} · 근거 ${section.sources.length}개`,
          }))}
          selectedId={selected?.line ?? null}
          onSelect={(id) => selectSection(id, "both")}
        />
        <SectionControls
          onExpandAll={expandAll}
          onCollapseAll={() => collapseAll(model.sections.map((section) => section.line))}
        />
        <span className="text-muted-foreground ml-auto text-xs">
          섹션 {model.sections.length}개 · 성공{" "}
          {model.sections.filter((section) => section.success).length} · 실패{" "}
          {model.sections.filter((section) => !section.success).length}
        </span>
      </div>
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
          defaultSize="50%"
          minSize="25%"
          className="flex min-h-0 min-w-0 flex-col"
        >
          <PanelHeader title="추출 결과">
            <DocumentModeToggle
              value={sourceMode}
              onChange={setSourceMode}
              label="추출 결과 표시 방식"
            />
          </PanelHeader>
          <div ref={sourceRef} className="min-h-0 flex-1 space-y-3 overflow-auto p-3">
            {model.sections.length === 0 ? (
              <p className="text-muted-foreground p-1 text-sm">표시할 섹션이 없습니다.</p>
            ) : (
              model.sections.map((section) => (
                <div
                  key={section.line}
                  data-semantic-section={section.line}
                  role="button"
                  tabIndex={0}
                  aria-pressed={section === selected}
                  aria-label={`${section.secId ?? `#${section.line}`} 원문`}
                  onClick={() => selectSection(section.line, "enrichment")}
                  onKeyDown={(event) => {
                    if (event.target !== event.currentTarget) return;
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      selectSection(section.line, "enrichment");
                    }
                  }}
                  className={`focus-visible:outline-ring cursor-pointer rounded-r-md px-3 py-2 outline-none focus-visible:outline-2 ${section === selected ? "bg-primary/5" : "hover:bg-muted/40 border-transparent"}`}
                >
                  <DocumentBody text={section.text} mode={sourceMode} />
                </div>
              ))
            )}
          </div>
        </ResizablePanel>
        <ResizableHandle withHandle aria-label="원문과 의미 보강 영역 너비 조절" />
        <ResizablePanel
          id="semantic-enrichment"
          defaultSize="50%"
          minSize="30%"
          className="flex min-h-0 min-w-0 flex-col"
        >
          <PanelHeader title="의미분석 결과">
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
                <DocumentSection
                  key={section.line}
                  title={sectionTitle(section)}
                  className="mb-3"
                  metadata={<SemanticSectionMetadata section={section} />}
                  collapsed={collapsed.has(section.line)}
                  selected={section === selected}
                  onToggle={() => toggleSection(section.line)}
                >
                  <DocumentItem
                    key={section.line}
                    data-semantic-section={section.line}
                    selected={section === selected}
                    aria-label={`${section.secId ?? `#${section.line}`} 의미 보강`}
                    onSelectItem={() => selectSection(section.line, "source")}
                    actions={
                      <Popover>
                        <PopoverTrigger asChild>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon-xs"
                            aria-label={`${section.secId ?? `#${section.line}`} 도메인 · 근거 상세`}
                            title="도메인 · 근거 상세"
                            className="text-muted-foreground"
                          >
                            <Info aria-hidden="true" />
                          </Button>
                        </PopoverTrigger>
                        <PopoverContent
                          container={layerContainer ?? undefined}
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
                </DocumentSection>
              ))
            )}
          </div>
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  );
}

function sectionTitle(section: SemanticSection) {
  return (
    section.text
      .split(/\r?\n/)
      .map((text) => text.trim())
      .find(Boolean)
      ?.replace(/^#{1,6}\s+/, "")
      .slice(0, 140) ||
    section.secId ||
    `섹션 ${section.line}`
  );
}

function SemanticSectionMetadata({ section }: { section: SemanticSection }) {
  return (
    <span className={section.success ? "text-muted-foreground" : "text-status-error"}>
      {section.secId ?? `#${section.line}`} · {section.success ? "성공" : "실패"}
      {section.expansionRatio !== null && Number.isFinite(section.expansionRatio) && (
        <span className="text-primary mt-1 block text-right font-medium tabular-nums">
          원문 대비 {section.expansionRatio.toFixed(1)}배
        </span>
      )}
    </span>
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
