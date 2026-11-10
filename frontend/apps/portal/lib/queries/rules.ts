import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";
import * as api from "@/lib/api/rules";

export const rulesQueryOptions = (filter: api.RuleFilter) =>
  queryOptions({ queryKey: ["rules", "list", filter], queryFn: () => api.listRules(filter) });
export const ruleQueryOptions = (id: number) =>
  queryOptions({ queryKey: ["rules", "detail", id], queryFn: () => api.getRule(id) });
export const ruleEvidenceOptions = (id: number, page: number) =>
  queryOptions({
    queryKey: ["rules", "evidence", id, page],
    queryFn: () => api.getRuleEvidence(id, page),
  });
export const ruleHistoryOptions = (id: number, page: number, enabled: boolean) =>
  queryOptions({
    queryKey: ["rules", "history", id, page],
    queryFn: () => api.getRuleHistory(id, page),
    enabled,
  });
export const ruleCodeOptions = (kind: "rule-policies" | "rule-types") =>
  queryOptions({
    queryKey: ["governance-codes", kind],
    queryFn: () => api.getRuleCodes(kind),
    staleTime: 300_000,
  });
export function useRuleActions() {
  const client = useQueryClient();
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["rules"] }),
      client.invalidateQueries({ queryKey: ["governance-relations"] }),
    ]);
  const change = useMutation({
    mutationFn: ({
      id,
      status,
      comment,
    }: {
      id: number;
      status: api.RuleStatus;
      comment: string;
    }) => api.changeRuleStatus(id, status, comment),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: api.deleteRule,
    onSuccess: refresh,
  });
  return { change, remove };
}
