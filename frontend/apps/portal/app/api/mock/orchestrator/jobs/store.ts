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

/** 파이프라인 한 단계. 관계분석만 단위가 PAIR 이고 나머지는 FILE. */
export type MockJobStage = {
  id: "target" | "ingest" | "extract" | "semantic" | "relation" | "package";
  label: string;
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
  /** 미착수 표기(대기 · 미수행) */
  idleLabel: string | null;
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
  progress: { percent: number; at: string; label: string } | null;
  /** 병목 또는 중단 지점 */
  focus: { label: string; detail: string } | null;
  stages: MockJobStage[];
  /** 단계 사이 계류 건수. 길이는 `stages.length - 1`, 없으면 `null` */
  queued: (number | null)[];
  issues: { failedFiles: number; governanceReviews: number };
  /** 실패 카드의 오류 문구 */
  error: string | null;
  scan: MockJobScan | null;
};

const RUNNING_STAGES: MockJobStage[] = [
  {
    id: "target",
    label: "대상 파일",
    done: 150,
    total: null,
    unit: "FILE",
    inFlight: 0,
    failed: 0,
    complete: false,
    idleLabel: null,
  },
  {
    id: "ingest",
    label: "수집",
    done: 142,
    total: 150,
    unit: null,
    inFlight: 0,
    failed: 2,
    complete: false,
    idleLabel: null,
  },
  {
    id: "extract",
    label: "추출",
    done: 118,
    total: 150,
    unit: null,
    inFlight: 0,
    failed: 1,
    complete: false,
    idleLabel: null,
  },
  {
    id: "semantic",
    label: "의미분석",
    done: 83,
    total: 150,
    unit: null,
    inFlight: 5,
    failed: 0,
    complete: false,
    idleLabel: null,
  },
  {
    id: "relation",
    label: "관계분석",
    done: 356,
    total: null,
    unit: "PAIR",
    inFlight: 12,
    failed: 0,
    complete: false,
    idleLabel: null,
  },
  {
    id: "package",
    label: "패키징",
    done: null,
    total: null,
    unit: null,
    inFlight: 0,
    failed: 0,
    complete: false,
    idleLabel: "대기",
  },
];

const FAILED_STAGES: MockJobStage[] = [
  {
    id: "target",
    label: "대상 파일",
    done: 80,
    total: null,
    unit: "FILE",
    inFlight: 0,
    failed: 0,
    complete: true,
    idleLabel: null,
  },
  {
    id: "ingest",
    label: "수집",
    done: 80,
    total: 80,
    unit: null,
    inFlight: 0,
    failed: 0,
    complete: true,
    idleLabel: null,
  },
  {
    id: "extract",
    label: "추출",
    done: 80,
    total: 80,
    unit: null,
    inFlight: 0,
    failed: 0,
    complete: true,
    idleLabel: null,
  },
  {
    id: "semantic",
    label: "의미분석",
    done: 80,
    total: 80,
    unit: null,
    inFlight: 0,
    failed: 0,
    complete: true,
    idleLabel: null,
  },
  {
    id: "relation",
    label: "관계분석",
    done: 2348,
    total: null,
    unit: "PAIR",
    inFlight: 0,
    failed: 12,
    complete: false,
    idleLabel: null,
  },
  {
    id: "package",
    label: "패키징",
    done: null,
    total: null,
    unit: null,
    inFlight: 0,
    failed: 0,
    complete: false,
    idleLabel: "미수행",
  },
];

/** 목록을 24건으로 채우는 완료·비활성 Job. 카드 본문은 파이프라인과 동일. */
function filler(index: number, state: MockJobState, title: string): MockJob {
  const total = 40 + index * 7;
  return {
    job_id: `job-${String(index).padStart(2, "0")}`,
    title,
    state,
    created_at: `2025-12-${String((index % 27) + 1).padStart(2, "0")}T09:12:00Z`,
    progress: {
      percent: state === "done" ? 100 : 0,
      at: "2026-01-01T18:24:11Z",
      label: "전체 진행률",
    },
    focus: null,
    stages: FAILED_STAGES.map((stage) => ({
      ...stage,
      done: stage.id === "relation" ? total * 6 : stage.id === "package" ? null : total,
      total: stage.total === null ? null : total,
      failed: 0,
      complete: state === "done",
      idleLabel: stage.id === "package" ? (state === "done" ? null : "미수행") : null,
    })),
    queued: [null, null, null, null, null],
    issues: { failedFiles: 0, governanceReviews: 0 },
    error: null,
    scan: null,
  };
}

const SEED: MockJob[] = [
  {
    job_id: "job-running-1",
    title: "고객 상담 데이터 분석",
    state: "running",
    created_at: "2026-01-01T18:24:11Z",
    progress: { percent: 58, at: "2026-07-01T03:22:11Z", label: "전체 진행률" },
    focus: { label: "현재 병목", detail: "의미분석 · 대기 35" },
    stages: RUNNING_STAGES,
    queued: [8, 24, 35, null, null],
    issues: { failedFiles: 3, governanceReviews: 3 },
    error: null,
    scan: null,
  },
  {
    job_id: "job-failed-1",
    title: "계약 데이터 관계분석",
    state: "failed",
    created_at: "2026-01-01T18:24:11Z",
    progress: { percent: 74, at: "2026-01-01T09:42:00Z", label: "중단 진행률" },
    focus: { label: "중단 지점", detail: "관계분석 · 실패 Pair 12" },
    stages: FAILED_STAGES,
    queued: [null, null, null, null, null],
    issues: { failedFiles: 0, governanceReviews: 0 },
    error: "관계분석에서 12개 Pair 처리에 실패했습니다.",
    scan: null,
  },
  {
    job_id: "job-scanning-1",
    title: "고객 상담 데이터 분석",
    state: "scanning",
    created_at: "2026-01-01T18:24:11Z",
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
  filler(1, "running", "품질 지표 수집"),
  filler(2, "running", "임원 보고 아카이브 분석"),
  filler(3, "inactive", "레거시 계약 DB 정리"),
  filler(4, "inactive", "기술 표준 문서 분류"),
  filler(5, "inactive", "감사 보고서 색인"),
  filler(6, "inactive", "고객 포털 로그 분석"),
  ...Array.from({ length: 15 }, (_, index) =>
    filler(10 + index, "done", `배치 분석 ${String(index + 1).padStart(2, "0")}`),
  ),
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

/**
 * 이름 부분 일치와 상태로 거른 뒤 요청한 쪽만 잘라 준다.
 *
 * @remarks
 * 자르는 일은 서버 담당. 화면이 전부 받아 자르면 목록이 커질수록 첫 화면이 느려지고,
 * 진짜 API 로 교체할 때 화면 코드를 다시 써야 함.
 *
 * @returns 요청한 쪽의 행과 필터 적용 후 전체 건수
 */
export function queryJobs(options: { q?: string; state?: string; page?: number; size?: number }): {
  items: MockJob[];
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
  return { items: matched.slice(start, start + size), total: matched.length };
}

/** 비활성 전환. 없는 id 면 `null` */
export function deactivateJob(id: string): MockJob | null {
  const found = rows().find((row) => row.job_id === id);
  if (!found) return null;
  const next: MockJob = { ...found, state: "inactive" };
  globalStore.__ardpJobsListMock = rows().map((row) => (row.job_id === id ? next : row));
  return next;
}
