"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { extractionSourceTextQueryOptions } from "@/lib/queries/extractions";
import { ArtifactPanelState } from "../../_components/artifact-panel-state";
import { DocumentModeToggle, type DocumentMode } from "../../_components/document-mode-toggle";
import { PanelHeader } from "../../_components/panel-header";
import type { BlockView } from "../model";
import type { SourceSelection } from "./source-document";
import { SourceMarkdown } from "./source-markdown";
import { SourceTextDocument } from "./source-text-document";
import { mapSourceText } from "./text-source";

export function SourceText({
  jobId,
  runId,
  fileType,
  blocks,
  selectedBlockId,
  selectionVersion,
  onSelectBlock,
}: SourceSelection & {
  jobId: number;
  runId: string;
  fileType: string | null;
  blocks: readonly BlockView[];
}) {
  const [mode, setMode] = useState<DocumentMode>("rendered");
  const isMarkdown = /^(md|markdown)$/i.test(fileType ?? "");
  const query = useQuery(extractionSourceTextQueryOptions(jobId, runId));
  const text = query.data?.text ?? "";
  const mapping = useMemo(() => mapSourceText(text, blocks), [text, blocks]);
  return (
    <>
      <PanelHeader title="원본">
        {query.isSuccess && !isMarkdown && (
          <span
            className="text-muted-foreground ml-auto text-xs"
            title={`인코딩: ${query.data.encoding}. 원문에서 내용을 확인할 수 있는 블록만 연결합니다.`}
          >
            블록 {mapping.byBlockId.size} / {blocks.length} 연결
          </span>
        )}
        {isMarkdown && (
          <DocumentModeToggle value={mode} onChange={setMode} label="원본 표시 방식" />
        )}
      </PanelHeader>
      <ArtifactPanelState query={query}>
        {text.length === 0 ? (
          <p className="text-muted-foreground p-4 text-sm">빈 원본 파일입니다.</p>
        ) : isMarkdown && mode === "rendered" ? (
          <SourceMarkdown
            jobId={jobId}
            runId={runId}
            sourceUri={query.data?.uri ?? ""}
            text={text}
            mapping={mapping}
            selectedBlockId={selectedBlockId}
            selectionVersion={selectionVersion}
            onSelectBlock={onSelectBlock}
          />
        ) : (
          <SourceTextDocument
            showBlockDetails={!isMarkdown}
            mapping={mapping}
            selectedBlockId={selectedBlockId}
            selectionVersion={selectionVersion}
            onSelectBlock={onSelectBlock}
          />
        )}
      </ArtifactPanelState>
    </>
  );
}
