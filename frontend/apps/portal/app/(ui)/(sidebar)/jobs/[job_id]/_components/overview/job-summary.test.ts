import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { JobOverview } from "@/lib/api/jobs";

import { JobSummary } from "./job-summary";

const job: JobOverview = {
  job_id: 42,
  title: "의미분석 작업",
  status: "DRAFT",
  file_count: 1,
  parameters: {},
  delivered_uri: null,
  package_artifact_uri: null,
  status_msg: null,
  supersedes_job_id: null,
  pipeline: [],
  priority: 0,
};

describe("Job 실행 옵션 표시", () => {
  it.each([
    [true, "도메인 지식 활용"],
    [false, "도메인 지식 활용 안 함"],
  ] as const)("도메인 지식 %s를 다른 옵션과 독립적으로 표시한다", (domainExpert, label) => {
    const html = renderToStaticMarkup(
      createElement(JobSummary, {
        job: {
          ...job,
          parameters: { domain_expert: domainExpert, enrichment: false, governance: false },
        },
        statusLabel: "대기",
      }),
    );
    expect(html).toContain(`${label} · 의미 보강 사용 안 함 (원문 사용) · 거버넌스 적용 안 함`);
    expect(html).not.toContain("domain_expert=");
  });

  it.each([
    [true, "의미 보강 사용"],
    [false, "의미 보강 사용 안 함 (원문 사용)"],
  ] as const)("의미 보강 %s를 사용자가 읽을 수 있는 값으로 표시한다", (enrichment, label) => {
    const html = renderToStaticMarkup(
      createElement(JobSummary, {
        job: { ...job, parameters: { enrichment, domain_code: "TEC-1" } },
        statusLabel: "대기",
      }),
    );
    expect(html).toContain(label);
    expect(html).toContain("domain_code=TEC-1");
    expect(html).not.toContain("enrichment=");
  });

  it.each([
    [true, "거버넌스 적용"],
    [false, "거버넌스 적용 안 함"],
  ] as const)("거버넌스 %s를 사용자가 읽을 수 있는 값으로 표시한다", (governance, label) => {
    const html = renderToStaticMarkup(
      createElement(JobSummary, {
        job: { ...job, parameters: { enrichment: true, governance, custom_option: true } },
        statusLabel: "대기",
      }),
    );
    expect(html).toContain(`의미 보강 사용 · ${label} · custom_option`);
    expect(html).not.toContain("governance=");
    expect(html).not.toContain("custom_option=");
  });
});
