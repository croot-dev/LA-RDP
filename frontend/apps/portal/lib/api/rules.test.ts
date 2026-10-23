import { beforeEach, expect, it, vi } from "vitest";
import { changeRuleStatus, deleteRule, listRules } from "./rules";

const { get, post, remove } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), remove: vi.fn() }));
vi.mock("./client", () => ({
  apiClient: { GET: get, POST: post, DELETE: remove },
  detailOf: (error: { detail?: string }) => error?.detail ?? "요청 실패",
}));
beforeEach(() => vi.clearAllMocks());

it("passes multiple statuses and paging to the server", async () => {
  const query = {
    domain_cd: "IND-A",
    status: ["CANDIDATE", "REJECTED"],
    page: 2,
    size: 10,
  };
  get.mockResolvedValue({ data: { items: [], total: 0 } });
  await listRules(query);
  expect(get).toHaveBeenCalledWith("/api/v1/governance/rules", { params: { query } });
});
it("preserves the server's evidence failure message", async () => {
  post.mockResolvedValue({ error: { detail: "발견 근거가 없습니다." } });
  await expect(changeRuleStatus(7, "ACTIVE", "검토함")).rejects.toThrow("발견 근거가 없습니다.");
});
it("does not treat an ACTIVE deletion conflict as success", async () => {
  remove.mockResolvedValue({
    response: { ok: false },
    error: { detail: "먼저 비활성화해 주세요." },
  });
  await expect(deleteRule(7)).rejects.toThrow("먼저 비활성화해 주세요.");
});
it("accepts an empty 204 deletion response", async () => {
  remove.mockResolvedValue({ response: { ok: true } });
  await expect(deleteRule(7)).resolves.toBeUndefined();
});
