import { describe, expect, it } from "vitest";

import type { CandidateRef } from "@/lib/api/candidates";

import { jobCandidateFilter, nextReviewCandidate, type ReviewFilters } from "./review-model";

const defaultFilters: ReviewFilters = {
  status: "CANDIDATE",
  kind: "ALL",
  domain: null,
  query: "",
  page: 1,
};

describe("jobCandidateFilter", () => {
  it.each(["CANDIDATE", "ACTIVE", "REJECTED", "INACTIVE"] as const)(
    "keeps the current Job scoped to every type and filter combination for %s",
    (status) => {
      for (const kind of ["ALL", "TERM", "EXPRESSION", "RULE"] as const) {
        for (const filters of [
          { ...defaultFilters, status, kind },
          { status, kind, domain: "TEC-3", query: " 고객 번호 ", page: 4 },
        ]) {
          const result = jobCandidateFilter(204, filters);

          expect(result).toMatchObject({
            job_id: 204,
            status,
            candidate_type: kind === "ALL" ? undefined : kind,
            page: filters.page,
            size: 10,
          });
        }
      }
    },
  );

  it.each(["", " \t\n "])("clears optional filters for an empty search: %j", (query) => {
    expect(jobCandidateFilter(205, { ...defaultFilters, query })).toEqual({
      job_id: 205,
      status: "CANDIDATE",
      candidate_type: undefined,
      domain_cd: "",
      q: "",
      page: 1,
      size: 10,
    });
  });

  it("trims search boundaries while preserving the selected domain and page", () => {
    const filters: ReviewFilters = {
      status: "REJECTED",
      kind: "EXPRESSION",
      domain: "TEC-3",
      query: "  고객  번호\n",
      page: 3,
    };

    expect(jobCandidateFilter(73, filters)).toEqual({
      job_id: 73,
      status: "REJECTED",
      candidate_type: "EXPRESSION",
      domain_cd: "TEC-3",
      q: "고객  번호",
      page: 3,
      size: 10,
    });
    expect(filters.query).toBe("  고객  번호\n");
  });

  it("keeps an explicitly cleared domain unfiltered", () => {
    expect(jobCandidateFilter(73, { ...defaultFilters, domain: "" }).domain_cd).toBe("");
  });
});

describe("nextReviewCandidate", () => {
  const term: CandidateRef = { candidate_type: "TERM", subject_id: 7 };
  const expression: CandidateRef = { candidate_type: "EXPRESSION", subject_id: 7 };
  const rule: CandidateRef = { candidate_type: "RULE", subject_id: 7 };
  const last: CandidateRef = { candidate_type: "TERM", subject_id: 9 };
  const items = [term, expression, rule, last];

  it("advances from the first candidate without skipping another type with the same ID", () => {
    expect(nextReviewCandidate(items, { ...term })).toEqual(expression);
  });

  it("finds the middle candidate by both type and ID before advancing", () => {
    expect(nextReviewCandidate(items, { ...expression })).toEqual(rule);
    expect(nextReviewCandidate(items, { ...rule })).toEqual(last);
  });

  it("selects the preceding candidate after reviewing the last item", () => {
    expect(nextReviewCandidate(items, { ...last })).toEqual(rule);
  });

  it("uses the first remaining candidate when the reviewed candidate is no longer listed", () => {
    expect(nextReviewCandidate([term, expression, last], rule)).toEqual(term);
  });

  it("returns no selection after reviewing the only remaining candidate", () => {
    expect(nextReviewCandidate([term], { ...term })).toBeNull();
  });

  it("returns no selection for an empty list", () => {
    expect(nextReviewCandidate([], term)).toBeNull();
  });
});
