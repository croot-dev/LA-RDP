"use client";

import { useQuery } from "@tanstack/react-query";
import { Info } from "lucide-react";
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { semanticEnrichmentQueryOptions } from "@/lib/queries/semantic";
import { ArtifactPanelState } from "../_components/artifact-panel-state";
import type { ArtifactPanelProps } from "../_components/block-selection";
import { DocumentBody } from "../_components/document-body";
import { DocumentItem, documentListClassName } from "../_components/document-item";
import { DocumentModeToggle, type DocumentMode } from "../_components/document-mode-toggle";
import { scrollDocumentItem } from "../_components/document-scroll";
import { DocumentSection } from "../_components/document-section";
import { estimateMarkdownHeight, LazyRender } from "../_components/lazy-render";
import { PanelHeader } from "../_components/panel-header";
import { RunFolderLink } from "../_components/run-folder-link";
import { SectionNavigation, SectionControls } from "../_components/section-navigation";
import { TableCellPeek } from "../_components/table-cell-peek";
import { useSectionDisclosure } from "../_components/use-section-disclosure";
import { buildSemanticModel, type SemanticModel, type SemanticSection } from "./model";
import { SectionDetail } from "./section-detail";

/** {@link SemanticPanel} 의 props. */
export interface SemanticPanelProps extends ArtifactPanelProps {
  /** 패널이 펼쳐져 너비가 확정된 상태. 스크롤 위치 계산은 이때만 유효 */
  active: boolean;
}

/**
 * 의미 보강을 섹션 순서로 읽는 패널.
 *
 * @remarks
 * 마운트가 곧 조회. 의미분석 결과를 보기 전에는 마운트하지 않아야 미리 호출되지 않음.
 */
export function SemanticPanel({
  jobId,
  runId,
  selection: { blockId, version },
  onSelectBlock,
  active,
}: SemanticPanelProps) {
  const enrichment = useQuery(semanticEnrichmentQueryOptions(jobId, runId));
  const model = useMemo(() => buildSemanticModel(enrichment.data), [enrichment.data]);
  const {
    collapsed,
    reveal,
    toggle: toggleSection,
    expandAll,
    collapseAll,
  } = useSectionDisclosure<number>();
  const [layerContainer, setLayerContainer] = useState<HTMLDivElement | null>(null);
  const [documentMode, setDocumentMode] = useState<DocumentMode>("rendered");
  const linked = useMemo(() => sectionOfBlock(model.sections, blockId), [model.sections, blockId]);
  const [pick, setPick] = useState<{ line: number; version: number } | null>(null);
  const [navigation, setNavigation] = useState<{ line: number } | null>(null);
  // 선택이 바뀔 때뿐 아니라 결과가 나중에 도착했을 때도 선택된 블록의 섹션으로 이동
  const [seen, setSeen] = useState<{ version: number; model: SemanticModel } | null>(null);
  if (seen?.version !== version || seen.model !== model) {
    setSeen({ version, model });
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
    const sourceBlockId = section.sources.find((source) => source.type === "block")?.id;
    if (sourceBlockId) onSelectBlock(sourceBlockId);
    setPick({ line: section.line, version: sourceBlockId ? version + 1 : version });
    reveal(section.line);
    setNavigation(scroll ? { line: section.line } : null);
  };
  const failed = model.sections.filter((section) => !section.success).length;

  return (
    <div ref={setLayerContainer} className="flex min-h-0 flex-1 flex-col">
      <PanelHeader title="의미분석 결과">
        <span className="text-muted-foreground text-xs">
          Section {model.sections.length} of {model.sections.length - failed} (failed {failed})
        </span>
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
        <DocumentModeToggle
          value={documentMode}
          onChange={setDocumentMode}
          label="의미분석 결과 표시 방식"
        />
        <RunFolderLink jobId={jobId} stage="semantic" runId={runId} />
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
        <ArtifactPanelState query={enrichment}>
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
        </ArtifactPanelState>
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

/**
 * `[섹션 ID]` 형식의 섹션 제목. ID 가 없으면 줄 번호.
 *
 * @remarks
 * enrichment.jsonl 에는 제목 필드가 없어 ID 만 표시. 본문 첫 줄로 대신하면 표로 시작하는 섹션은
 * 표 헤더 줄이 제목이 되고, 추출 결과의 섹션 제목과도 달라 혼동되기 때문.
 */
function sectionTitle(section: SemanticSection) {
  return `[${section.secId ?? `#${section.line}`}]`;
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
