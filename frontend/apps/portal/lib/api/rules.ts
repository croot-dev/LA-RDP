import type { paths } from "@ardp/api-client";
import { apiClient, detailOf } from "./client";

export type Rule =
  paths["/api/v1/governance/rules/{rule_id}"]["get"]["responses"][200]["content"]["application/json"];
export type RuleStatus = Rule["status"];
export type RuleFilter = NonNullable<
  paths["/api/v1/governance/rules"]["get"]["parameters"]["query"]
>;

export async function listRules(query: RuleFilter) {
  const { data, error } = await apiClient.GET("/api/v1/governance/rules", { params: { query } });
  if (!data) throw new Error(detailOf(error));
  return data;
}
export async function getRule(rule_id: number) {
  const { data, error } = await apiClient.GET("/api/v1/governance/rules/{rule_id}", {
    params: { path: { rule_id } },
  });
  if (!data) throw new Error(detailOf(error));
  return data;
}
export async function getRuleEvidence(rule_id: number, page: number) {
  const { data, error } = await apiClient.GET("/api/v1/governance/rules/{rule_id}/evidences", {
    params: { path: { rule_id }, query: { page, size: 5 } },
  });
  if (!data) throw new Error(detailOf(error));
  return data;
}
export async function getRuleHistory(rule_id: number, page: number) {
  const { data, error } = await apiClient.GET("/api/v1/governance/rules/{rule_id}/history", {
    params: { path: { rule_id }, query: { page, size: 10 } },
  });
  if (!data) throw new Error(detailOf(error));
  return data;
}
export async function getRuleCodes(kind: "rule-policies" | "rule-types") {
  const { data, error } = await apiClient.GET(
    kind === "rule-policies" ? "/api/v1/governance/rule-policies" : "/api/v1/governance/rule-types",
  );
  if (!data) throw new Error(detailOf(error));
  return data;
}
export async function changeRuleStatus(
  rule_id: number,
  status: RuleStatus,
  review_comment: string,
) {
  const { data, error } = await apiClient.POST("/api/v1/governance/rules/{rule_id}/status", {
    params: { path: { rule_id } },
    body: { status, review_comment },
  });
  if (!data) throw new Error(detailOf(error));
  return data;
}
export async function deleteRule(rule_id: number) {
  const { error, response } = await apiClient.DELETE("/api/v1/governance/rules/{rule_id}", {
    params: { path: { rule_id } },
  });
  if (!response.ok) throw new Error(detailOf(error));
}
