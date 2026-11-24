"use client";

import { Info } from "lucide-react";
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { BlockLink } from "../_components/block-link";
import { DocumentBody } from "../_components/document-body";
import { DocumentItem, documentListClassName } from "../_components/document-item";
import { DocumentModeToggle, type DocumentMode } from "../_components/document-mode-toggle";
import { scrollDocumentItem } from "../_components/document-scroll";
import { DocumentSection } from "../_components/document-section";
import { estimateMarkdownHeight, LazyRender } from "../_components/lazy-render";
import { PanelHeader } from "../_components/panel-header";
import { SectionNavigation, SectionControls } from "../_components/section-navigation";
import { TableCellPeek } from "../_components/table-cell-peek";
import { useSectionDisclosure } from "../_components/use-section-disclosure";
import type { DomainAxis, SemanticModel, SemanticSection } from "./model";

const SOURCE_LABEL: Record<string, string> = {
  block: "블록",
  de_term: "전문가 용어",
  de_knowledge: "전문가 지식",
  gm_term: "거버넌스 용어",
};

/**
 * 의미 보강을 섹션 순서로 읽는 영역. 추출 결과 영역 옆에 놓이며 선택을 서로 주고받음.
 *
 * @param link - 추출 결과와의 연결. 없으면 단독으로 표시
 */
export function SemanticView({ model, link }: { model: SemanticModel; link?: BlockLink }) {
  const version = link?.version ?? 0;
  const active = link?.active ?? true;
  const {
    collapsed,
    reveal,
    toggle: toggleSection,
    expandAll,
    collapseAll,
  } = useSectionDisclosure<number>();
  const [layerContainer, setLayerContainer] = useState<HTMLDivElement | null>(null);
  const [documentMode, setDocumentMode] = useState<DocumentMode>("rendered");
  const linked = useMemo(
    () => sectionOfBlock(model.sections, link?.blockId ?? null),
    [model.sections, link?.blockId],
  );
  const [pick, setPick] = useState<{ line: number; version: number } | null>(null);
  const [navigation, setNavigation] = useState<{ line: number } | null>(() =>
    linked ? { line: linked.line } : null,
  );
  const [seenVersion, setSeenVersion] = useState(version);
  if (seenVersion !== version) {
    setSeenVersion(version);
    if (pick?.version !== version && linked) {
      reveal(linked.line);
      setNavigation({ line: linked.line });
    }
  }
  const enrichmentRef = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (!active || !navigation) return;
    // 본문 항목이 아닌 섹션 기준. 항목 기준이면 그 위의 섹션 제목이 잘림
    scrollDocumentItem(enrichmentRef.current, `[data-document-section="${navigation.line}"]`);
  }, [navigation, active]);

  const picked = pick ? model.sections.find((section) => section.line === pick.line) : undefined;
  const selected =
    (pick?.version === version ? picked : linked) ?? picked ?? model.sections[0] ?? null;
  const selectSection = (section: SemanticSection, scroll: boolean) => {
    const blockId = section.sources.find((source) => source.type === "block")?.id;
    const moved = blockId !== undefined && (link?.onSelectBlock(blockId) ?? false);
    setPick({ line: section.line, version: moved ? version + 1 : version });
    reveal(section.line);
    setNavigation(scroll ? { line: section.line } : null);
  };
  const failed = model.sections.filter((section) => !section.success).length;

  return (
    <div ref={setLayerContainer} className="flex min-h-0 flex-1 flex-col">
      <PanelHeader title="의미분석 결과">
        <div className="flex shrink-0 items-center gap-1 border-l pl-2">
          <SectionNavigation
            container={layerContainer}
            label="의미분석 섹션 목록"
            items={model.sections.map((section) => ({
              id: section.line,
              title: sectionTitle(section),
              description: `${section.success ? "성공" : "실패"} · 근거 ${section.sources.length}개`,
            }))}
            selectedId={selected?.line ?? null}
            onSelect={(id) => {
              const section = model.sections.find((item) => item.line === id);
              if (section) selectSection(section, true);
            }}
          />
          <SectionControls
            onExpandAll={expandAll}
            onCollapseAll={() => collapseAll(model.sections.map((section) => section.line))}
          />
        </div>
        <span className="text-muted-foreground text-xs">
          섹션 {model.sections.length}개 · 성공 {model.sections.length - failed} · 실패 {failed}
        </span>
        <DocumentModeToggle
          value={documentMode}
          onChange={setDocumentMode}
          label="의미분석 결과 표시 방식"
        />
      </PanelHeader>
      {model.warnings.length > 0 && (
        <ul role="status" className="text-status-review border-b px-4 py-2 text-xs">
          {model.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
      <div
        ref={enrichmentRef}
        data-lazy-render-root
        className={`min-h-0 flex-1 overflow-auto ${documentListClassName}`}
      >
        {model.sections.length === 0 ? (
          <p className="text-muted-foreground p-1 text-sm">표시할 섹션이 없습니다.</p>
        ) : (
          <TableCellPeek>
            {model.sections.map((section) => (
              <DocumentSection
                key={section.line}
                sectionId={String(section.line)}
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
                  onSelectItem={() => selectSection(section, false)}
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
                  <LazyRender
                    eager={section === selected}
                    estimatedHeight={estimateMarkdownHeight(section.enrichment)}
                  >
                    <DocumentBody
                      text={section.enrichment || "내용이 없습니다."}
                      mode={documentMode}
                    />
                  </LazyRender>
                </DocumentItem>
              </DocumentSection>
            ))}
          </TableCellPeek>
        )}
      </div>
    </div>
  );
}

/** 블록을 근거로 든 섹션. */
function sectionOfBlock(sections: readonly SemanticSection[], blockId: string | null) {
  if (!blockId) return null;
  return (
    sections.find((section) =>
      section.sources.some((source) => source.type === "block" && source.id === blockId),
    ) ?? null
  );
}

/** `[섹션 ID] 제목` 형식의 섹션 제목. 제목은 본문 첫 줄, ID 가 없으면 줄 번호. */
function sectionTitle(section: SemanticSection) {
  const heading = section.text
    .split(/\r?\n/)
    .map((text) => text.trim())
    .find(Boolean)
    ?.replace(/^#{1,6}\s+/, "")
    .slice(0, 140);
  return [`[${section.secId ?? `#${section.line}`}]`, heading].filter(Boolean).join(" ");
}

function SemanticSectionMetadata({ section }: { section: SemanticSection }) {
  return (
    <span className="tabular-nums">
      <span className={section.success ? "text-muted-foreground" : "text-status-error"}>
        {section.success ? "성공" : "실패"}
      </span>
      {section.expansionRatio !== null && Number.isFinite(section.expansionRatio) && (
        <span className="text-primary font-medium">
          {" "}
          · 원문 대비 {section.expansionRatio.toFixed(1)}배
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
