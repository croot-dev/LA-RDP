import type { JobOverview, JobPipelineStage } from "@/lib/api/jobs";
import { STAGE_LABEL } from "../../../_components/job-ui";

type StatusJob = Pick<JobOverview, "status" | "holds" | "package_artifact_uri" | "delivered_uri">;

function stageDetail(ids: string[], suffix: string): string | null {
  if (!ids.length) return null;
  const scope =
    ids.length > 2 ? `${ids.length}개 단계` : ids.map((id) => STAGE_LABEL[id] ?? id).join("·");
  return `${scope} ${suffix}`;
}

/** 상태를 보완하는 한 줄. 확인된 단계·결과만 표시하고 긴 메시지나 전체 수치는 반복하지 않는다. */
export function jobStatusDetail(
  job: StatusJob,
  stages: readonly JobPipelineStage[] = [],
): string | null {
  if (job.status === "DONE")
    return job.delivered_uri ? "전달 완료" : job.package_artifact_uri ? "패키지 준비됨" : null;
  if (job.status === "DRAFT" || job.status === "CANCELED") return null;
  if (job.status === "FAILED") {
    const failed = stages.filter((stage) => stage.status === "FAILED");
    if (failed.length === 1 && failed[0].counts.total !== null && failed[0].counts.failed > 0)
      return `${STAGE_LABEL[failed[0].id] ?? failed[0].id} 실패 ${failed[0].counts.failed.toLocaleString()}건`;
    return stageDetail(
      failed.map((stage) => stage.id),
      "실패",
    );
  }
  const holds = [...new Set(job.holds?.map((hold) => hold.stage_id) ?? [])];
  if (holds.includes(null)) return "전체 보류";
  if (holds.length)
    return stageDetail(
      holds.filter((id): id is string => id !== null),
      "보류",
    );

  const running = stages.filter((stage) => stage.status === "RUNNING" && !stage.held);
  if (job.status === "RUNNING" && running.length)
    return stageDetail(
      running.map((stage) => stage.id),
      running.length > 2 ? "진행 중" : "중",
    );
  const waiting = stages.filter((stage) => stage.status === "STANDBY" || stage.counts.standby > 0);
  return stageDetail(
    waiting.map((stage) => stage.id),
    "대기",
  );
}
