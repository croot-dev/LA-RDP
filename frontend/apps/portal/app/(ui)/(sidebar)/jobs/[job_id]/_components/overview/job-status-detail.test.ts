import { expect, it } from "vitest";
import type { JobPipelineStage } from "@/lib/api/jobs";
import { jobStatusDetail } from "./job-status-detail";

const job: Parameters<typeof jobStatusDetail>[0] = {
  status: "RUNNING",
  holds: [],
  package_artifact_uri: null,
  delivered_uri: null,
};
const stage = (id: string, status: JobPipelineStage["status"] = "RUNNING"): JobPipelineStage => ({
  id,
  status,
  held: false,
  standby: false,
  review: false,
  standby_kind: "hold",
  percent: 0,
  counts: {
    total: 10,
    completed: 0,
    registered: 0,
    requested: 0,
    running: 1,
    failed: 0,
    aborted: 0,
    standby: 0,
  },
});

it("keeps active stage names brief and avoids claiming activity for finished or held stages", () => {
  expect(jobStatusDetail(job, [stage("extract", "DONE"), stage("semantic")])).toBe("의미분석 중");
  expect(jobStatusDetail(job, [stage("extract"), stage("semantic")])).toBe("추출·의미분석 중");
  expect(jobStatusDetail(job, [stage("ingest"), stage("extract"), stage("semantic")])).toBe(
    "3개 단계 진행 중",
  );
  expect(
    jobStatusDetail(job, [stage("extract", "DONE"), { ...stage("semantic"), held: true }]),
  ).toBeNull();
  expect(jobStatusDetail(job)).toBeNull();
});

it("distinguishes a whole-job hold from stage holds without repeating a scope", () => {
  const hold = (stage_id: string | null) => ({
    stage_id,
    held_at: null,
    held_by: null,
    reason: null,
  });
  expect(jobStatusDetail({ ...job, holds: [hold(null)] })).toBe("전체 보류");
  expect(jobStatusDetail({ ...job, holds: [hold("semantic"), hold("semantic")] })).toBe(
    "의미분석 보류",
  );
  expect(jobStatusDetail({ ...job, holds: [hold("extract"), hold("semantic")] })).toBe(
    "추출·의미분석 보류",
  );
  expect(jobStatusDetail({ ...job, status: "CANCELED", holds: [hold(null)] })).toBeNull();
});

it("names the failed stage and its known count without aggregating different stage units", () => {
  const failed = {
    ...stage("extract", "FAILED"),
    counts: { ...stage("extract").counts, failed: 3 },
  };
  expect(jobStatusDetail({ ...job, status: "FAILED" }, [failed])).toBe("추출 실패 3건");
  expect(
    jobStatusDetail({ ...job, status: "FAILED" }, [
      { ...failed, counts: { ...failed.counts, total: null } },
    ]),
  ).toBe("추출 실패");
  expect(jobStatusDetail({ ...job, status: "FAILED" }, [failed, stage("semantic", "FAILED")])).toBe(
    "추출·의미분석 실패",
  );
  expect(jobStatusDetail({ ...job, status: "FAILED" })).toBeNull();
});

it("shows a waiting stage without inferring a review count or exposing stale stage data", () => {
  const stages = [stage("extract", "DONE"), stage("relation", "STANDBY")];
  expect(jobStatusDetail({ ...job, status: "STANDBY" }, stages)).toBe("관계분석 대기");
  expect(jobStatusDetail({ ...job, status: "DRAFT" }, stages)).toBeNull();
  expect(jobStatusDetail({ ...job, status: "CANCELED" }, stages)).toBeNull();
});

it("announces only existing artifacts or delivery for a completed job", () => {
  const done = { ...job, status: "DONE" as const };
  expect(jobStatusDetail(done)).toBeNull();
  expect(jobStatusDetail({ ...done, package_artifact_uri: "s3://bucket/package.tar.gz" })).toBe(
    "패키지 준비됨",
  );
  expect(jobStatusDetail({ ...done, delivered_uri: "s3://destination/package.tar.gz" })).toBe(
    "전달 완료",
  );
  expect(
    jobStatusDetail({ ...job, package_artifact_uri: "s3://bucket/package.tar.gz" }),
  ).toBeNull();
});
