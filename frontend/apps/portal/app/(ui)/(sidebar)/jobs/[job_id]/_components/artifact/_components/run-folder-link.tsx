import { FolderOpen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { runFolderUrl } from "@/lib/api/artifacts";
import type { ArtifactView } from "./block-selection";

/** run 산출물 폴더를 스토리지 화면에서 여는 링크. */
export function RunFolderLink({
  jobId,
  stage,
  runId,
}: {
  jobId: number;
  stage: ArtifactView;
  runId: string;
}) {
  return (
    <Button asChild variant="ghost" size="icon-xs" className="text-muted-foreground shrink-0">
      <a
        href={runFolderUrl(jobId, stage, runId)}
        target="_blank"
        rel="noopener noreferrer"
        aria-label="스토리지에서 열기"
        title="스토리지에서 열기"
      >
        <FolderOpen aria-hidden="true" />
      </a>
    </Button>
  );
}
