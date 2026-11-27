import { detailOf, requestKnowledge } from "@/lib/api/client";

/**
 * `ardp-governance` 의 GD 그룹 API.
 *
 * @remarks
 * 화면은 governance 만 부른다. governance-builder(GDB) 직접 호출 금지
 * (`docs/design/governance-data-structure.md` §7.3).
 *
 * @packageDocumentation
 */

/** `CANCELLING` 은 취소 요청 후 GDB 가 멈추기 전까지. 이때도 GDB 가 Lance 에 쓸 수 있다. */
export type GdGroupStatus = "CREATING" | "CANCELLING" | "READY" | "FAILED" | "DELETING" | "DELETED";

export type GdGroup = {
  id: number;
  /** GDB `job_id`. 32자 hex. 작업의 `parameters.gd_job_ids` 에 이 값 그대로 저장 */
  gdb_job_id: string | null;
  name: string;
  status: GdGroupStatus;
  input_uri: string;
  report_uri: string | null;
  status_msg: string | null;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  last_status_checked_at: string | null;
};

/** GDB `report.json` 의 문서별 결과. */
export type GdDocumentResult = {
  /** `input_uri` 기준 상대 키 */
  name: string;
  status: "built" | "partial" | "empty" | "failed" | string;
  sections: number;
  knowledge: number;
  terms: number;
  rejected: number;
  warnings: string[];
};

/** GDB `report.json`. 화면이 쓰는 필드만 선언. */
export type GdReport = {
  job?: {
    status?: string;
    started_at?: string;
    ended_at?: string | null;
    error?: { message?: string } | null;
    result?: {
      documents?: GdDocumentResult[];
      knowledge_rows?: number;
      term_rows?: number;
      rejected?: number;
    } | null;
  };
};

/** 업로드 허용 확장자와 파일당 최대 크기. 정본은 governance 설정(`ARDP_GD_UPLOAD_*`). */
export type GdUploadRules = {
  /** `.md` 형식, 소문자 */
  suffixes: string[];
  max_file_bytes: number;
};

/** 삭제를 막은 작업. handler 응답을 그대로 전달하므로 `job_id` 외 필드는 보장 불가. */
export type GdReferencingJob = { job_id: number | string; name?: string; status?: string };

/**
 * GD 그룹 API 실패.
 *
 * @remarks
 * 삭제 409 는 `detail.jobs` 로 막은 작업을 함께 준다. 문구만 남기면 사용자가 어느 작업을
 * 지워야 하는지 알 수 없다.
 */
export class GdGroupError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly jobs: GdReferencingJob[] = [],
  ) {
    super(message);
  }
}

async function read<T>(response: Response): Promise<T> {
  const payload: unknown = await response.json().catch(() => null);
  if (response.ok) return payload as T;
  const detail = (payload as { detail?: unknown } | null)?.detail;
  if (detail && typeof detail === "object" && "jobs" in detail) {
    const { message, jobs } = detail as { message?: string; jobs?: GdReferencingJob[] };
    throw new GdGroupError(message ?? detailOf(payload), response.status, jobs ?? []);
  }
  throw new GdGroupError(detailOf(payload), response.status);
}

/**
 * GD 그룹 목록. 최근 생성 순.
 *
 * @param status - 미지정 시 `DELETED` 를 뺀 전체. 작업 옵션은 `READY`
 */
export async function listGdGroups(status?: GdGroupStatus, signal?: AbortSignal) {
  const query = status ? `?status=${status}` : "";
  const result = await read<{ groups: GdGroup[] }>(
    await requestKnowledge("governance", `gd_groups${query}`, { signal }),
  );
  return result.groups;
}

/** 그룹에 올린 문서 하나. */
export type GdFile = {
  /** `input_uri` 기준 상대 키. {@link GdDocumentResult} 의 `name` 과 같다 */
  name: string;
  size: number;
  uploaded_at: string;
};

export async function listGdFiles(id: number, signal?: AbortSignal): Promise<GdFile[]> {
  const result = await read<{ files: GdFile[] }>(
    await requestKnowledge("governance", `gd_groups/${id}/files`, { signal }),
  );
  return result.files;
}

export async function getGdUploadRules(signal?: AbortSignal): Promise<GdUploadRules> {
  return read(await requestKnowledge("governance", "gd_groups/upload_rules", { signal }));
}

/** {@link createGdGroup} 의 입력. */
export type CreateGdGroupInput = {
  name: string;
  files: File[];
  /** 앞선 시도에서 만든 그룹. 있으면 그룹을 다시 만들지 않고 이어서 올린다 */
  groupId?: number;
  /** 그룹이 만들어진 직후 호출. 실패 후 재시도할 때 넘길 `groupId` 를 보관하는 자리 */
  onCreated: (groupId: number) => void;
  onProgress: (message: string) => void;
};

/**
 * GD 그룹 생성 → 파일 업로드 → 빌드 시작.
 *
 * @remarks
 * 업로드 경로가 그룹 `id` 로 정해지므로 그룹을 먼저 만든다. 업로드가 중간에 실패하면
 * 그룹은 업로드 단계로 남고, 같은 `groupId` 로 다시 부르면 이어서 올린다. 이때 409 는
 * 이미 올라간 파일이므로 건너뛴다.
 */
export async function createGdGroup({
  name,
  files,
  groupId,
  onCreated,
  onProgress,
}: CreateGdGroupInput): Promise<GdGroup> {
  const resuming = groupId !== undefined;
  let id = groupId;
  if (id === undefined) {
    onProgress("지식 그룹 만드는 중…");
    const group = await read<GdGroup>(
      await requestKnowledge("governance", "gd_groups", {
        method: "POST",
        body: { name },
        notify: false,
      }),
    );
    id = group.id;
    onCreated(id);
  }
  for (const [index, file] of files.entries()) {
    onProgress(`파일 업로드 중 ${index + 1}/${files.length} · ${file.name}`);
    const response = await requestKnowledge(
      "governance",
      `gd_groups/${id}/files?filename=${encodeURIComponent(file.name)}`,
      { method: "POST", body: file, notify: false },
    );
    if (resuming && response.status === 409) continue;
    await read(response);
  }
  onProgress("지식 생성 요청 중…");
  return read<GdGroup>(
    await requestKnowledge("governance", `gd_groups/${id}/start`, {
      method: "POST",
      notify: false,
    }),
  );
}

// 변경 요청의 실패는 화면이 토스트로 알리므로 전역 오류 이벤트를 끈다.

export async function cancelGdGroup(id: number): Promise<GdGroup> {
  return read(
    await requestKnowledge("governance", `gd_groups/${id}/cancel`, {
      method: "POST",
      notify: false,
    }),
  );
}

export async function rebuildGdGroup(id: number): Promise<GdGroup> {
  return read(
    await requestKnowledge("governance", `gd_groups/${id}/rebuild`, {
      method: "POST",
      notify: false,
    }),
  );
}

export async function deleteGdGroup(id: number): Promise<GdGroup> {
  return read(
    await requestKnowledge("governance", `gd_groups/${id}`, { method: "DELETE", notify: false }),
  );
}

export async function getGdReport(id: number, signal?: AbortSignal): Promise<GdReport> {
  return read(await requestKnowledge("governance", `gd_groups/${id}/report`, { signal }));
}
