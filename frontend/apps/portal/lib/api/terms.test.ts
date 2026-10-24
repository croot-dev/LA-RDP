import { beforeEach, describe, expect, it, vi } from "vitest";

import type * as ApiClientModule from "@/lib/api/client";

import { createExpression, updateTerm, getTermHistory, listDomains, listTerms } from "./terms";

const { post, patch, get } = vi.hoisted(() => ({ post: vi.fn(), patch: vi.fn(), get: vi.fn() }));
vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof ApiClientModule>()),
  apiClient: { POST: post, PATCH: patch, GET: get },
}));
beforeEach(() => {
  post.mockReset();
  patch.mockReset();
  get.mockReset();
});

it("preserves parent codes returned by governance", async () => {
  const data = [
    {
      code: "IND-A",
      name: "Industry",
      description: "",
      parent_cd: null,
    },
    {
      code: "IND-01",
      name: "Child",
      description: "",
      parent_cd: "IND-A",
    },
  ];
  get.mockResolvedValue({ data });
  await expect(listDomains()).resolves.toEqual(data);
  expect(get).toHaveBeenCalledWith("/api/v1/governance/domains");
});

it("sends subtree filtering with paging and repeated status parameters", async () => {
  const data = { items: [], total: 0, page: 1, size: 10 };
  get.mockResolvedValue({ data });
  await expect(
    listTerms({
      domain_cd: "IND-A",
      status: ["ACTIVE", "INACTIVE"],
      page: 1,
      size: 10,
    }),
  ).resolves.toEqual(data);
  expect(get).toHaveBeenCalledWith(
    "/api/v1/governance/terms?domain_cd=IND-A&status=ACTIVE&status=INACTIVE&page=1&size=10",
  );
});

it("변경 이력 페이지와 표현 필터를 전달한다", async () => {
  const data = { items: [], total: 0, page: 2, size: 20, total_pages: 1 };
  get.mockResolvedValue({ response: { ok: true }, data });
  await expect(getTermHistory(7, 2, 3)).resolves.toEqual(data);
  expect(get).toHaveBeenCalledWith("/api/v1/governance/terms/7/history", {
    params: { query: { page: 2, size: 20, expression_id: 3 } },
  });
});

it("이력 조회 실패를 빈 이력으로 숨기지 않는다", async () => {
  get.mockResolvedValue({ response: { ok: false }, error: { detail: "unavailable" } });
  await expect(getTermHistory(7)).rejects.toThrow("변경 이력 조회 실패");
});

describe("updateTerm", () => {
  it("용어명과 설명만 전송하고 다른 영역의 값은 제외한다", async () => {
    const input = {
      term_nm: "매출액",
      description: "매출 총액",
      domain_cd: "OTHER",
      status: "REJECTED",
      expressions: [],
    };
    const saved = { term_id: 7, term_nm: input.term_nm, description: input.description };
    patch.mockResolvedValue({ response: { ok: true }, data: saved });
    await expect(updateTerm(7, input)).resolves.toEqual(saved);
    expect(patch).toHaveBeenCalledWith("/api/v1/governance/terms/7", {
      body: { term_nm: "매출액", description: "매출 총액" },
    });
  });

  it("중복 용어명 오류를 전달한다", async () => {
    patch.mockResolvedValue({
      response: { ok: false },
      error: { detail: "이미 등록된 용어명입니다." },
    });
    await expect(updateTerm(7, { term_nm: "매출액", description: "설명" })).rejects.toThrow(
      "이미 등록된 용어명입니다.",
    );
  });
});

describe("createExpression", () => {
  const input = { expression: "매출", expression_type: "SYNONYM" };

  it("해당 용어의 표현 등록 경로로 보내고 저장 결과를 반환한다", async () => {
    const saved = { ...input, expression_id: 12, term_id: 7, status: "ACTIVE", origin: "LEGACY" };
    post.mockResolvedValue({ response: { ok: true }, data: saved });
    await expect(createExpression(7, input)).resolves.toEqual(saved);
    expect(post).toHaveBeenCalledWith("/api/v1/governance/terms/7/expressions", { body: input });
  });

  it("중복 오류를 화면으로 전달한다", async () => {
    post.mockResolvedValue({
      response: { ok: false, status: 409 },
      error: { detail: "이미 있는 표현입니다." },
    });
    await expect(createExpression(7, input)).rejects.toThrow("이미 있는 표현입니다.");
  });

  it("응답 본문이 없으면 성공으로 처리하지 않는다", async () => {
    post.mockResolvedValue({ response: { ok: true } });
    await expect(createExpression(7, input)).rejects.toThrow("표현 추가 실패: 응답 본문 없음");
  });
});
