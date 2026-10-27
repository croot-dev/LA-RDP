import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { getGovernanceRelations } from "./governance-relations";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_HOST", "api.test");
  vi.stubEnv("NEXT_PUBLIC_API_PORT", "8000");
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockReset();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

it("중심 항목과 반복 상태 필터를 app-api에 전송한다", async () => {
  const result = { nodes: [], edges: [], focus_id: "domain:IND-A", limit: 80, truncated: false };
  fetchMock.mockResolvedValue(Response.json(result));
  await expect(
    getGovernanceRelations({
      focus: "domain:IND-A",
      domain_cd: "IND-A",
      status: ["ACTIVE", "CANDIDATE"],
      limit: 80,
    }),
  ).resolves.toEqual(result);
  const url = new URL(fetchMock.mock.calls[0][0] as string);
  expect(url.host).toBe("api.test:8000");
  expect(url.pathname).toBe("/api/v1/governance/relations");
  expect(url.searchParams.get("focus")).toBe("domain:IND-A");
  expect(url.searchParams.getAll("status")).toEqual(["ACTIVE", "CANDIDATE"]);
  expect(url.searchParams.get("domain_cd")).toBe("IND-A");
});

it("삭제된 중심 항목의 오류를 빈 그래프로 숨기지 않는다", async () => {
  fetchMock.mockResolvedValue(
    Response.json({ code: "not_found", message: "항목이 없습니다" }, { status: 404 }),
  );
  await expect(getGovernanceRelations({ focus: "term:99" })).rejects.toThrow("항목이 없습니다");
});
