import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";

import {
  cancelGdGroup,
  createGdGroup,
  deleteGdGroup,
  getGdReport,
  getGdUploadRules,
  listGdFiles,
  listGdGroups,
  rebuildGdGroup,
  type GdGroup,
  type GdGroupStatus,
} from "@/lib/api/gd-groups";

/** GD 그룹 캐시 키. 키를 아는 유일한 자리. */
const GD_GROUPS = "gd-groups";
const GD_UPLOAD_RULES = "gd-upload-rules";

/**
 * Lance 미리보기 캐시 키 접두사. 정본은 지식 목록 화면의 `data-viewer`.
 *
 * @remarks
 * 재생성 · 삭제가 Lance 행을 지우므로 함께 무효화 필요.
 */
const LANCE_KEYS = [["knowledge-lance-tables"], ["knowledge-lance-rows"]];

/** 상태가 바뀌는 중인 그룹. 서버가 GDB 를 확인하는 동안 화면도 다시 읽는다. */
const settling = (group: GdGroup) =>
  group.status === "CREATING" || group.status === "CANCELLING" || group.status === "DELETING";

/**
 * GD 그룹 목록.
 *
 * @param status - 미지정 시 `DELETED` 를 뺀 전체. 작업 옵션은 `READY`
 */
export function gdGroupsQueryOptions(status?: GdGroupStatus) {
  return queryOptions({
    queryKey: [GD_GROUPS, "list", status ?? "all"],
    queryFn: ({ signal }) => listGdGroups(status, signal),
    refetchInterval: (query) => (query.state.data?.some(settling) ? 10_000 : false),
  });
}

/** GDB `report.json`. 생성이 끝난 뒤에는 바뀌지 않는다. */
export function gdReportQueryOptions(id: number) {
  return queryOptions({
    queryKey: [GD_GROUPS, "report", id],
    queryFn: ({ signal }) => getGdReport(id, signal),
    staleTime: Infinity,
  });
}

/** 그룹에 올린 문서. 상세를 열 때 읽고, 그룹 변경(재생성 · 삭제) 시 무효화된다. */
export function gdFilesQueryOptions(id: number) {
  return queryOptions({
    queryKey: [GD_GROUPS, "files", id],
    queryFn: ({ signal }) => listGdFiles(id, signal),
  });
}

/** 업로드 허용 확장자 · 최대 크기. 서버 설정이라 화면이 떠 있는 동안 바뀌지 않는다. */
export function gdUploadRulesQueryOptions() {
  return queryOptions({
    // GD 그룹 변경 때마다 무효화되지 않도록 `GD_GROUPS` 밑에 두지 않는다.
    queryKey: [GD_UPLOAD_RULES],
    queryFn: ({ signal }) => getGdUploadRules(signal),
    staleTime: Infinity,
  });
}

function useGdMutation<TArgs>(
  mutationFn: (args: TArgs) => Promise<GdGroup>,
  { lance = false }: { lance?: boolean } = {},
) {
  const client = useQueryClient();
  return useMutation({
    mutationFn,
    // 실패해도 서버가 상태를 바꿨을 수 있다(FAILED 기록 · DELETING 유지). 성패와 무관하게 다시 읽는다.
    onSettled: async () => {
      await client.invalidateQueries({ queryKey: [GD_GROUPS] });
      if (lance) {
        await Promise.all(LANCE_KEYS.map((queryKey) => client.invalidateQueries({ queryKey })));
      }
    },
  });
}

export function useCreateGdGroup() {
  return useGdMutation(createGdGroup);
}

export function useCancelGdGroup() {
  return useGdMutation(cancelGdGroup);
}

export function useRebuildGdGroup() {
  return useGdMutation(rebuildGdGroup, { lance: true });
}

export function useDeleteGdGroup() {
  return useGdMutation(deleteGdGroup, { lance: true });
}
