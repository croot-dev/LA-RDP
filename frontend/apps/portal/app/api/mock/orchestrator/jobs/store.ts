/**
 * Job 목록 mock 저장소. 화면설계서(`Job 목록 Sample.svg`)의 카드 구성을 그대로 모델링.
 *
 * @remarks
 * 상태는 `globalThis` 에 보관. Next.js 개발 서버는 API 라우트를 파일 단위로 컴파일하며,
 * 라우트마다 모듈 인스턴스가 새로 생성되면 모듈 스코프의 `let` 은 초기값으로 복귀.
 *
 * @packageDocumentation
 */

/** 카드 좌측 액센트와 배지를 가르는 값. 필터 칩의 집계 기준. */
export type MockJobState = "scanning" | "running" | "failed" | "done" | "inactive";

/**
 * 파이프라인 한 단계. 단위는 관계분석만 PAIR, 나머지는 FILE.
 *
 * @remarks
 * 표시 문구는 미포함. 단계 이름과 `대기`·`미수행` 표기는 화면(`_lib/job-view.ts`)이
 * `id` 와 상태로 결정. mock 이 문구를 내려주면 표시 결정이 mock 에 생겨 실제 API
 * 교체 시 추적 불가.
 */
export type MockJobStage = {
  id: "target" | "ingest" | "extract" | "semantic" | "relation" | "package";
  /** 처리 수. 아직 시작 전이면 `null` */
  done: number | null;
  /** 분모. 관계분석·대상파일처럼 분모가 없으면 `null` */
  total: number | null;
  unit: "FILE" | "PAIR" | null;
  /** 진행 중 건수. 배지 `처리 n` */
  inFlight: number;
  /** 실패 건수. 배지 `실패 n` */
  failed: number;
  /** 완료 배지 표시 여부 */
  complete: boolean;
};

/** 스캔 중 카드 본문. 진행률 대신 발견 현황을 표시. */
export type MockJobScan = {
  connections: { total: number; done: number; running: number };
  discovered: number;
  fileTypes: { ext: string; count: number }[];
  moreTypes: number;
  elapsedMinutes: number;
  healthy: boolean;
};

export type MockJob = {
  job_id: string;
  title: string;
  state: MockJobState;
  /** 생성·갱신 겸용 컬럼 */
  created_at: string;
  /** 진행률과 기준 시각. 스캔 중이면 `null` */
  progress: { percent: number; at: string } | null;
  /** 병목 또는 중단 지점. 단계·유형·건수 */
  focus: { stage: MockJobStage["id"]; kind: "queued" | "failed"; count: number } | null;
  stages: MockJobStage[];
  /** 단계 사이 계류 건수. 길이는 `stages.length - 1`, 없으면 `null` */
  queued: (number | null)[];
  issues: { failedFiles: number; governanceReviews: number };
  /** 실패 카드의 오류 문구 */
  error: string | null;
  scan: MockJobScan | null;
};

export type MockStageStatus = "waiting" | "running" | "completed" | "failed";

export type MockJobScanDetails = {
  connections: { total: number; done: number; running: number };
  discovered: number;
  file_types: { ext: string; count: number }[];
  more_types: number;
  elapsed_minutes: number;
  healthy: boolean;
};

export type MockJobPipelineDetails = {
  stages: Array<{
    id: MockJobStage["id"];
    done: number | null;
    total: number | null;
    unit: "FILE" | "PAIR" | null;
    in_flight: number;
    failed: number;
  }>;
  queues: Array<{
    from: MockJobStage["id"];
    to: MockJobStage["id"];
    count: number | null;
  }>;
  scan: MockJobScanDetails | null;
};

export type MockJobListItem = Pick<
  MockJob,
  "job_id" | "title" | "state" | "created_at" | "progress"
> & {
  current_stage: MockJobStage["id"] | null;
  stages: Array<{ id: MockJobStage["id"]; status: MockStageStatus; percent: number | null }>;
  /** 조치 대상 여부. `details` 요청과 무관하게 항상 포함 */
  issues: { error: string | null; failed_files: number; governance_reviews: number };
  /** 스캔 중 Job 의 최소 현황. 스캔 중이 아니면 `null` */
  scan: { discovered: number; connections: number; elapsed_minutes: number } | null;
};

/**
 * 파이프라인 단계 여섯을 한 번에 만든다.
 *
 * @remarks
 * 단계마다 수치를 손으로 적으면 「대상 150건인데 수집이 200건」 같은 앞뒤가 안 맞는
 * 조합이 조용히 섞인다. 전체 건수와 어디까지 왔는지만 주면 나머지는 여기서 계산.
 *
 * 관계분석은 파일이 아니라 Pair 를 세므로 분모가 없다. 대상 파일도 스캔이 끝나야
 * 분모가 정해지므로 마찬가지.
 *
 * @param total - 이 Job 이 다루는 파일 수
 * @param reached - 지금 처리 중인 단계. 이전 단계는 완료, 이후 단계는 미착수
 * @param at - `reached` 단계의 처리 수. 생략하면 그 단계도 완료
 * @param failed - `reached` 단계에서 실패한 건수
 */
function stagesOf(
  total: number,
  reached: MockJobStage["id"],
  at?: number,
  failed = 0,
): MockJobStage[] {
  const order: MockJobStage["id"][] = [
    "target",
    "ingest",
    "extract",
    "semantic",
    "relation",
    "package",
  ];
  const reachedIndex = order.indexOf(reached);

  return order.map((id, index) => {
    const pairs = id === "relation";
    const denominator = id === "target" || pairs ? null : total;
    const full = pairs ? total * 6 : total;

    if (index < reachedIndex) {
      return {
        id,
        done: full,
        total: denominator,
        unit: pairs ? "PAIR" : id === "target" ? "FILE" : null,
        inFlight: 0,
        failed: 0,
        complete: true,
      };
    }

    if (index > reachedIndex) {
      return { id, done: null, total: null, unit: null, inFlight: 0, failed: 0, complete: false };
    }

    const done = at ?? full;
    return {
      id,
      done: pairs ? done * 6 : done,
      total: denominator,
      unit: pairs ? "PAIR" : id === "target" ? "FILE" : null,
      inFlight: failed > 0 ? 0 : Math.min(8, Math.max(1, Math.round((total - done) / 10))),
      failed,
      complete: at === undefined,
    };
  });
}

/** 끝까지 통과한 Job. 규모만 다르고 조치할 것은 없다. */
function finished(id: string, title: string, total: number, at: string): MockJob {
  return {
    job_id: id,
    title,
    state: "done",
    created_at: at,
    progress: { percent: 100, at },
    focus: null,
    stages: stagesOf(total, "package"),
    queued: [null, null, null, null, null],
    issues: { failedFiles: 0, governanceReviews: 0 },
    error: null,
    scan: null,
  };
}

/**
 * 사람이 멈춘 Job.
 *
 * @param stopped - 멈춘 시점의 단계. 여기까지만 처리됐다
 */
function paused(
  id: string,
  title: string,
  total: number,
  stopped: MockJobStage["id"],
  at: string,
): MockJob {
  const stages = stagesOf(total, stopped, Math.round(total * 0.4));
  const reached = stages.findIndex((stage) => stage.id === stopped);

  return {
    job_id: id,
    title,
    state: "inactive",
    created_at: at,
    progress: { percent: Math.round((reached / stages.length) * 100), at },
    focus: null,
    // 멈춘 Job 은 진행 중인 것이 없다. `inFlight` 를 남기면 도는 것처럼 보인다.
    stages: stages.map((stage) => ({ ...stage, inFlight: 0 })),
    queued: [null, null, null, null, null],
    issues: { failedFiles: 0, governanceReviews: 0 },
    error: null,
    scan: null,
  };
}

/**
 * 목록 표본. **상태마다 확인할 것이 다르므로 상태별로 몇 건씩 둔다.**
 *
 * @remarks
 * 무작위 채움을 쓰지 않는다. 카드가 그리는 분기(오류 문구·실패 파일·검토 대기·계류·
 * 분모 없는 단계)를 실제로 밟는 조합이 없으면 화면을 고쳐도 무엇이 깨졌는지 안 보인다.
 *
 * 생성 시각은 최근 순으로 내려간다 — 목록 정렬을 눈으로 확인할 수 있도록.
 */
const SEED: MockJob[] = [
  // ── 스캔 중 1건 — 단계도 진행률도 아직 없는 상태
  {
    job_id: "job-2026-0031",
    title: "고객 상담 녹취 분석",
    state: "scanning",
    created_at: "2026-08-31T09:40:00Z",
    progress: null,
    focus: null,
    stages: [],
    queued: [],
    issues: { failedFiles: 0, governanceReviews: 0 },
    error: null,
    scan: {
      connections: { total: 3, done: 1, running: 2 },
      discovered: 2140,
      fileTypes: [
        { ext: "PDF", count: 1240 },
        { ext: "DOCX", count: 684 },
        { ext: "XLSX", count: 176 },
      ],
      moreTypes: 2,
      elapsedMinutes: 12,
      healthy: true,
    },
  },

  // ── 실행 중 3건 — 병목·검토 대기·초반 진행을 각각 하나씩
  {
    // 계류가 쌓여 병목이 보이는 Job. 실패 파일과 검토 대기가 함께 있다.
    job_id: "job-2026-0030",
    title: "계약서 조항 의미분석",
    state: "running",
    created_at: "2026-08-31T08:10:00Z",
    progress: { percent: 58, at: "2026-08-31T09:38:00Z" },
    focus: { stage: "semantic", kind: "queued", count: 35 },
    stages: stagesOf(150, "semantic", 83),
    queued: [8, 24, 35, null, null],
    issues: { failedFiles: 3, governanceReviews: 3 },
    error: null,
    scan: null,
  },
  {
    // 마지막 단계까지 왔고 검토만 남은 Job.
    job_id: "job-2026-0029",
    title: "임원 보고 아카이브 정리",
    state: "running",
    created_at: "2026-08-30T22:05:00Z",
    progress: { percent: 91, at: "2026-08-31T09:31:00Z" },
    focus: null,
    stages: stagesOf(420, "package", 380),
    queued: [null, null, null, null, 40],
    issues: { failedFiles: 0, governanceReviews: 7 },
    error: null,
    scan: null,
  },
  {
    // 막 시작해 수집 중인 Job. 조치할 것이 없는 평온한 카드.
    job_id: "job-2026-0028",
    title: "품질 지표 수집",
    state: "running",
    created_at: "2026-08-30T14:00:00Z",
    progress: { percent: 12, at: "2026-08-31T09:36:00Z" },
    focus: null,
    stages: stagesOf(96, "ingest", 21),
    queued: [12, null, null, null, null],
    issues: { failedFiles: 0, governanceReviews: 0 },
    error: null,
    scan: null,
  },

  // ── 실패 2건 — 오류 문구가 있는 것과 실패 파일이 쌓인 것
  {
    // 분모 없는 단계(관계분석)에서 멈춘 Job. Pair 표기를 확인한다.
    job_id: "job-2026-0027",
    title: "계약 데이터 관계분석",
    state: "failed",
    created_at: "2026-08-29T18:24:00Z",
    progress: { percent: 74, at: "2026-08-30T09:42:00Z" },
    focus: { stage: "relation", kind: "failed", count: 12 },
    stages: stagesOf(80, "relation", 391, 12),
    queued: [null, null, null, null, null],
    issues: { failedFiles: 0, governanceReviews: 0 },
    error: "관계분석에서 12개 Pair 처리에 실패했습니다.",
    scan: null,
  },
  {
    // 추출에서 다수가 실패한 Job. 실패 파일 조치 버튼을 확인한다.
    job_id: "job-2026-0026",
    title: "스캔 문서 텍스트 추출",
    state: "failed",
    created_at: "2026-08-29T11:15:00Z",
    progress: { percent: 33, at: "2026-08-29T13:02:00Z" },
    focus: { stage: "extract", kind: "failed", count: 47 },
    stages: stagesOf(310, "extract", 102, 47),
    queued: [null, 26, null, null, null],
    issues: { failedFiles: 47, governanceReviews: 0 },
    error: "추출 단계에서 47개 파일을 읽지 못했습니다.",
    scan: null,
  },

  // ── 완료 8건 — 규모를 다르게 둬 진행률 100% 카드가 반복돼 보이지 않게
  finished("job-2026-0025", "재무제표 주석 분석", 1240, "2026-08-28T20:30:00Z"),
  finished("job-2026-0024", "인사 규정 문서 분류", 86, "2026-08-28T09:12:00Z"),
  finished("job-2026-0023", "감사 보고서 색인", 512, "2026-08-27T17:45:00Z"),
  finished("job-2026-0022", "고객 포털 로그 분석", 3480, "2026-08-27T08:20:00Z"),
  finished("job-2026-0021", "기술 표준 문서 분류", 174, "2026-08-26T15:05:00Z"),
  finished("job-2026-0020", "특허 명세서 관계분석", 62, "2026-08-26T10:40:00Z"),
  finished("job-2026-0019", "제안서 템플릿 정리", 240, "2026-08-25T19:18:00Z"),
  finished("job-2026-0018", "회의록 요약 색인", 918, "2026-08-25T09:00:00Z"),

  // ── 비활성 4건 — 중단 시점이 서로 다르게
  paused("job-2026-0017", "레거시 계약 DB 정리", 640, "extract", "2026-08-24T13:30:00Z"),
  paused("job-2026-0016", "지사 공유 드라이브 수집", 1520, "ingest", "2026-08-23T16:00:00Z"),
  paused("job-2026-0015", "폐기 대상 문서 선별", 208, "semantic", "2026-08-22T11:25:00Z"),
  paused("job-2026-0014", "구형 위키 마이그레이션", 74, "target", "2026-08-21T08:45:00Z"),
];

const globalStore = globalThis as unknown as { __ardpJobsListMock?: MockJob[] };
globalStore.__ardpJobsListMock ??= SEED;

function rows(): MockJob[] {
  return globalStore.__ardpJobsListMock!;
}

/** 필터 칩에 붙는 건수. 목록 필터와 무관한 전체 집계. */
export type MockJobCounts = {
  total: number;
  scanning: number;
  running: number;
  failed: number;
  inactive: number;
};

export function countJobs(): MockJobCounts {
  const all = rows();
  const by = (state: MockJobState) => all.filter((row) => row.state === state).length;
  return {
    total: all.length,
    scanning: by("scanning"),
    running: by("running"),
    failed: by("failed"),
    inactive: by("inactive"),
  };
}

function stageStatus(jobState: MockJobState, stage: MockJobStage): MockStageStatus {
  if (stage.failed > 0) return "failed";
  if (stage.complete) return "completed";
  if (jobState === "inactive") return "waiting";
  if (stage.inFlight > 0 || (jobState === "running" && stage.done !== null)) return "running";
  return "waiting";
}

/**
 * 단계 진행률(0–100).
 *
 * @remarks
 * 접힌 목록에도 실리는 값이라 상세의 `done`/`total` 대신 서버가 계산해 내려준다.
 * 분모가 없는 단계(`target`·`relation`)는 비율을 만들 수 없어 완료 여부로만 답한다.
 *
 * @returns 계산 불가하면 `null`
 */
function stagePercent(jobState: MockJobState, stage: MockJobStage): number | null {
  const status = stageStatus(jobState, stage);
  if (status === "completed") return 100;
  if (status === "waiting") return 0;
  if (stage.done === null || stage.total === null || stage.total === 0) return null;
  return Math.min(100, Math.round((stage.done / stage.total) * 100));
}

function currentStage(job: MockJob): MockJobStage["id"] | null {
  for (const status of ["failed", "running", "waiting"] as const) {
    const stage = job.stages.find((candidate) => stageStatus(job.state, candidate) === status);
    if (stage) return stage.id;
  }

  return job.stages.at(-1)?.id ?? null;
}

function toScanDetails(scan: MockJobScan | null): MockJobScanDetails | null {
  if (!scan) return null;

  return {
    connections: scan.connections,
    discovered: scan.discovered,
    file_types: scan.fileTypes,
    more_types: scan.moreTypes,
    elapsed_minutes: scan.elapsedMinutes,
    healthy: scan.healthy,
  };
}

function toPipelineDetails(job: MockJob): MockJobPipelineDetails {
  return {
    stages: job.stages.map((stage) => ({
      id: stage.id,
      done: stage.done,
      total: stage.total,
      unit: stage.unit,
      in_flight: stage.inFlight,
      failed: stage.failed,
    })),
    queues: job.stages.slice(0, -1).map((stage, index) => ({
      from: stage.id,
      to: job.stages[index + 1].id,
      count: job.queued[index] ?? null,
    })),
    scan: toScanDetails(job.scan),
  };
}

function toListItem(job: MockJob): MockJobListItem {
  return {
    job_id: job.job_id,
    title: job.title,
    state: job.state,
    created_at: job.created_at,
    progress: job.progress,
    current_stage: currentStage(job),
    stages: job.stages.map((stage) => ({
      id: stage.id,
      status: stageStatus(job.state, stage),
      percent: stagePercent(job.state, stage),
    })),
    issues: {
      error: job.error,
      failed_files: job.issues.failedFiles,
      governance_reviews: job.issues.governanceReviews,
    },
    scan: job.scan
      ? {
          discovered: job.scan.discovered,
          connections: job.scan.connections.total,
          elapsed_minutes: job.scan.elapsedMinutes,
        }
      : null,
  };
}

/**
 * Job 한 건의 파이프라인 상세.
 *
 * @remarks
 * 목록에 `details=true` 를 붙이는 대신 펼친 행만 여기로 부른다. 목록이 24건이어도
 * 사람이 펼치는 것은 보통 한둘이므로, 전체 상세를 만들 이유가 없다.
 *
 * @returns 없는 `id` 면 `null`
 */
export function findJobDetails(id: string): MockJobPipelineDetails | null {
  const found = rows().find((row) => row.job_id === id);
  return found ? toPipelineDetails(found) : null;
}

/**
 * 이름 부분 일치와 상태로 거른 뒤 요청한 페이지만 반환.
 *
 * @remarks
 * 페이지 분할은 서버 담당. 화면이 전부 받아 자르면 목록 규모에 비례해 첫 렌더링이
 * 지연되고, 실제 API 교체 시 화면 코드 재작성 필요.
 *
 * @returns 요청한 페이지의 행과 필터 적용 후 전체 건수
 */
export function queryJobs(options: { q?: string; state?: string; page?: number; size?: number }): {
  items: MockJobListItem[];
  total: number;
} {
  const needle = (options.q ?? "").trim().toLowerCase();
  const state = options.state ?? "";

  const matched = rows().filter((row) => {
    if (state && state !== "all" && row.state !== state) return false;
    if (!needle) return true;
    return row.title.toLowerCase().includes(needle);
  });

  const page = Math.max(1, options.page ?? 1);
  const size = options.size && options.size > 0 ? options.size : matched.length;
  const start = (page - 1) * size;
  return {
    items: matched.slice(start, start + size).map(toListItem),
    total: matched.length,
  };
}

/** 비활성 전환. 없는 id 면 `null` */
export function deactivateJob(id: string): MockJob | null {
  const found = rows().find((row) => row.job_id === id);
  if (!found) return null;
  const next: MockJob = { ...found, state: "inactive" };
  globalStore.__ardpJobsListMock = rows().map((row) => (row.job_id === id ? next : row));
  return next;
}
