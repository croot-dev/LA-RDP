import type { ArtifactPanelProps } from "../_components/block-selection";
import { pdfSourceOf } from "./pdf/pdf-source";
import { SourcePdf } from "./pdf/source-pdf";
import { SourceText } from "./text/source-text";
import { useExtractionModel } from "./use-extraction-model";

/** 추출 대상 원본 패널. 파일 유형에 따라 PDF 또는 텍스트로 표시. */
export function SourcePanel({
  jobId,
  runId,
  fileType,
  selection: { blockId, version },
  onSelectBlock,
}: ArtifactPanelProps & { fileType: string | null }) {
  const { model } = useExtractionModel(jobId, runId);
  return pdfSourceOf(fileType) !== null ? (
    <SourcePdf
      jobId={jobId}
      runId={runId}
      fileType={fileType}
      selectedBlock={blockId ? (model.blockById.get(blockId) ?? null) : null}
      onSelectBlock={onSelectBlock}
      blocks={model.blocks}
    />
  ) : (
    <SourceText
      jobId={jobId}
      runId={runId}
      fileType={fileType}
      blocks={model.blocks}
      selectedBlockId={blockId}
      selectionVersion={version}
      onSelectBlock={onSelectBlock}
    />
  );
}
